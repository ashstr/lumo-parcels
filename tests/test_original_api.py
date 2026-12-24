"""The original API: the address-change options are off, which is the default.

The setting is read once at the start, so these tests ask a new Python process.
"""

import json
import os
import subprocess
import sys

import pytest

from helpers import MILA

ASK_THE_API = """
import json, sys
from fastapi.testclient import TestClient
from api.main import app

path, headers = json.loads(sys.argv[1])
response = TestClient(app).get(path, headers=headers)
print(json.dumps([response.status_code, response.json()]))
"""


def start_and_get(path, log_file, setting=None):
    """Start the API with this setting (None: not set) and make one GET request."""
    environment = {**os.environ, "LUMO_REQUEST_LOG": str(log_file)}
    del environment["LUMO_ADDRESS_CHANGE_OPTIONS"]
    if setting is not None:
        environment["LUMO_ADDRESS_CHANGE_OPTIONS"] = setting
    command = [sys.executable, "-c", ASK_THE_API, json.dumps([path, MILA])]
    return subprocess.run(command, env=environment, capture_output=True, text=True)


@pytest.mark.parametrize("setting", [None, "off"])
def test_options_endpoint_does_not_exist(log_file, setting):
    status, body = json.loads(start_and_get("/parcels/LP-1001/address-change-options", log_file, setting).stdout)
    assert (status, body["code"]) == (404, "path_not_found")


def test_spec_does_not_mention_the_options(log_file):
    _, spec = json.loads(start_and_get("/openapi.json", log_file).stdout)
    assert sum(len(methods) for methods in spec["paths"].values()) == 10
    assert "address-change-options" not in json.dumps(spec)
    assert "AddressChangeOptions" not in json.dumps(spec)

    description = spec["components"]["schemas"]["Service"]["properties"]["address_change_allowed"]["description"]
    assert "see POST /parcels/{parcel_id}/address-changes." in description


def test_the_other_endpoints_still_work(log_file):
    status, parcel = json.loads(start_and_get("/parcels/LP-1001", log_file).stdout)
    assert (status, parcel["status"]) == (200, "at_depot")


def test_an_unknown_value_stops_the_server(log_file):
    result = start_and_get("/parcels", log_file, "yes")
    assert result.returncode != 0
    assert "KeyError: 'yes'" in result.stderr
