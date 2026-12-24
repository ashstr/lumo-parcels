"""Set-up that pytest gives to every test: fresh data and a separate request log."""

import pytest
from fastapi.testclient import TestClient

from api.data.store import store
from api.main import app


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "requests.jsonl"
    monkeypatch.setenv("LUMO_REQUEST_LOG", str(path))
    return path


@pytest.fixture
def client(log_file):
    store.reset()
    return TestClient(app)
