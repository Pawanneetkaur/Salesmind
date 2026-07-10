"""Tone analysis: acoustic prosody (energy, pitch, speech rate) fused with
text sentiment (VADER). All local, all free."""
import numpy as np
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from .config import SAMPLE_RATE

_vader = SentimentIntensityAnalyzer()


def analyze_utterance(utt: dict, pcm: np.ndarray | None) -> dict:
    """Attach tone features to an utterance. Returns the tone dict."""
    text = utt["text"]
    sentiment = _vader.polarity_scores(text)["compound"]  # -1..1

    duration = max(utt["end"] - utt["start"], 0.3)
    rate = len(utt.get("words", [])) / duration  # words per second

    energy = 0.0
    if pcm is not None and len(pcm):
        seg = pcm[int(utt["start"] * SAMPLE_RATE):int(utt["end"] * SAMPLE_RATE)]
        if len(seg):
            energy = float(np.sqrt(np.mean(seg ** 2)))

    label = classify(sentiment, rate, energy)
    tone = {
        "sentiment": round(sentiment, 3),
        "speech_rate": round(rate, 2),
        "energy": round(energy, 4),
        "label": label,
    }
    utt["tone"] = tone
    return tone


def classify(sentiment: float, rate: float, energy: float) -> str:
    """Map raw features to a human-readable tone label."""
    if sentiment >= 0.4:
        return "enthusiastic" if rate > 2.8 or energy > 0.06 else "positive"
    if sentiment <= -0.4:
        return "frustrated" if rate > 3.2 or energy > 0.07 else "negative"
    if rate > 3.6:
        return "rushed"
    if energy < 0.015 and rate < 2.0:
        return "flat"
    return "neutral"


TONE_ADVICE = {
    "rushed": "You're speaking fast — slow down and let the client absorb key points.",
    "flat": "Your energy is low — vary your pace and emphasize benefits vocally.",
    "frustrated": "Tension detected — acknowledge the concern before responding.",
    "negative": "Negative tone creeping in — reframe around what IS possible.",
}
