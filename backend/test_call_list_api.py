import json
import os

import pytest
from fastapi.testclient import TestClient
from app import main


@pytest.fixture
def call_history(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CALLS_DIR", tmp_path)
    return TestClient(
        main.app, raise_server_exceptions=False
    ), tmp_path


def save_call(directory, call_id, filename, score, timestamp):
    path = directory / f"{call_id}.json"
    path.write_text(json.dumps({
        "id": call_id,
        "filename": filename,
        "engagement": {"level": "warm", "score": score},
        "utterances": [{"text": "Example conversation"}]
    }))
    os.utime(path, (timestamp, timestamp))


def test_empty_call_history(call_history):
    client, directory = call_history
    (directory / "notes.txt").write_text("Not a call")

    response = client.get("/api/calls")
    assert response.status_code == 200
    assert response.json() == []


def test_calls_sorted_newest_first(call_history):
    client, directory = call_history

    save_call(directory, "aaaaaaaaaaaa", "old.wav", 40, 100)
    save_call(directory, "bbbbbbbbbbbb", "new.wav", 65, 200)

    response = client.get("/api/calls")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": "bbbbbbbbbbbb",
            "filename": "new.wav",
            "level": "warm",
            "score": 65
        },
        {
            "id": "aaaaaaaaaaaa",
            "filename": "old.wav",
            "level": "warm",
            "score": 40
        }
    ]


def test_legacy_record_without_engagement(call_history):
    client, directory = call_history

    (directory / "aaaaaaaaaaaa.json").write_text(json.dumps({
        "id": "aaaaaaaaaaaa",
        "filename": "legacy.wav"
    }))

    response = client.get("/api/calls")

    assert response.status_code == 200
    assert response.json()[0]["score"] is None


@pytest.mark.parametrize("invalid_record", [
    "{broken JSON",
    '{"filename": "missing-id.wav"}',
    '{"id": "cccccccccccc", "engagement": null}'
])
def test_corrupt_record_does_not_break_history(
    call_history, invalid_record
):
    client, directory = call_history

    save_call(directory, "aaaaaaaaaaaa", "valid.wav", 65, 100)
    (directory / "cccccccccccc.json").write_text(invalid_record)

    response = client.get("/api/calls")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == "aaaaaaaaaaaa"
