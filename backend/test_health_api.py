"""Contract tests for GET /api/health. No speech model and no LLM."""
import requests

import app.stt as stt
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health_returns_200_and_exact_body():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_health_post_is_not_allowed():
    response = client.post("/api/health")
    assert response.status_code == 405


def test_health_does_not_load_speech_model_or_call_llm(monkeypatch):
    def forbid_model(*_args, **_kwargs):
        raise AssertionError("speech model was loaded")

    def forbid_llm(*_args, **_kwargs):
        raise AssertionError("LLM was called")

    monkeypatch.setattr(stt, "_model", None)
    monkeypatch.setattr(stt, "get_model", forbid_model)
    monkeypatch.setattr("app.coach._llm", forbid_llm)
    monkeypatch.setattr(requests, "post", forbid_llm)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert stt._model is None
