# REST APIs and the MCP door

A small experiment: does an agent do better when it finds its way through a REST API by itself, or when it gets tools through MCP? The REST API stays the golden source in every setup.

Lumo Parcels is a made-up delivery company. All people, addresses and parcels are made up too.

So far this repo holds the REST API. The design is in [docs/poc-design.md](docs/poc-design.md).

## Run it

You need [uv](https://docs.astral.sh/uv/).

```bash
uv run uvicorn api.main:app
```

The docs are at http://127.0.0.1:8000/docs and the spec is at http://127.0.0.1:8000/openapi.json. The demo tokens are in [api/data.json](api/data.json):

```bash
curl -H "Authorization: Bearer lumo-demo-mila-4c81" http://127.0.0.1:8000/parcels/LP-1001
```

The data has its own fixed "now", 15 December 2026, so a late parcel is late on every run.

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
