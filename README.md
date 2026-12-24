# REST APIs and the MCP door

A small experiment: does an agent do better when it finds its way through a REST API by itself, or when it gets tools through MCP? The REST API stays the golden source in every setup.

Lumo Parcels is a made-up delivery company. All people, addresses and parcels are made up too.

So far this repo holds the REST API. The design is in [docs/poc-design.md](docs/poc-design.md).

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
tests/                    test_scenarios.py shows the API in use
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
