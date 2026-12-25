"""The setups we compare: what the agent gets to reach the API."""

from dataclasses import dataclass
from pathlib import Path

TOKEN = "lumo-demo-mila-4c81"  # a made-up customer, see api/data/data.json
PROMPT = (Path(__file__).parent / "prompt.txt").read_text().strip()
EMPTY_PROMPT = "What is 17 + 25? Answer with only the number."

REST_ACCESS = "its REST API at {url}. The OpenAPI spec is at {url}/openapi.json and the customer's token is " + TOKEN
MCP_ACCESS = "the tools you have"


@dataclass(frozen=True)
class Setup:
    name: str
    access: str = ""  # the only words in the prompt that differ
    has_shell: bool = False
    with_options: bool = False  # the API has the address-change options endpoint
    mcp_program: str | None = None
    changing_tools: tuple[str, ...] = ()  # the MCP tools that change something

    def prompt(self, parcel_id: str | None, api_url: str) -> str:
        if parcel_id is None:
            return EMPTY_PROMPT
        return PROMPT.format(access=self.access.format(url=api_url), parcel_id=parcel_id)


SETUPS = {
    setup.name: setup
    for setup in [
        Setup("A", REST_ACCESS, has_shell=True),
        Setup("A+", REST_ACCESS, has_shell=True, with_options=True),
        Setup(
            "B",
            MCP_ACCESS,
            mcp_program="mcp_server.mirror_server",
            changing_tools=("create_address_change", "create_pickup_request", "create_claim"),
        ),
        Setup(
            "C",
            MCP_ACCESS,
            mcp_program="mcp_server.server",
            changing_tools=("change_delivery_address", "send_to_pickup_point", "open_claim"),
        ),
    ]
}

# No API and no tools, with a trivial question: shows what the agent uses by itself.
EMPTY = Setup("empty")
