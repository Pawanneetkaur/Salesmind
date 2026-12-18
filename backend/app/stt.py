"""Speech-to-text via Vosk (free, offline, ~40 MB model).

Produces word-timed utterances, then assigns each utterance to one of two
speakers using lightweight pitch clustering (no cloud diarization needed).
"""
import json
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from .config import MODEL_DIR, SAMPLE_RATE

_model = None


def get_model():
    global _model
    if _model is None:
        from vosk import Model  # imported lazily: heavy init
        if not MODEL_DIR.exists():
            raise RuntimeError(
                "Vosk model not found. Run: python download_model.py"
            )
        _model = Model(str(MODEL_DIR))
    return _model


class AudioDecodeError(RuntimeError):
    pass


def convert_to_wav16k(input_path: str) -> str:
    """Convert any audio file (mp3/m4a/wav/webm...) to 16 kHz mono WAV via ffmpeg."""
    out = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-ar", str(SAMPLE_RATE), "-ac", "1", "-f", "wav", out,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0:
            raise AudioDecodeError("Audio could not be decoded")
        return out
    except Exception as exc:
        Path(out).unlink(missing_ok=True)
        if isinstance(exc, (OSError, subprocess.TimeoutExpired)):
            raise RuntimeError("Audio conversion unavailable or timed out") from exc
        raise


def transcribe_file(wav_path: str) -> list[dict]:
    """Full-file transcription. Returns a list of utterances:
    {text, start, end, words:[{word,start,end,conf}]}
    """
    from vosk import KaldiRecognizer
    rec = KaldiRecognizer(get_model(), SAMPLE_RATE)
    rec.SetWords(True)
    utterances = []
    with wave.open(wav_path, "rb") as wf:
        while True:
            data = wf.readframes(4000)
            if len(data) == 0:
                break
            if rec.AcceptWaveform(data):
                utterances.extend(_parse_result(rec.Result()))
    utterances.extend(_parse_result(rec.FinalResult()))
    return utterances


def _parse_result(result_json: str) -> list[dict]:
    res = json.loads(result_json)
    words = res.get("result", [])
    text = res.get("text", "").strip()
    if not text or not words:
        return []
    return [{
        "text": text,
        "start": words[0]["start"],
        "end": words[-1]["end"],
        "words": words,
    }]


# ---------------------------------------------------------------- diarization

def load_pcm(wav_path: str) -> np.ndarray:
    with wave.open(wav_path, "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def median_pitch(samples: np.ndarray, sr: int = SAMPLE_RATE) -> float:
    """Median fundamental frequency of a segment via autocorrelation.
    Cheap, dependency-free pitch tracking good enough to separate two voices."""
    frame, hop = 1024, 512
    pitches = []
    for i in range(0, len(samples) - frame, hop):
        f = samples[i:i + frame]
        if np.sqrt(np.mean(f ** 2)) < 0.01:  # skip silence
            continue
        f = f - f.mean()
        corr = np.correlate(f, f, mode="full")[frame - 1:]
        # search plausible human F0 range: 60–400 Hz
        lo, hi = sr // 400, sr // 60
        if hi >= len(corr):
            continue
        peak = lo + int(np.argmax(corr[lo:hi]))
        if corr[peak] > 0.3 * corr[0]:
            pitches.append(sr / peak)
    return float(np.median(pitches)) if pitches else 0.0


def assign_speakers(utterances: list[dict], pcm: np.ndarray) -> None:
    """Two-speaker clustering on per-utterance median pitch (k-means, k=2).
    Adds 'speaker' ('A' or 'B') and 'pitch' to each utterance in place.
    Falls back to alternating turns if pitch separation is unreliable.
    """
    feats = []
    for u in utterances:
        seg = pcm[int(u["start"] * SAMPLE_RATE):int(u["end"] * SAMPLE_RATE)]
        u["pitch"] = median_pitch(seg)
        feats.append(u["pitch"])
    voiced = [p for p in feats if p > 0]
    if len(utterances) < 2 or len(voiced) < 2:
        for u in utterances:
            u["speaker"] = "A"
        return
    arr = np.array([[p if p > 0 else float(np.mean(voiced))] for p in feats])
    from sklearn.cluster import KMeans
    km = KMeans(n_clusters=2, n_init=10, random_state=0).fit(arr)
    c0, c1 = km.cluster_centers_.flatten()
    # If the two voices are nearly identical in pitch, clustering is noise:
    # fall back to a turn-taking heuristic (gap > 0.6 s => speaker change).
    if abs(c0 - c1) < 15:
        cur = "A"
        prev_end = None
        for u in utterances:
            if prev_end is not None and u["start"] - prev_end > 0.6:
                cur = "B" if cur == "A" else "A"
            u["speaker"] = cur
            prev_end = u["end"]
        return
    for u, label in zip(utterances, km.labels_):
        u["speaker"] = "A" if label == 0 else "B"


class StreamingSession:
    """Incremental recognizer for live microphone audio over WebSocket."""

    def __init__(self):
        from vosk import KaldiRecognizer
        self.rec = KaldiRecognizer(get_model(), SAMPLE_RATE)
        self.rec.SetWords(True)
        self.buffer = bytearray()   # full session audio for post-call analysis

    def accept(self, chunk: bytes) -> dict | None:
        """Feed PCM16 bytes. Returns a final utterance dict, a partial dict,
        or None."""
        self.buffer.extend(chunk)
        if self.rec.AcceptWaveform(chunk):
            parsed = _parse_result(self.rec.Result())
            if parsed:
                return {"type": "final", "utterance": parsed[0]}
            return None
        partial = json.loads(self.rec.PartialResult()).get("partial", "")
        return {"type": "partial", "text": partial} if partial else None

    def finish(self) -> list[dict]:
        return _parse_result(self.rec.FinalResult())

    def pcm(self) -> np.ndarray:
        return np.frombuffer(bytes(self.buffer), dtype=np.int16).astype(np.float32) / 32768.0
