"""The Lumo Parcels MCP server: a door for agents to the REST API.

A host such as Claude starts it with: python -m mcp_server.server
It talks to the host over stdin and stdout, and to the API over HTTP.
"""

import os

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from mcp_server.api_client import LumoApi
from mcp_server.tools import ParcelTools

# Hints for the host, for example to ask the customer before a change.
LOOKS = ToolAnnotations(read_only_hint=True, open_world_hint=False)
REPLACES = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)
ADDS = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)


def create_server(api: LumoApi) -> MCPServer:
    tools = ParcelTools(api)
    server = MCPServer("lumo-parcels")
    server.add_tool(tools.get_parcel_overview, annotations=LOOKS)
    server.add_tool(tools.list_my_parcels, annotations=LOOKS)
    server.add_tool(tools.find_pickup_points, annotations=LOOKS)
    server.add_tool(tools.change_delivery_address, annotations=REPLACES)
    server.add_tool(tools.send_to_pickup_point, annotations=REPLACES)
    server.add_tool(tools.open_claim, annotations=ADDS)
    return server


if __name__ == "__main__":
    # The token says which customer this is. It stays here: the agent never sees it.
    api = LumoApi.connect(url=os.environ["LUMO_API_URL"], token=os.environ["LUMO_API_TOKEN"])
    create_server(api).run()
