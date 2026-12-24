"""The OpenAPI spec."""


def test_spec_does_not_give_away_scenario_answers(client):
    spec = client.get("/openapi.json").text
    for value in ["LP-1001", "LP-1002", "LP-1003", "LP-1004", "D-UTR", "Utrecht", '"STD"', '"ECO"']:
        assert value not in spec


def test_spec_has_eleven_described_endpoints_and_no_reset(client):
    paths = client.get("/openapi.json").json()["paths"]
    endpoints = [(path, operation) for path, methods in paths.items() for operation in methods.values()]
    assert len(endpoints) == 11
    assert all(operation["summary"] and operation["description"] for _, operation in endpoints)
    assert not any("reset" in path for path, _ in endpoints)
