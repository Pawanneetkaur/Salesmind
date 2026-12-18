"""SalesMind API.

REST  /api/calls/upload   – batch pipeline for recorded calls
WS    /ws/live            – streaming pipeline for live microphone sessions
REST  /api/knowledge      – KT document management (RAG corpus)

Both pipelines share the same analysis core: STT -> tone -> engagement -> coach.
"""
import asyncio
import json
import logging
import re
import os
import tempfile
import uuid
from pathlib import Path

import numpy as np
from fastapi import (FastAPI, File, UploadFile, WebSocket,
                     WebSocketDisconnect, HTTPException)
from fastapi.middleware.cors import CORSMiddleware

from . import stt, tone
from .config import CALLS_DIR, SAMPLE_RATE
from .coach import live_tip, post_call_summary
from .engagement import EngagementTracker
from .rag import kb

app = FastAPI(title="SalesMind")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health():
    return {"ok": True}


# ------------------------------------------------------------- knowledge/RAG

@app.get("/api/knowledge")
def list_knowledge():
    return {"documents": kb.documents(), "chunks": len(kb.chunks)}


MAX_KNOWLEDGE_UPLOAD_BYTES = 10 * 1024 * 1024

@app.post("/api/knowledge")
async def upload_knowledge(file: UploadFile = File(...)):
    if not file.filename.lower().endswith((".md", ".txt", ".pdf", ".docx")):
        raise HTTPException(400, "Supported: .md .txt .pdf .docx")
    data = await file.read(MAX_KNOWLEDGE_UPLOAD_BYTES + 1)
    if len(data) > MAX_KNOWLEDGE_UPLOAD_BYTES:
        raise HTTPException(413, "Document exceeds 10 MiB limit")

    try:
        n = kb.add_document(file.filename, data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"filename": file.filename, "chunks_indexed": n}


# --------------------------------------------------------- batch (recorded)

def identify_salesperson(utterances: list[dict]) -> str:
    """Heuristic: the salesperson usually opens the call and talks more."""
    if not utterances:
        return "A"
    words = {"A": 0, "B": 0}
    for u in utterances:
        words[u["speaker"]] += len(u["text"].split())
    opener = utterances[0]["speaker"]
    dominant = max(words, key=words.get)
    return opener if opener == dominant else dominant


def analyze_call(wav_path: str) -> dict:
    utterances = stt.transcribe_file(wav_path)
    if not utterances:
        return {"error": "No speech detected in the audio."}
    pcm = stt.load_pcm(wav_path)
    stt.assign_speakers(utterances, pcm)
    for u in utterances:
        tone.analyze_utterance(u, pcm)

    salesperson = identify_salesperson(utterances)
    tracker = EngagementTracker()
    timeline = []
    for u in utterances:
        state = tracker.update(u, is_client=(u["speaker"] != salesperson))
        u["role"] = "sales" if u["speaker"] == salesperson else "client"
        timeline.append({"time": u["end"], "score": state["score"],
                         "mode": state["mode"]})

    engagement = tracker.state(utterances[-1]["end"])
    summary = post_call_summary(utterances, engagement, salesperson)
    return {
        "utterances": [
            {k: u[k] for k in ("text", "start", "end", "role", "tone")}
            for u in utterances
        ],
        "engagement": engagement,
        "engagement_timeline": timeline,
        "summary": summary,
    }


MAX_AUDIO_UPLOAD_BYTES = 50 * 1024 * 1024
SUPPORTED_AUDIO_FORMATS = {".wav", ".mp3", ".m4a", ".webm", ".ogg", ".flac", ".aac", ".opus", ".aiff", ".aif", ".wma"}

