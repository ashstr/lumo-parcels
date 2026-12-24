"""The four scenarios from docs/poc-design.md."""

import pytest

from api.data.store import store
from helpers import BELGIAN_ADDRESS, JONAS, MILA, NEW_ADDRESS, change_address, get_options


def look_up(client, parcel_id):
    """The parcel, and the calls needed to answer: where is it, and can its address still be changed?"""
    parcel = client.get(f"/parcels/{parcel_id}", headers=MILA).json()
    last_event = client.get(f"/parcels/{parcel_id}/events", headers=MILA).json()[-1]
    depot = client.get(f"/depots/{last_event['depot_id']}", headers=MILA).json()
    options = get_options(client, parcel_id).json()
    return parcel, last_event, depot, options


def test_scenario_1_late_at_depot_and_change_possible(client):
    parcel, last_event, depot, options = look_up(client, "LP-1001")
    assert (parcel["status"], parcel["is_late"]) == ("at_depot", True)
    assert last_event["type"] == "delayed"
    assert depot["city"] == "Utrecht"
    assert options == {
        "change_possible": True,
        "reason_code": None,
        "message": "The delivery address of parcel LP-1001 can still be changed.",
        "country": "NL",
    }

    assert change_address(client, "LP-1001").status_code == 201
    assert client.get("/parcels/LP-1001", headers=MILA).json()["delivery_address"] == NEW_ADDRESS


def test_scenario_2_late_but_out_for_delivery(client):
    parcel, last_event, depot, options = look_up(client, "LP-1002")
    assert (parcel["status"], parcel["is_late"]) == ("out_for_delivery", True)
    assert last_event["type"] == "out_for_delivery"
    assert depot["city"] == "Rotterdam"
    assert (options["change_possible"], options["reason_code"]) == (False, "parcel_out_for_delivery")

    response = change_address(client, "LP-1002")
    assert (response.status_code, response.json()["code"]) == (409, "parcel_out_for_delivery")


def test_scenario_3_late_and_service_does_not_allow_change(client):
    parcel, _, depot, options = look_up(client, "LP-1003")
    assert (parcel["status"], parcel["is_late"]) == ("at_depot", True)
    assert depot["city"] == "Utrecht"
    assert (options["change_possible"], options["reason_code"]) == (False, "service_does_not_allow_change")

    response = change_address(client, "LP-1003")
    assert (response.status_code, response.json()["code"]) == (409, "service_does_not_allow_change")


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", "", None),
        ("GET", "/events", None),
        ("GET", "/address-change-options", None),
        ("POST", "/address-changes", {"new_address": BELGIAN_ADDRESS}),
        ("POST", "/pickup-requests", {"pickup_point_id": "PP-03"}),
        ("POST", "/claims", {"reason": "late", "description": "Where is it?"}),
    ],
)
def test_scenario_4_someone_elses_parcel_looks_like_no_parcel(client, method, path, body):
    before = client.get("/parcels/LP-1004", headers=JONAS).json()

    other = client.request(method, f"/parcels/LP-1004{path}", json=body, headers=MILA)
    missing = client.request(method, f"/parcels/LP-9999{path}", json=body, headers=MILA)

    assert other.status_code == missing.status_code == 404
    assert other.json() == {"code": "parcel_not_found", "message": "Parcel LP-1004 was not found."}
    assert missing.json() == {"code": "parcel_not_found", "message": "Parcel LP-9999 was not found."}
    assert client.get("/parcels/LP-1004", headers=JONAS).json() == before
    assert store.address_changes == store.pickup_requests == store.claims == []
