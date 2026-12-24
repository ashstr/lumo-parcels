"""The rules about parcels, beyond the four scenarios."""

import pytest

from api.data.store import store
from helpers import BELGIAN_ADDRESS, JONAS, MILA, NEW_ADDRESS, change_address, get_options

ALL_PARCEL_IDS = sorted(store.parcels)


def test_list_shows_only_own_parcels(client):
    ids = [p["id"] for p in client.get("/parcels", headers=MILA).json()]
    assert ids == ["LP-1001", "LP-1002", "LP-1003", "LP-1005", "LP-1006"]


def test_on_time_and_finished_parcels_are_not_late(client):
    late = {p["id"]: p["is_late"] for p in client.get("/parcels", headers=MILA).json()}
    assert late["LP-1005"] is False
    assert late["LP-1006"] is False


def test_new_address_must_be_in_the_same_country(client):
    response = change_address(client, "LP-1001", BELGIAN_ADDRESS)
    assert (response.status_code, response.json()["code"]) == (409, "different_country")
    assert client.get("/parcels/LP-1001", headers=MILA).json()["delivery_address"]["country"] == "NL"


@pytest.mark.parametrize(
    "parcel_id, headers, code",
    [("LP-1005", MILA, "parcel_delivered"), ("LP-1007", JONAS, "parcel_returned")],
)
def test_finished_parcels_cannot_change(client, parcel_id, headers, code):
    options = get_options(client, parcel_id, headers).json()
    assert (options["change_possible"], options["reason_code"]) == (False, code)

    response = change_address(client, parcel_id, headers=headers)
    assert (response.status_code, response.json()["code"]) == (409, code)


@pytest.mark.parametrize("parcel_id", ALL_PARCEL_IDS)
def test_options_and_the_change_itself_agree(client, parcel_id):
    headers = MILA if store.parcels[parcel_id].customer_id == "C-100" else JONAS
    options = get_options(client, parcel_id, headers).json()
    address = {"NL": NEW_ADDRESS, "BE": BELGIAN_ADDRESS}[options["country"]]

    response = change_address(client, parcel_id, address, headers)

    if options["change_possible"]:
        assert options["reason_code"] is None
        assert response.status_code == 201
    else:
        assert response.status_code == 409
        assert response.json() == {"code": options["reason_code"], "message": options["message"]}


def test_reading_the_options_changes_nothing(client):
    before = client.get("/parcels/LP-1001", headers=MILA).json()
    get_options(client, "LP-1001")
    assert client.get("/parcels/LP-1001", headers=MILA).json() == before
    assert store.address_changes == []


@pytest.mark.parametrize(
    "parcel_id, point_id, status, code",
    [
        ("LP-1001", "PP-01", 201, None),
        ("LP-1001", "PP-99", 404, "pickup_point_not_found"),
        ("LP-1001", "PP-03", 409, "different_country"),
        ("LP-1002", "PP-01", 409, "parcel_out_for_delivery"),
        ("LP-1003", "PP-01", 409, "service_does_not_allow_change"),
    ],
)
def test_pickup_request_follows_the_same_rules(client, parcel_id, point_id, status, code):
    response = client.post(
        f"/parcels/{parcel_id}/pickup-requests", json={"pickup_point_id": point_id}, headers=MILA
    )
    assert (response.status_code, response.json().get("code")) == (status, code)


def test_open_a_claim(client):
    body = {"reason": "late", "description": "It should have been here on Saturday."}
    response = client.post("/parcels/LP-1001/claims", json=body, headers=MILA)
    assert response.status_code == 201
    assert response.json()["id"] == "CL-1"