@app.post("/api/calls/upload")
async def upload_call(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_AUDIO_FORMATS:
        raise HTTPException(415, "Unsupported audio format")

    data = await file.read(MAX_AUDIO_UPLOAD_BYTES + 1)
    if len(data) > MAX_AUDIO_UPLOAD_BYTES:
        raise HTTPException(413, "Recording exceeds 50 MiB limit")
    if not data:
        raise HTTPException(422, "Recording is empty")

    with tempfile.NamedTemporaryFile(
        suffix=suffix, delete=False
    ) as temp:
        raw = temp.name
    wav = None
    try:
        with open(raw, "wb") as f:
            f.write(data)

        wav = await asyncio.to_thread(stt.convert_to_wav16k, raw)
        result = await asyncio.to_thread(analyze_call, wav)

        if "error" in result:
            raise HTTPException(422, result["error"])

    except stt.AudioDecodeError as e:
        raise HTTPException(422, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(500, str(e)) from e
    finally:
        Path(raw).unlink(missing_ok=True)
        if wav is not None:
            Path(wav).unlink(missing_ok=True)
    call_id = uuid.uuid4().hex[:12]
    result["id"] = call_id
    result["filename"] = file.filename
    (CALLS_DIR / f"{call_id}.json").write_text(json.dumps(result))
    return result


@app.get("/api/calls")
def list_calls():
    records = []

    for p in CALLS_DIR.glob("*.json"):
        try:
            modified = p.stat().st_mtime
            d = json.loads(p.read_text())

            if not isinstance(d, dict) or d.get("id") != p.stem:
                raise ValueError("Invalid call ID")

            engagement = d.get("engagement", {})

            if not isinstance(engagement, dict):
                raise ValueError("Invalid engagement data")

            records.append((modified, p.name, {
                "id": d["id"],
                "filename": d.get("filename", ""),
                "level": engagement.get("level"),
                "score": engagement.get("score")
            }))

        except (OSError, ValueError) as exc:
            logging.getLogger(__name__).warning(
                "Skipping invalid call record %s: %s", p.name, exc
            )

    records.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in records]


@app.get("/api/calls/{call_id}")
def get_call(call_id: str):
    if not re.fullmatch(r"[0-9a-f]{12}", call_id):
        raise HTTPException(422, "Invalid call ID")

    p = CALLS_DIR / f"{call_id}.json"

    try:
        record = json.loads(p.read_text())

        if not isinstance(record, dict) or record.get("id") != call_id:
            raise ValueError("Invalid stored call record")

        if not isinstance(record.get("engagement", {}), dict):
            raise ValueError("Invalid engagement data")

        return record

    except FileNotFoundError as exc:
        raise HTTPException(404, "Call not found") from exc

    except (OSError, ValueError) as exc:
        logging.getLogger(__name__).warning(
            "Unreadable call record %s", call_id
        )
        raise HTTPException(500, "Call record is unreadable") from exc


# ------------------------------------------------------------- live (stream)

TIP_INTERVAL_S = 18  # minimum seconds between coaching tips


@app.websocket("/ws/live")
async def live_session(ws: WebSocket):
    """Protocol:
      client -> binary frames: PCM16 mono 16 kHz audio
      client -> text frames:   {"event":"speaker","role":"sales"|"client"}
                               {"event":"end"}
      server -> {"type":"partial"|"utterance"|"engagement"|"tip"|"summary"}
    In live mode the mic mostly captures the salesperson; the UI provides a
    toggle to mark who is currently speaking (speakerphone use case).
    """
    await ws.accept()
    session = stt.StreamingSession()
    tracker = EngagementTracker()
    utterances: list[dict] = []
    current_role = "sales"
    last_tip_t = -999.0
    recent_text: list[str] = []

    async def handle_final(u: dict):
        nonlocal last_tip_t
        u["role"] = current_role
        u["speaker"] = "A" if current_role == "sales" else "B"
        tone.analyze_utterance(u, None)  # prosody added post-call from buffer
        state = tracker.update(u, is_client=(current_role == "client"))
        utterances.append(u)
        recent_text.append(f"[{current_role.upper()}] {u['text']}")
        await ws.send_json({"type": "utterance", "text": u["text"],
                            "role": current_role, "tone": u["tone"]})
        await ws.send_json({"type": "engagement", **state})
        if u["end"] - last_tip_t >= TIP_INTERVAL_S:
            last_tip_t = u["end"]
            tip = await asyncio.to_thread(
                live_tip, "\n".join(recent_text[-10:]), state, u["tone"])
            await ws.send_json(tip)

    try:
        while True:
            msg = await ws.receive()

            if msg["type"] == "websocket.disconnect":
                break

            if msg.get("bytes") is not None:
                chunk = msg["bytes"]

                if not chunk or len(chunk) % 2 != 0:
                    await ws.send_json({
                        "type": "error",
                        "detail": "Invalid PCM16 audio frame"
                    })
                    continue

                res = session.accept(chunk)
                if res is None:
                    continue
                if res["type"] == "partial":
                    await ws.send_json({"type": "partial", "text": res["text"]})
                else:
                    await handle_final(res["utterance"])
            elif msg.get("text") is not None:
                try:
                    data = json.loads(msg["text"])
                except (ValueError, RecursionError):
                    await ws.send_json({
                        "type": "error",
                        "detail": "Invalid JSON message"
                    })
                    continue

                if not isinstance(data, dict):
                    await ws.send_json({
                        "type": "error",
                        "detail": "Expected a JSON object"
                    })
                    continue

                event = data.get("event")

                if event not in ("speaker", "end"):
                    await ws.send_json({
                        "type": "error",
                        "detail": "Unknown event"
                    })
                    continue

                if event == "speaker":
                    role = data.get("role")

                    if role not in ("sales", "client"):
                        await ws.send_json({
                            "type": "error",
                            "detail": "Invalid speaker role"
                        })
                        continue

                    current_role = role

                elif event == "end":
                    for u in session.finish():
                        await handle_final(u)
                    # enrich tones with prosody from the buffered session audio
                    pcm = session.pcm()
                    for u in utterances:
                        tone.analyze_utterance(u, pcm)
                    engagement = tracker.state(
                        utterances[-1]["end"] if utterances else 0)
                    summary = await asyncio.to_thread(
                        post_call_summary, utterances, engagement, "A")
                    await ws.send_json({"type": "summary",
                                        "engagement": engagement,
                                        "summary": summary})

                    await ws.close(code=1000)
                    return
    except WebSocketDisconnect:
        pass
