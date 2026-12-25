"""A second MCP server that mirrors the REST API: one tool for each endpoint.

No tool is written by hand. Names, descriptions, inputs and outputs all come from the API's OpenAPI spec.
A host starts it with: python -m mcp_server.mirror_server
"""

import json
import os
import re
from typing import Any

import anyio
from mcp.server import Server, ServerRequestContext
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
)

from mcp_server.api_client import LumoApi
from mcp_server.server import LOOKS, REPLACES

IN_SPEC = "#/components/schemas/"  # where the spec keeps the schemas that several endpoints share
IN_TOOL = "#/$defs/"  # where a tool keeps them


class OpenApiSpec:
    def __init__(self, document: dict):
        self.document = document

    def endpoints(self) -> list["Endpoint"]:
        return [
            Endpoint(method, path, operation, self)
            for path, operations in self.document["paths"].items()
            for method, operation in operations.items()
        ]

    def resolve(self, schema: dict) -> dict:
        """The schema itself, or the shared schema it points to."""
        return self._shared(schema["$ref"].removeprefix(IN_SPEC)) if "$ref" in schema else schema

    def make_standalone(self, schema: dict) -> dict:
        """Add the shared schemas this one needs, because a tool can't point into the spec."""
        needed: dict[str, dict] = {}
        to_check = [schema]
        while to_check:
            for name in re.findall(f'"{IN_SPEC}([^"]+)"', json.dumps(to_check.pop())):
                if name not in needed:
                    needed[name] = self._shared(name)
                    to_check.append(needed[name])
        if needed:
            schema = {**schema, "$defs": needed}
        return json.loads(json.dumps(schema).replace(f'"{IN_SPEC}', f'"{IN_TOOL}'))

    def _shared(self, name: str) -> dict:
        return self.document["components"]["schemas"][name]


class Endpoint:
    """One endpoint of the API, as a tool."""

    def __init__(self, method: str, path: str, operation: dict, spec: OpenApiSpec):
        self.method = method
        self.path = path
        self.operation = operation
        self.spec = spec
        self.name: str = operation["operationId"]
        self.parameters: list[dict] = operation.get("parameters", [])  # in the path or the query
        self.body: dict = {}
        if "requestBody" in operation:
            self.body = spec.resolve(operation["requestBody"]["content"]["application/json"]["schema"])
        self.required = [p["name"] for p in self.parameters if p.get("required")] + self.body.get("required", [])

    def as_tool(self) -> Tool:
        return Tool(
            name=self.name,
            description=self.operation["description"],
            input_schema=self._input_schema(),
            output_schema=self._output_schema(),
            # The spec doesn't say whether a change replaces or adds something, so we assume the riskier one.
            annotations=LOOKS if self.method == "get" else REPLACES,
        )

    def call(self, api: LumoApi, arguments: dict[str, Any]) -> Any:
        """Send the request. The API checks the values, so here we only need them to be there."""
        missing = [name for name in self.required if name not in arguments]
        if missing:
            raise ToolError(f"Missing: {', '.join(missing)}")

        # "/parcels/{parcel_id}/events" becomes "parcels", "LP-1006", "events"
        parts = self.path.strip("/").split("/")
        path = [str(arguments[part.strip("{}")]) if part.startswith("{") else part for part in parts]

        if self.method == "get":
            query = [p["name"] for p in self.parameters if p["in"] == "query"]
            return api.get(*path, **{name: arguments[name] for name in query if name in arguments})
        if self.method == "post":
            fields = self.body["properties"]
            return api.post(*path, body={name: arguments[name] for name in fields if name in arguments})
        raise NotImplementedError(self.method)

    def _input_schema(self) -> dict:
        """The path, query and body fields together, as one flat list of inputs."""
        fields = {p["name"]: p["schema"] for p in self.parameters} | self.body.get("properties", {})
        return self.spec.make_standalone({"type": "object", "properties": fields, "required": self.required})

    def _output_schema(self) -> dict:
        success = next(answer for code, answer in self.operation["responses"].items() if code.startswith("2"))
        schema = self.spec.resolve(success["content"]["application/json"]["schema"])
        if schema["type"] != "object":
            # MCP hosts expect an object, so a list goes inside "result". The SDK does the same.
            schema = {"type": "object", "properties": {"result": schema}, "required": ["result"]}
        return self.spec.make_standalone(schema)


def create_mirror_server(api: LumoApi) -> Server:
    endpoints = {endpoint.name: endpoint for endpoint in OpenApiSpec(api.get("openapi.json")).endpoints()}

    async def list_tools(context: ServerRequestContext, params: PaginatedRequestParams | None) -> ListToolsResult:
        return ListToolsResult(tools=[endpoint.as_tool() for endpoint in endpoints.values()])

    async def call_tool(context: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
        try:
            if params.name not in endpoints:
                raise ToolError("Unknown tool")
            # In a thread, so that several calls can run at the same time.
            answer = await anyio.to_thread.run_sync(endpoints[params.name].call, api, params.arguments or {})
        except ToolError as error:
            # The same words that the SDK uses in the other server.
            return _result(f"Error executing tool {params.name}: {error}", is_error=True)
        structured = answer if isinstance(answer, dict) else {"result": answer}
        return _result(json.dumps(answer, ensure_ascii=False, separators=(",", ":")), structured_content=structured)

    return Server("lumo-parcels", on_list_tools=list_tools, on_call_tool=call_tool)


def _result(text: str, **more: Any) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], **more)


async def run() -> None:
    # The token says which customer this is. It stays here: the agent never sees it.
    api = LumoApi.connect(url=os.environ["LUMO_API_URL"], token=os.environ["LUMO_API_TOKEN"])
    server = create_mirror_server(api)
    async with stdio_server() as (from_host, to_host):
        await server.run(from_host, to_host, server.create_initialization_options())


if __name__ == "__main__":
    anyio.run(run)
