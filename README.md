# REST APIs and the MCP door

A small experiment: does an agent do better when it finds its way through a REST API by itself, or when it gets tools through MCP? The REST API stays the golden source in every setup.

Lumo Parcels is a made-up delivery company. All people, addresses and parcels are made up too.

So far this repo holds the REST API and two MCP servers: one with tools built around what a customer wants, and one that mirrors the API. The design is in [docs/poc-design.md](docs/poc-design.md).

## Run it

You need [uv](https://docs.astral.sh/uv/).

```bash
uv run uvicorn api.main:app
```

The docs are at http://127.0.0.1:8000/docs and the spec is at http://127.0.0.1:8000/openapi.json. The demo tokens are in [api/data/data.json](api/data/data.json):

```bash
curl -H "Authorization: Bearer lumo-demo-mila-4c81" http://127.0.0.1:8000/parcels/LP-1001
```

The data has its own fixed "now", 15 December 2026, so a late parcel is late on every run.

By default you get the original API. Set `LUMO_ADDRESS_CHANGE_OPTIONS=on` to add one endpoint, `GET /parcels/{parcel_id}/address-change-options`, which says whether the delivery address can still be changed.

```bash
LUMO_ADDRESS_CHANGE_OPTIONS=on uv run uvicorn api.main:app
```

## Use it from an agent, through MCP

The MCP server in `mcp_server/` is a separate program between an agent and the API:

```
Claude  --(stdin and stdout)-->  MCP server  --(HTTP)-->  REST API
```

| Program | Who starts it |
|---|---|
| REST API | You, in a terminal, as above. Keep it running |
| MCP server | Claude, each time it needs it, with the command you give it below |

So you don't start the MCP server yourself. It has no address or port: Claude runs it in the background, talks to it directly, and stops it when it closes. If you do run it by hand, it prints nothing and waits.

The server needs two settings:

| Setting | What it is |
|---|---|
| `LUMO_API_URL` | The address of the API |
| `LUMO_API_TOKEN` | The customer's token. The agent never sees it |

Below, replace `/path/to/repo` with the full path of this folder.

### Claude Code

This adds the server for the folder you are in:

```bash
claude mcp add lumo-parcels -e LUMO_API_URL=http://127.0.0.1:8000 -e LUMO_API_TOKEN=lumo-demo-mila-4c81 -- uv run --directory /path/to/repo python -m mcp_server.server
```

Start `claude` and type `/mcp` to see whether it is connected.

### The Claude app on a Mac

Add this to `~/Library/Application Support/Claude/claude_desktop_config.json`, then quit the app completely and open it again. If the file already has `mcpServers`, add only the `lumo-parcels` part. The app may not find `uv` by its name alone, so use the full path that `which uv` gives.

```json
{
  "mcpServers": {
    "lumo-parcels": {
      "command": "/full/path/to/uv",
      "args": ["run", "--directory", "/path/to/repo", "python", "-m", "mcp_server.server"],
      "env": {
        "LUMO_API_URL": "http://127.0.0.1:8000",
        "LUMO_API_TOKEN": "lumo-demo-mila-4c81"
      }
    }
  }
}
```

Then ask: "Where is my parcel LP-1006?"

### Look at the tools with the MCP Inspector

The [MCP Inspector](https://github.com/modelcontextprotocol/inspector) is the official tool to look at an MCP server without an agent. You see each tool as an agent gets it, and can call it yourself. It needs [Node.js](https://nodejs.org) 22.23.4 or newer in version 22, 24.22.1 or newer in version 24, or 26.12.1 or newer.

Start the API, then run this in a second terminal. As above, replace `/path/to/repo`:

```bash
MCP_INSPECTOR_SECRET_STORE=memory npx @modelcontextprotocol/inspector -e LUMO_API_URL=http://127.0.0.1:8000 -e LUMO_API_TOKEN=lumo-demo-mila-4c81 uv run --directory /path/to/repo python -m mcp_server.server
```

The first time, it downloads the Inspector, which can take a few minutes. Then your browser opens. The Inspector starts the MCP server for you, just as Claude does:

1. Turn on the switch next to **Disconnected**.
2. Open **Tools** at the top. You see the six tools.
3. Choose `get_parcel_overview`, fill in `LP-1006` and press **Execute Tool**.

Stop it with Ctrl-C. `MCP_INSPECTOR_SECRET_STORE=memory` keeps the token out of your keychain.

To print the tools in the terminal instead:

```bash
npx @modelcontextprotocol/inspector --cli -e LUMO_API_URL=http://127.0.0.1:8000 -e LUMO_API_TOKEN=lumo-demo-mila-4c81 uv run --directory /path/to/repo python -m mcp_server.server --method tools/list
```

### The other server: one tool for each endpoint

`mcp_server/mirror_server.py` turns every endpoint of the API into a tool. It reads the names, descriptions, inputs and outputs from the OpenAPI spec when it starts, so start the API first. It is there to compare: what does it bring to design the tools around the customer instead?

To use it, replace `mcp_server.server` with `mcp_server.mirror_server` in any of the commands or settings above. Use one server at a time, because both are called `lumo-parcels`.

## Find your way in the code

Each topic has its own folder in `api/`. In every topic, `endpoints` files hold the URLs and `models.py` holds what goes in and out.

```
api/
  main.py                 puts the API together
  parcels/                the main topic
    parcel.py             the business rules: start here
    parcel_manager.py     what a customer can do with their parcels
    read_endpoints.py     look at a parcel
    options_endpoint.py   can the address still be changed? (off by default)
    change_endpoints.py   change a delivery, open a claim
    models.py             what goes in and out
    shared_docs.py        spec texts that both endpoint files use
  network/                depots, delivery services and pickup points
  customers/              the caller's profile
  data/                   data.json, and the store that loads it
  shared/                 token check, errors, request log, settings
mcp_server/
  server.py               starts the server and lists its tools
  tools.py                the tools, one method each: start here
  models.py               what goes in and out of the tools
  api_client.py           the HTTP calls to the API
  mirror_server.py        the other server: one tool for each endpoint, made from the spec
tests/                    test_scenarios.py shows the API in use, test_mcp_server.py the tools,
                          test_mirror_server.py the one-tool-per-endpoint server
```

A request to change an address goes through these files, in this order:

1. `shared/auth.py` finds the customer that belongs to the token.
2. `parcels/change_endpoints.py` receives the request.
3. `parcels/parcel_manager.py` finds the parcel and checks that it is the customer's.
4. `parcels/parcel.py` checks the rules and changes the address.

If a rule refuses, `shared/errors.py` turns that into the error response.

## Reset the data

Restart the server. All changes are kept in memory only, and the public API has no reset endpoint.

## Request log

Each request adds one JSON line with the time, method, path, caller and status. Set `LUMO_REQUEST_LOG` to give each run its own file. The default is `logs/requests.jsonl`.

```bash
LUMO_REQUEST_LOG=logs/run-001.jsonl uv run uvicorn api.main:app
```

## Test

```bash
uv run pytest
```
