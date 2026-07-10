"""Smoke tests for the SalesMind analysis core (no Vosk model required)."""
import numpy as np

from app import stt, tone
from app.engagement import EngagementTracker
from app.rag import kb
from app.coach import _rule_tip, _rule_summary
from app.main import identify_salesperson

SR = 16000


def synth_voice(f0: float, seconds: float) -> np.ndarray:
    """A crude vowel-like tone at fundamental f0 with harmonics."""
    t = np.linspace(0, seconds, int(SR * seconds), endpoint=False)
    sig = sum((0.6 / h) * np.sin(2 * np.pi * f0 * h * t) for h in (1, 2, 3))
    return (0.2 * sig).astype(np.float32)


def test_pitch_and_diarization():
    low = synth_voice(110, 2.0)   # speaker A: low voice
    high = synth_voice(220, 2.0)  # speaker B: high voice
    p_low, p_high = stt.median_pitch(low), stt.median_pitch(high)
    assert 90 < p_low < 130, p_low
    assert 190 < p_high < 250, p_high

    pcm = np.concatenate([low, high, low, high])
    utts = [
        {"text": "hi there", "start": 0.0, "end": 2.0, "words": []},
        {"text": "hello", "start": 2.0, "end": 4.0, "words": []},
        {"text": "how are you", "start": 4.0, "end": 6.0, "words": []},
        {"text": "good thanks", "start": 6.0, "end": 8.0, "words": []},
    ]
    stt.assign_speakers(utts, pcm)
    assert utts[0]["speaker"] == utts[2]["speaker"]
    assert utts[1]["speaker"] == utts[3]["speaker"]
    assert utts[0]["speaker"] != utts[1]["speaker"]
    print("PASS diarization: pitch clustering separates the two voices")


def make_utt(text, start, end, nwords=None):
    words = [{"word": w, "start": start, "end": end, "conf": 1.0}
             for w in text.split()]
    return {"text": text, "start": start, "end": end, "words": words}


def test_engagement_cold_lead_gate():
    """A client who was never interested must land in qualify_or_exit,
    and the debrief must not contain closing tactics."""
    tracker = EngagementTracker()
    convo = [
        ("sales", "hi this is alex from acme calling about our analytics platform"),
        ("client", "not interested thanks"),
        ("sales", "totally understand may i ask if reporting is a pain point at all"),
        ("client", "no we're all set please remove me from your list"),
        ("sales", "of course i will thanks for your time"),
        ("client", "bye"),
    ]
    utts = []
    for i, (role, text) in enumerate(convo):
        u = make_utt(text, i * 3.0, i * 3.0 + 2.5)
        u["speaker"] = "A" if role == "sales" else "B"
        tone.analyze_utterance(u, None)
        tracker.update(u, is_client=(role == "client"))
        utts.append(u)
    state = tracker.state()
    assert state["mode"] == "qualify_or_exit", state
    assert state["level"] in ("cold", "cool"), state
    summary = _rule_summary(utts, state, "A")
    joined = " ".join(summary["next_steps"]).lower()
    assert "close" not in joined or "not push a close" in joined
    assert "not interested" in summary["outcome"].lower() or "disqualified" in summary["outcome"].lower()
    print(f"PASS engagement gate: cold lead -> mode={state['mode']}, "
          f"score={state['score']}, outcome honest")


def test_engagement_hot_lead():
    tracker = EngagementTracker()
    convo = [
        ("sales", "thanks for taking the call today"),
        ("client", "sure i've heard about your product and i'm interested how does the integration work"),
        ("sales", "it plugs into your existing crm in about a day"),
        ("client", "that sounds great what is the pricing and can we get a demo next week"),
        ("client", "also what would the timeline look like for onboarding the whole team"),
    ]
    for i, (role, text) in enumerate(convo):
        u = make_utt(text, i * 3.0, i * 3.0 + 2.5)
        tone.analyze_utterance(u, None)
        tracker.update(u, is_client=(role == "client"))
    state = tracker.state()
    assert state["mode"] == "close", state
    tip = _rule_tip("close", state, None)
    assert "next step" in tip.lower()
    print(f"PASS engagement gate: hot lead -> mode={state['mode']}, score={state['score']}")


def test_tone_labels():
    u = make_utt("this is absolutely fantastic i love it great work", 0, 2.0)
    t = tone.analyze_utterance(u, None)
    assert t["sentiment"] > 0.4, t
    u2 = make_utt("this is terrible and frustrating a complete waste", 0, 2.0)
    t2 = tone.analyze_utterance(u2, None)
    assert t2["sentiment"] < -0.4, t2
    print(f"PASS tone: positive={t['label']}, negative={t2['label']}")


def test_rag_retrieval():
    hits = kb.retrieve("client asked about pricing and discounts")
    assert hits and "pricing" in hits[0]["text"].lower()
    print(f"PASS rag: {len(kb.chunks)} chunks indexed, "
          f"top hit from {hits[0]['source']} (score {hits[0]['score']})")


def test_salesperson_identification():
    utts = [
        {"speaker": "A", "text": "hi this is a long opening pitch from the seller with many words here"},
        {"speaker": "B", "text": "ok"},
        {"speaker": "A", "text": "let me tell you about our features and value proposition today"},
        {"speaker": "B", "text": "sure"},
    ]
    assert identify_salesperson(utts) == "A"
    print("PASS salesperson identification: opener + dominant speaker")


if __name__ == "__main__":
    test_pitch_and_diarization()
    test_tone_labels()
    test_engagement_cold_lead_gate()
    test_engagement_hot_lead()
    test_rag_retrieval()
    test_salesperson_identification()
    print("\nAll core pipeline tests passed.")
