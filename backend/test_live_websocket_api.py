import numpy as np
import pytest

from fastapi.testclient import TestClient
from app import main, stt, coach


class FakeStreamingSession:
    def accept(self, chunk):
        if chunk == b"\x01\x00":
            return {
                "type": "partial",
                "text": "Hello"
            }

        responses = {
            b"\x02\x00": ("Hello, thank you for your time", 1),
            b"\x03\x00": ("How much does the demo cost?", 5),
            b"\x04\x00": ("Let me explain the product", 20),
        }

        text, end = responses[chunk]

        return {
            "type": "final",
            "utterance": {
                "text": text,
                "start": end - 1,
                "end": end,
                "words": []
            }
        }

    def finish(self):
        return []

    def pcm(self):
        return np.zeros(320000, dtype=np.float32)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        stt, "StreamingSession", FakeStreamingSession
    )
    monkeypatch.setattr(
        coach, "_llm", lambda *args, **kwargs: None
    )

    with TestClient(main.app) as client:
        yield client


def test_partial_transcription(client):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_bytes(b"\x01\x00")

        assert ws.receive_json() == {
            "type": "partial",
            "text": "Hello"
        }


def test_live_conversation(client):
    with client.websocket_connect("/ws/live") as ws:

        ws.send_bytes(b"\x02\x00")

        utterance = ws.receive_json()
        assert utterance["type"] == "utterance"
        assert utterance["role"] == "sales"

        engagement = ws.receive_json()
        assert engagement["type"] == "engagement"
        assert engagement["score"] == 50

        assert ws.receive_json()["type"] == "tip"

        ws.send_json({
            "event": "speaker",
            "role": "client"
        })

        ws.send_bytes(b"\x03\x00")

        utterance = ws.receive_json()
        assert utterance["type"] == "utterance"
        assert utterance["role"] == "client"

        engagement = ws.receive_json()
        assert engagement["type"] == "engagement"
        assert engagement["score"] > 50

        ws.send_json({
            "event": "speaker",
            "role": "sales"
        })

        ws.send_bytes(b"\x04\x00")

        assert ws.receive_json()["type"] == "utterance"
        assert ws.receive_json()["type"] == "engagement"
        assert ws.receive_json()["type"] == "tip"

        ws.send_json({"event": "end"})

        result = ws.receive_json()

        assert result["type"] == "summary"
        assert result["summary"]["engine"] == "rules"
        assert 0 <= result["engagement"]["score"] <= 100
@pytest.mark.parametrize("message", [
    "{invalid JSON",
    "[]",
    "null",
    '{"event":"unknown"}',
    '{"event":"speaker","role":"manager"}',
    '{"event":"speaker"}',
    '{"event":"speaker","role":[]}',
])
def test_invalid_control_message(client, message):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_text(message)
        ws.send_bytes(b"\x01\x00")

        assert ws.receive_json()["type"] == "error"
        assert ws.receive_json()["type"] == "partial"


@pytest.mark.parametrize("audio", [
    b"",
    b"\x01",
    b"\x01\x02\x03"
])
def test_invalid_audio_frame(client, audio):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_bytes(audio)
        ws.send_bytes(b"\x01\x00")

        assert ws.receive_json()["type"] == "error"
        assert ws.receive_json()["type"] == "partial"
def test_end_flushes_and_closes(client, monkeypatch):
    import asyncio
    import json
    from fastapi import WebSocket

    monkeypatch.setattr(
        FakeStreamingSession,
        "finish",
        lambda self: [{
            "text": "Thank you for your time",
            "start": 0,
            "end": 1,
            "words": []
        }]
    )

    messages = iter([
        {"type": "websocket.connect"},
        {
            "type": "websocket.receive",
            "text": '{"event":"end"}'
        },
        {"type": "websocket.disconnect", "code": 1000}
    ])

    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    ws = WebSocket(
        {"type": "websocket"},
        receive,
        send
    )

    asyncio.run(main.live_session(ws))

    payloads = [
        json.loads(m["text"])
        for m in sent
        if m["type"] == "websocket.send"
    ]

    assert [p["type"] for p in payloads] == [
        "utterance", "engagement", "tip", "summary"
    ]

    assert payloads[0]["text"] == "Thank you for your time"
    assert sent[-1]["type"] == "websocket.close"
    assert sent[-1]["code"] == 1000
