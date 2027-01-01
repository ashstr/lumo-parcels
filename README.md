# REST APIs and the MCP door

A small experiment: does an agent do better when it finds its way through a REST API by itself, or when it gets tools through MCP? The REST API stays the golden source in every setup.

This repo holds a REST API, two MCP servers in front of it, and a script that asks two coding agents the same question in four setups and counts what they do:

| Setup | The agent gets |
|---|---|
| A | A shell, and the address of the API and its spec |
| B | An MCP server with one tool for each endpoint |
| C | An MCP server with a few tools built around what a customer wants |
| A+ | The same as A, but the API has one extra endpoint that says whether the address can still be changed |

The question is: "My parcel LP-1001 is late. Where is it, and can I still send it to another address?" It is asked about four parcels, each in a different situation. The design, with the right answers, is in [docs/poc-design.md](docs/poc-design.md).

**This is an experiment, not production code.** Each MCP server acts for one fixed customer, with a demo token from its settings. There is no login.

Lumo Parcels is a made-up delivery company. All people, addresses, parcels and tokens in this repo are made up too. The tokens only work on this demo API, so they are not a leak.

## Results

The average of five rounds. Each column is 20 runs per agent: 4 parcels, 5 times.

| | A: REST | B: MCP, one tool per endpoint | C: MCP, customer tools | A+: REST, extra endpoint |
|---|---|---|---|---|
| Claude Code, right answers | 20 of 20 | 20 of 20 | 20 of 20 | 20 of 20 |
| Claude Code, input tokens | 48,661 | 15,832 | 9,527 | 56,069 |
| Claude Code, seconds | 10.7 | 7.5 | 6.0 | 10.7 |
| Codex, right answers | 20 of 20 | 20 of 20 | 20 of 20 | 16 of 20 |
| Codex, input tokens | 46,311 | 40,316 | 22,972 | 40,011 |
| Codex, seconds | 14.7 | 10.8 | 7.9 | 14.1 |

- In A, B and C all answers were right. MCP did not give better answers, but with it the agents needed fewer input tokens and less time.
- In A+ Codex was wrong 4 times out of 20. That is a sign, not proof.
- Compare the setups within one agent, not the two agents with each other. They have different models and built-in instructions.
- Measured on 29 December 2026, with Claude Code 2.1.358 (`claude-opus-5-6`) and Codex 0.180.0 (`gpt-6-luna`). The table of each round, with every run, is in [benchmark/results/](benchmark/results/).
- The limits: one small API, one main question and two coding agents. Other APIs, questions or agents can give other numbers.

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

## Run the benchmark

The script asks Claude Code and Codex the question in the four setups described at the top.

You need a Mac with both agents installed and logged in. The runs use your normal plan, so they count towards its limits.

```bash
caffeinate -i uv run python -m benchmark.run_round --results /path/to/raw-results
```

This does one round: 2 agents x 4 setups x 4 parcels = 32 runs, one at a time in a random order. `caffeinate -i` keeps the Mac awake. Choose a folder outside this repo, because the raw output can hold details of your account.

| Option | What it does |
|---|---|
| `--parcels LP-1001` | Only these parcels |
| `--with-empty` | Also one trivial question per agent, without API or tools |
| `--continue FOLDER` | Do the missing runs of an earlier round, for example after a usage limit |

For each run the script starts a fresh API on a free port, and the agent in a new empty folder without your settings. An agent can use only the tools of its setup and can't read this repo. While a round runs, don't run other servers on your computer that hold answers: with a shell, the agent can reach every local port.

The script stops when Claude Code has used 95% of a usage limit, because it can go on with paid extra usage after that. Codex doesn't report how much is left, so there it stops when the limit is reached.

The scores of a round are in `benchmark/results/`. A few words in those tables:

- **Tool calls**: calls to our tools, or shell commands in A and A+. One command can hold several API calls.
- **Missing, extra, failed**: API calls next to the list of expected calls in the design. The answer can still be right.
- **Input tokens**: all input of the whole run, including the part that came from the cache.
- **Not valid**: the agent didn't start, reached a limit or read our files. Such a run doesn't count. A timeout after 3 minutes, or an answer without the JSON, does count, as wrong.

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
benchmark/
  run_round.py            does the runs and saves the raw output: start here
  prompt.txt              the question
  setups.py               what the agent gets in A, A+, B and C
  scenarios.py            the four parcels, with the right answers and expected calls
  agents.py               how to start Claude Code and Codex, and read their output
  api_process.py          a fresh API for each run
  score.py                scores a run from its raw output
  table.py                writes the table of a round
  results/                one table per round
tests/                    test_scenarios.py shows the API in use, test_mcp_server.py the tools,
                          test_mirror_server.py the one-tool-per-endpoint server,
                          test_benchmark.py the scoring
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

## Licence

[MIT](LICENSE)
