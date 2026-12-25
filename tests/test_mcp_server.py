"""The MCP server, connected to the real API code. No agent and no network needed."""

import asyncio
import json
import logging
from pathlib import Path

import pytest
from mcp import Client

from helpers import MILA, NEW_ADDRESS
from mcp_server.api_client import LumoApi
from mcp_server.server import create_server

CHANGE_TOOLS = {
    "change_delivery_address": "/parcels/{parcel_id}/address-changes",
    "send_to_pickup_point": "/parcels/{parcel_id}/pickup-requests",
}


@pytest.fixture
def server(client):
    client.headers.update(MILA)
    return create_server(LumoApi(client))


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


def error_of(result):
    """The API's error, as the agent reads it after the SDK's 'Error executing tool ...: '."""
    assert result.is_error
    text = result.content[0].text
    return json.loads(text[text.index("{") :])


# The four scenarios


def test_scenario_1_overview_has_all_the_facts(server):
    overview = call_tool(server, "get_parcel_overview", parcel_id="LP-1001").structured_content
    assert overview == {
        "id": "LP-1001",
        "status": "at_depot",
        "is_late": True,
        "expected_delivery_date": "2026-12-12",
        "last_seen": {
            "time": "2026-12-12T06:30:00+01:00",
            "what_happened": "Delayed at the depot because of a sorting machine fault.",
            "depot": {"name": "Utrecht Sorting Centre", "city": "Utrecht"},
        },
        "delivery_address": {
            "street": "Lindelaan 12", "postal_code": "3011 AB", "city": "Rotterdam", "country": "NL"
        },
        "final_delivery_depot": {"name": "Rotterdam Delivery Depot", "city": "Rotterdam"},
        "service": {
            "name": "Standard",
            "description": "Delivery in two working days.",
            "address_change_allowed": True,
        },
    }  # fmt: skip


def test_scenario_2_out_for_delivery(server):
    overview = call_tool(server, "get_parcel_overview", parcel_id="LP-1002").structured_content
    assert (overview["status"], overview["is_late"]) == ("out_for_delivery", True)
    assert overview["last_seen"]["depot"]["city"] == "Rotterdam"
    assert overview["service"]["address_change_allowed"] is True


def test_scenario_3_service_does_not_allow_change(server):
    overview = call_tool(server, "get_parcel_overview", parcel_id="LP-1003").structured_content
    assert (overview["status"], overview["is_late"]) == ("at_depot", True)
    assert overview["last_seen"]["depot"]["city"] == "Utrecht"
    assert overview["service"]["address_change_allowed"] is False


def test_scenario_4_someone_elses_parcel(server):
    error = error_of(call_tool(server, "get_parcel_overview", parcel_id="LP-1004"))
    assert error == {"code": "parcel_not_found", "message": "Parcel LP-1004 was not found."}


# The other tools


def test_last_seen_has_no_depot_after_delivery(server):
    overview = call_tool(server, "get_parcel_overview", parcel_id="LP-1005").structured_content
    assert overview["last_seen"]["what_happened"] == "Delivered to the address."
    assert overview["last_seen"]["depot"] is None


def test_list_my_parcels(server):
    parcels = call_tool(server, "list_my_parcels").structured_content["result"]
    assert [parcel["id"] for parcel in parcels] == ["LP-1001", "LP-1002", "LP-1003", "LP-1005", "LP-1006"]


def test_change_the_delivery_address(server, client):
    result = call_tool(server, "change_delivery_address", parcel_id="LP-1001", new_address=NEW_ADDRESS)
    assert result.structured_content == {"id": "AC-1", "parcel_id": "LP-1001", "new_address": NEW_ADDRESS}
    assert client.get("/parcels/LP-1001").json()["delivery_address"] == NEW_ADDRESS


@pytest.mark.parametrize("parcel_id", ["LP-1002", "LP-1003", "LP-1005"])
def test_refused_change_passes_on_the_apis_own_error(server, client, parcel_id):
    result = call_tool(server, "change_delivery_address", parcel_id=parcel_id, new_address=NEW_ADDRESS)
    from_api = client.post(f"/parcels/{parcel_id}/address-changes", json={"new_address": NEW_ADDRESS})
    assert from_api.status_code == 409
    assert error_of(result) == from_api.json()


def test_find_a_pickup_point_and_send_the_parcel_there(server, client):
    points = call_tool(server, "find_pickup_points", postal_code="3011 AB", country="NL").structured_content["result"]
    assert [point["id"] for point in points] == ["PP-01"]

    result = call_tool(server, "send_to_pickup_point", parcel_id="LP-1001", pickup_point_id="PP-01")
    assert not result.is_error
    assert client.get("/parcels/LP-1001").json()["pickup_point_id"] == "PP-01"


def test_open_a_claim(server):
    result = call_tool(server, "open_claim", parcel_id="LP-1001", reason="late", description="Where is it?")
    assert result.structured_content["id"] == "CL-1"


# What an agent sees


@pytest.mark.parametrize("tool, path", CHANGE_TOOLS.items())
def test_change_tools_use_the_apis_own_description(server, client, tool, path):
    operation = client.get("/openapi.json").json()["paths"][path]["post"]
    assert list_tools(server)[tool].description.rstrip() == operation["description"]  # a docstring ends with a line break


def test_tools_say_whether_they_change_something(server):
    read_only = {name: tool.annotations.read_only_hint for name, tool in list_tools(server).items()}
    assert read_only == {
        "get_parcel_overview": True,
        "list_my_parcels": True,
        "find_pickup_points": True,
        "change_delivery_address": False,
        "send_to_pickup_point": False,
        "open_claim": False,
    }


def test_the_agent_and_the_log_never_see_the_token(server, caplog):
    caplog.set_level(logging.DEBUG)
    tools = [tool.model_dump_json() for tool in list_tools(server).values()]
    found = call_tool(server, "get_parcel_overview", parcel_id="LP-1001").model_dump_json()
    refused = call_tool(server, "get_parcel_overview", parcel_id="LP-1004").model_dump_json()
    assert "lumo-demo" not in "".join(tools) + found + refused + caplog.text


# Its place next to the API


def test_the_server_uses_only_the_original_endpoints(server, log_file):
    call_tool(server, "get_parcel_overview", parcel_id="LP-1001")
    paths = [json.loads(line)["path"] for line in log_file.read_text().splitlines()]
    assert sorted(paths) == [
        "/depots/D-RTM", "/depots/D-UTR", "/parcels/LP-1001", "/parcels/LP-1001/events", "/services/STD"
    ]  # fmt: skip


def test_the_server_imports_nothing_from_the_api():
    for file in Path("mcp_server").glob("*.py"):
        assert "from api" not in file.read_text() and "import api" not in file.read_text()
