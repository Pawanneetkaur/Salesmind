import json
import pytest
from fastapi.testclient import TestClient
from app import main


@pytest.fixture
def call_detail(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CALLS_DIR", tmp_path)
    return TestClient(
        main.app, raise_server_exceptions=False
    ), tmp_path


def test_existing_call(call_detail):
    client, directory = call_detail

    record = {
        "id": "aaaaaaaaaaaa",
        "filename": "sales-call.wav",
        "utterances": [{"text": "Hello", "role": "sales"}],
        "engagement": {"score": 65, "level": "warm"},
        "summary": {"outcome": "Follow up"}
    }

    (directory / "aaaaaaaaaaaa.json").write_text(json.dumps(record))

    response = client.get("/api/calls/aaaaaaaaaaaa")
    assert response.status_code == 200
    assert response.json() == record


def test_missing_call(call_detail):
    client, _ = call_detail
    assert client.get("/api/calls/aaaaaaaaaaaa").status_code == 404


def test_unsupported_method(call_detail):
    client, _ = call_detail
    assert client.delete("/api/calls/aaaaaaaaaaaa").status_code == 405


@pytest.mark.parametrize("call_id", [
    "short",
    "gggggggggggg",
    "ABCDEF123456"
])
def test_invalid_call_id(call_detail, call_id):
    client, _ = call_detail

    response = client.get(f"/api/calls/{call_id}")
    assert response.status_code == 422


@pytest.mark.parametrize("invalid_record", [
    "{broken JSON",
    "[]",
    '{"id": "bbbbbbbbbbbb"}'
])
def test_corrupt_call_record(call_detail, invalid_record):
    client, directory = call_detail

    path = directory / "aaaaaaaaaaaa.json"
    path.write_text(invalid_record)

    response = client.get("/api/calls/aaaaaaaaaaaa")

    assert response.status_code == 500
    assert response.json() == {"detail": "Call record is unreadable"}
    assert path.read_text() == invalid_record
