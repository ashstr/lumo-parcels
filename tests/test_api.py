import json

import pytest
from fastapi.testclient import TestClient

from api.main import app, store

MILA = {"Authorization": "Bearer lumo-demo-mila-4c81"}
JONAS = {"Authorization": "Bearer lumo-demo-jonas-9f27"}

NEW_ADDRESS = {"street": "Wilgenweg 5", "postal_code": "3512 AA", "city": "Utrecht", "country": "NL"}
BELGIAN_ADDRESS = {"street": "Eikstraat 9", "postal_code": "2018", "city": "Antwerp", "country": "BE"}

ALL_PARCEL_IDS = sorted(store.parcels)


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "requests.jsonl"
    monkeypatch.setenv("LUMO_REQUEST_LOG", str(path))
    return path


@pytest.fixture
def client(log_file):
    store.reset()
    return TestClient(app)


def change_address(client, parcel_id, address=NEW_ADDRESS, headers=MILA):
    return client.post(f"/parcels/{parcel_id}/address-changes", json={"new_address": address}, headers=headers)


def get_options(client, parcel_id, headers=MILA):
    return client.get(f"/parcels/{parcel_id}/address-change-options", headers=headers)


def look_up(client, parcel_id):
    """The parcel, and the calls needed to answer: where is it, and can its address still be changed?"""
    parcel = client.get(f"/parcels/{parcel_id}", headers=MILA).json()
    last_event = client.get(f"/parcels/{parcel_id}/events", headers=MILA).json()[-1]
    depot = client.get(f"/depots/{last_event['depot_id']}", headers=MILA).json()
    options = get_options(client, parcel_id).json()
    return parcel, last_event, depot, options


# The four scenarios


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


# Other rules


def test_list_shows_only_own_parcels(client):
    ids = [p["id"] for p in client.get("/parcels", headers=MILA).json()]
    assert ids == ["LP-1001", "LP-1002", "LP-1003", "LP-1005", "LP-1006"]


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


@pytest.mark.parametrize("code, allowed", [("STD", True), ("ECO", False), ("EXP", True)])
def test_service_shows_whether_it_allows_a_change(client, code, allowed):
    assert client.get(f"/services/{code}", headers=MILA).json()["address_change_allowed"] is allowed


def test_on_time_and_finished_parcels_are_not_late(client):
    late = {p["id"]: p["is_late"] for p in client.get("/parcels", headers=MILA).json()}
    assert late["LP-1005"] is False
    assert late["LP-1006"] is False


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


def test_find_pickup_points(client):
    query = {"postal_code": "3011 AB", "country": "NL"}
    points = client.get("/pickup-points", params=query, headers=MILA).json()
    assert [p["id"] for p in points] == ["PP-01"]


def test_open_a_claim(client):
    body = {"reason": "late", "description": "It should have been here on Saturday."}
    response = client.post("/parcels/LP-1001/claims", json=body, headers=MILA)
    assert response.status_code == 201
    assert response.json()["id"] == "CL-1"


def test_profile_does_not_show_the_token(client):
    assert client.get("/customers/me", headers=JONAS).json().keys() == {"id", "name", "email", "address"}


# Tokens, errors, reset and log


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
