"""What every endpoint has in common: tokens, errors, the reset and the request log."""

import json

import pytest

from api.data.store import store
from helpers import JONAS, MILA, change_address


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic abc"}])
@pytest.mark.parametrize(
    "path",
    ["/parcels", "/parcels/LP-1001", "/parcels/LP-1001/events", "/parcels/LP-1001/address-change-options",
     "/depots/D-UTR", "/services/STD", "/pickup-points?postal_code=3011&country=NL", "/customers/me"],
)  # fmt: skip
def test_missing_or_wrong_token(client, path, headers):
    response = client.get(path, headers=headers)
    assert (response.status_code, response.json()["code"]) == (401, "unauthorized")


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_no_change_without_a_valid_token(client, headers):
    assert change_address(client, "LP-1001", headers=headers).status_code == 401
    assert store.address_changes == []


def test_profile_does_not_show_the_token(client):
    assert client.get("/customers/me", headers=JONAS).json().keys() == {"id", "name", "email", "address"}


def test_every_error_has_a_code_and_a_message(client):
    responses = [
        client.get("/nothing-here", headers=MILA),
        client.delete("/parcels", headers=MILA),
        client.get("/pickup-points", headers=MILA),
        client.get("/depots/D-XXX", headers=MILA),
        client.get("/services/XXX", headers=MILA),
    ]
    assert [r.status_code for r in responses] == [404, 405, 422, 404, 404]
    assert all(r.json().keys() == {"code", "message"} for r in responses)


def test_reset_restores_the_data(client):
    before = client.get("/parcels/LP-1001", headers=MILA).json()
    change_address(client, "LP-1001")
    assert client.get("/parcels/LP-1001", headers=MILA).json() != before

    store.reset()

    assert client.get("/parcels/LP-1001", headers=MILA).json() == before
    assert change_address(client, "LP-1001").json()["id"] == "AC-1"


def test_request_log_has_the_caller_but_never_the_token(client, log_file):
    client.get("/parcels/LP-1001", headers=MILA)
    change_address(client, "LP-1002")
    client.get("/parcels", headers={"Authorization": "Bearer wrong-secret"})

    text = log_file.read_text()
    entries = [json.loads(line) for line in text.splitlines()]
    assert [(e["method"], e["path"], e["caller"], e["status"]) for e in entries] == [
        ("GET", "/parcels/LP-1001", "C-100", 200),
        ("POST", "/parcels/LP-1002/address-changes", "C-100", 409),
        ("GET", "/parcels", None, 401),
    ]
    assert "lumo-demo" not in text and "wrong-secret" not in text
