import json
import re
import wave
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from app import main, stt, coach


@pytest.fixture
def wav_bytes():
    buffer = BytesIO()
    samples = (np.sin(
        2 * np.pi * 150 * np.arange(16000) / 16000
    ) * 8000).astype("<i2")

    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(samples.tobytes())

    return buffer.getvalue()


@pytest.fixture
def call_api(tmp_path, monkeypatch):
    calls = tmp_path / "calls"
    calls.mkdir()

    converted = tmp_path / "converted.wav"
    raw_paths = []

    def convert(raw):
        raw_paths.append(Path(raw))
        converted.write_bytes(Path(raw).read_bytes())
        return str(converted)

    monkeypatch.setattr(main, "CALLS_DIR", calls)
    monkeypatch.setattr(stt, "convert_to_wav16k", convert)
    monkeypatch.setattr(coach, "_llm", lambda *a, **kw: None)

    monkeypatch.setattr(stt, "transcribe_file", lambda path: [{
        "text": "Hello, thank you for taking the call",
        "start": 0.0,
        "end": 1.0,
        "words": []
    }])

    return TestClient(main.app), calls, converted, raw_paths


def test_missing_recording(call_api):
    client, calls, _, _ = call_api
    assert client.post("/api/calls/upload").status_code == 422
    assert not list(calls.iterdir())


def test_successful_call(call_api, wav_bytes):
    client, calls, _, _ = call_api

    response = client.post(
        "/api/calls/upload",
        files={"file": ("call.wav", wav_bytes, "audio/wav")}
    )

    assert response.status_code == 200
    result = response.json()

    assert re.fullmatch(r"[0-9a-f]{12}", result["id"])
    assert result["filename"] == "call.wav"
    assert result["utterances"]
    assert 0 <= result["engagement"]["score"] <= 100
    assert result["summary"]["engine"] == "rules"

    saved = calls / f'{result["id"]}.json'
    assert json.loads(saved.read_text()) == result


def test_no_speech(call_api, wav_bytes, monkeypatch):
    client, calls, _, _ = call_api

    monkeypatch.setattr(stt, "transcribe_file", lambda path: [])

    response = client.post(
        "/api/calls/upload",
        files={"file": ("call.wav", wav_bytes, "audio/wav")}
    )

    assert response.status_code == 422
    assert not list(calls.iterdir())


def test_audio_cleanup(call_api, wav_bytes):
    client, _, converted, raw_paths = call_api

    response = client.post(
        "/api/calls/upload",
        files={"file": ("call.wav", wav_bytes, "audio/wav")}
    )

    assert response.status_code == 200
    assert all(not path.exists() for path in raw_paths)
    assert not converted.exists()
@pytest.mark.parametrize("filename, content, expected", [
    ("document.txt", b"invalid audio", 415),
    ("empty.wav", b"", 422),
])
def test_invalid_upload(call_api, filename, content, expected):
    client, calls, converted, raw_paths = call_api

    response = client.post(
        "/api/calls/upload",
        files={"file": (filename, content)}
    )

    assert response.status_code == expected
    assert not list(calls.iterdir())
    assert not raw_paths
    assert not converted.exists()


@pytest.mark.parametrize("exceeds_limit, expected", [
    (False, 200),
    (True, 413),
])
def test_audio_size_limit(
    call_api, wav_bytes, monkeypatch, exceeds_limit, expected
):
    client, calls, _, _ = call_api
    limit = len(wav_bytes) - int(exceeds_limit)

    monkeypatch.setattr(main, "MAX_AUDIO_UPLOAD_BYTES", limit)

    response = client.post(
        "/api/calls/upload",
        files={"file": ("call.wav", wav_bytes, "audio/wav")}
    )

    assert response.status_code == expected
    assert bool(list(calls.iterdir())) == (expected == 200)


REAL_CONVERT = stt.convert_to_wav16k


@pytest.mark.parametrize("failure, expected", [
    ("corrupted", 422),
    ("unavailable", 500),
    ("timeout", 500),
])
def test_conversion_failure_cleanup(
    call_api, monkeypatch, failure, expected
):
    import subprocess

    client, calls, _, _ = call_api
    paths = []

    def failed_conversion(cmd, **kwargs):
        paths.extend([
            Path(cmd[cmd.index("-i") + 1]),
            Path(cmd[-1])
        ])

        assert kwargs["timeout"] == 120

        if failure == "unavailable":
            raise FileNotFoundError("ffmpeg")
        if failure == "timeout":
            raise subprocess.TimeoutExpired(cmd, 120)

        paths[-1].write_bytes(b"partial output")
        return subprocess.CompletedProcess(
            cmd, 1, b"", b"Invalid audio"
        )

    monkeypatch.setattr(stt, "convert_to_wav16k", REAL_CONVERT)
    monkeypatch.setattr(stt.subprocess, "run", failed_conversion)

    response = client.post(
        "/api/calls/upload",
        files={"file": ("corrupted.wav", b"invalid audio")}
    )

    assert response.status_code == expected
    assert not list(calls.iterdir())
    assert paths
    assert all(not path.exists() for path in paths)


def test_analysis_failure_cleanup(call_api, wav_bytes, monkeypatch):
    client, calls, converted, raw_paths = call_api

    def fail(path):
        raise RuntimeError("Analysis unavailable")

    monkeypatch.setattr(main, "analyze_call", fail)

    response = client.post(
        "/api/calls/upload",
        files={"file": ("call.wav", wav_bytes)}
    )

    assert response.status_code == 500
    assert not list(calls.iterdir())
    assert not converted.exists()
    assert all(not path.exists() for path in raw_paths)
