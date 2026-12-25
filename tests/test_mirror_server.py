"""The MCP server that mirrors the API, connected to the original API in its own process.

The other tests run the API with the address-change options on. This server is meant for the API without them.
"""

import asyncio
import json
import logging
import os
import socket
import subprocess
import sys
import time

import httpx2
import pytest
from mcp import Client

from helpers import MILA, NEW_ADDRESS
from mcp_server.api_client import LumoApi
from mcp_server.mirror_server import create_mirror_server

TOKEN = MILA["Authorization"].removeprefix("Bearer ")


@pytest.fixture(scope="module")
def api_url(tmp_path_factory):
    """Start the original API once for all tests in this file."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    log_file = tmp_path_factory.mktemp("log") / "requests.jsonl"
    environment = {**os.environ, "LUMO_REQUEST_LOG": str(log_file), "LUMO_ADDRESS_CHANGE_OPTIONS": "off"}
    command = [sys.executable, "-m", "uvicorn", "api.main:app", "--port", str(port), "--log-level", "warning"]
    process = subprocess.Popen(command, env=environment)
    try:
        for _ in range(100):
            try:
                httpx2.get(f"{url}/openapi.json")
                break
            except httpx2.TransportError:
                time.sleep(0.1)
        yield url
    finally:
        process.terminate()
        process.wait()


@pytest.fixture
def server(api_url):
    return create_mirror_server(LumoApi.connect(api_url, TOKEN))


@pytest.fixture
def http(api_url):
    """Asks the API directly, to compare."""
    return httpx2.Client(base_url=api_url, headers=MILA)


@pytest.fixture
def spec(http):
    return http.get("/openapi.json").json()


def call_tool(server, name, **arguments):
    async def call():
        async with Client(server) as agent:
            return await agent.call_tool(name, arguments)

    return asyncio.run(call())


def list_tools(server):
    async def ask():
        async with Client(server) as agent:
            return (await agent.list_tools()).tools

    return {tool.name: tool for tool in asyncio.run(ask())}


def answer_of(server, name, **arguments):
    result = call_tool(server, name, **arguments)
    assert not result.is_error, result.content[0].text
    return json.loads(result.content[0].text)


def error_of(result):
    assert result.is_error
    text = result.content[0].text
    return json.loads(text[text.index("{") :])


def operations_in(spec):
    return {operation["operationId"]: operation for path in spec["paths"].values() for operation in path.values()}


def as_in_tool(schema):
    """A schema from the spec, pointing to shared schemas in the way a tool does."""
    return json.loads(json.dumps(schema).replace("#/components/schemas/", "#/$defs/"))


# The tools are the endpoints


def test_exactly_the_ten_endpoints(server):
    assert sorted(list_tools(server)) == [
        "create_address_change",
        "create_claim",
        "create_pickup_request",
        "get_depot",
        "get_my_profile",
        "get_parcel",
        "get_service",
        "list_parcel_events",
        "list_parcels",
        "list_pickup_points",
    ]


def test_names_and_descriptions_are_those_of_the_spec(server, spec):
    in_tools = {name: tool.description for name, tool in list_tools(server).items()}
    assert in_tools == {name: operation["description"] for name, operation in operations_in(spec).items()}


def test_inputs_are_those_of_the_spec(server, spec):
    tools = list_tools(server)
    for name, operation in operations_in(spec).items():
        fields = {parameter["name"]: parameter["schema"] for parameter in operation.get("parameters", [])}
        required = list(fields)  # every path and query field in this API is required
        if "requestBody" in operation:
            body_name = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
            body = spec["components"]["schemas"][body_name]
            fields |= body["properties"]
            required += body["required"]
        assert tools[name].input_schema["properties"] == as_in_tool(fields)
        assert tools[name].input_schema["required"] == required


def test_outputs_are_those_of_the_spec(server, spec):
    tools = list_tools(server)
    schemas = spec["components"]["schemas"]
    assert tools["get_parcel"].output_schema["properties"] == as_in_tool(schemas["Parcel"]["properties"])
    assert tools["get_parcel"].output_schema["$defs"] == {"Address": schemas["Address"]}
    assert tools["list_parcels"].output_schema["properties"]["result"]["items"] == {"$ref": "#/$defs/ParcelSummary"}
    assert tools["list_parcels"].output_schema["$defs"] == {"ParcelSummary": schemas["ParcelSummary"]}
    assert tools["create_claim"].output_schema["properties"] == schemas["Claim"]["properties"]


def test_tools_say_whether_they_change_something(server):
    changing = {name for name, tool in list_tools(server).items() if not tool.annotations.read_only_hint}
    assert changing == {"create_address_change", "create_claim", "create_pickup_request"}


# The four scenarios, through the calls a client would make


@pytest.mark.parametrize(
    "parcel_id, city, status, service_allows",
    [
        ("LP-1001", "Utrecht", "at_depot", True),
        ("LP-1002", "Rotterdam", "out_for_delivery", True),
        ("LP-1003", "Utrecht", "at_depot", False),
    ],
)
def test_scenarios_1_to_3(server, parcel_id, city, status, service_allows):
    parcel = answer_of(server, "get_parcel", parcel_id=parcel_id)
    last_event = answer_of(server, "list_parcel_events", parcel_id=parcel_id)[-1]
    depot = answer_of(server, "get_depot", depot_id=last_event["depot_id"])
    service = answer_of(server, "get_service", service_code=parcel["service_code"])
    assert (parcel["status"], depot["city"], service["address_change_allowed"]) == (status, city, service_allows)


def test_scenario_4_someone_elses_parcel(server):
    error = error_of(call_tool(server, "get_parcel", parcel_id="LP-1004"))
    assert error == {"code": "parcel_not_found", "message": "Parcel LP-1004 was not found."}


# Answers and refusals are the API's own


@pytest.mark.parametrize(
    "tool, arguments, path",
    [
        ("list_parcels", {}, "/parcels"),
        ("get_parcel", {"parcel_id": "LP-1001"}, "/parcels/LP-1001"),
        ("list_pickup_points", {"postal_code": "2018", "country": "BE"}, "/pickup-points?postal_code=2018&country=BE"),
        ("get_my_profile", {}, "/customers/me"),
    ],
)
def test_answers_are_unchanged(server, http, tool, arguments, path):
    assert call_tool(server, tool, **arguments).content[0].text == http.get(path).text


def test_change_the_delivery_address(server, http):
    change = answer_of(server, "create_address_change", parcel_id="LP-1006", new_address=NEW_ADDRESS)
    assert (change["parcel_id"], change["new_address"]) == ("LP-1006", NEW_ADDRESS)
    assert http.get("/parcels/LP-1006").json()["delivery_address"] == NEW_ADDRESS


@pytest.mark.parametrize("parcel_id", ["LP-1002", "LP-1003", "LP-1005"])
def test_refused_change_passes_on_the_apis_own_error(server, http, parcel_id):
    result = call_tool(server, "create_address_change", parcel_id=parcel_id, new_address=NEW_ADDRESS)
    from_api = http.post(f"/parcels/{parcel_id}/address-changes", json={"new_address": NEW_ADDRESS})
    assert from_api.status_code == 409
    assert error_of(result) == from_api.json()


def test_the_other_two_changes(server):
    pickup = answer_of(server, "create_pickup_request", parcel_id="LP-1006", pickup_point_id="PP-01")
    claim = answer_of(server, "create_claim", parcel_id="LP-1006", reason="late", description="Where is it?")
    assert (pickup["pickup_point_id"], claim["reason"]) == ("PP-01", "late")


def test_wrong_calls_give_an_error_the_agent_can_read(server):
    assert "Missing: parcel_id" in call_tool(server, "get_parcel").content[0].text
    assert "Unknown tool" in call_tool(server, "track_parcel").content[0].text
    wrong_country = call_tool(server, "list_pickup_points", postal_code="3011 AB", country="Netherlands")
    assert error_of(wrong_country)["code"] == "invalid_request"


def test_the_agent_and_the_log_never_see_the_token(server, caplog):
    caplog.set_level(logging.DEBUG)
    tools = [tool.model_dump_json() for tool in list_tools(server).values()]
    found = call_tool(server, "get_parcel", parcel_id="LP-1001").model_dump_json()
    refused = call_tool(server, "get_parcel", parcel_id="LP-1004").model_dump_json()
    assert TOKEN not in "".join(tools) + found + refused + caplog.text
