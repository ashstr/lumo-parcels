"""Set-up that pytest gives to every test: fresh data and a separate request log.

The tests run with the address-change options on. test_original_api.py covers the API without them.
"""

import os

import pytest
from fastapi.testclient import TestClient

os.environ["LUMO_ADDRESS_CHANGE_OPTIONS"] = "on"  # before the API is loaded, because it reads this once

from api.data.store import store  # noqa: E402
from api.main import app  # noqa: E402


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "requests.jsonl"
    monkeypatch.setenv("LUMO_REQUEST_LOG", str(path))
    return path


@pytest.fixture
def client(log_file):
    store.reset()
    return TestClient(app)
