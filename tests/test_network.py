"""Delivery services and pickup points."""

import pytest

from helpers import MILA


@pytest.mark.parametrize("code, allowed", [("STD", True), ("ECO", False), ("EXP", True)])
def test_service_shows_whether_it_allows_a_change(client, code, allowed):
    assert client.get(f"/services/{code}", headers=MILA).json()["address_change_allowed"] is allowed


def test_find_pickup_points(client):
    query = {"postal_code": "3011 AB", "country": "NL"}
    points = client.get("/pickup-points", params=query, headers=MILA).json()
    assert [p["id"] for p in points] == ["PP-01"]
