"""Coaching engine.

Provider-agnostic LLM layer:
  - Groq  (free API key, no card: https://console.groq.com)  <- default
  - Ollama (fully local, optional)
  - Rules  (deterministic fallback: works with zero setup, never breaks)

Every prompt is constrained by (a) the engagement tracker's coaching MODE and
(b) retrieved KT snippets — the model is told explicitly what it may and may
not suggest, so a cold lead never gets hallucinated closing tactics.
"""
import json

import requests

from . import config
from .rag import kb
from .tone import TONE_ADVICE

SYSTEM = (
    "You are SalesMind, a real-time sales coach. You coach the SALESPERSON. "
    "Ground every suggestion in the provided knowledge snippets when relevant. "
    "Never invent product facts, prices, or claims not present in the snippets. "
    "Obey the coaching mode strictly:\n"
    "- close: client is interested; guide toward concrete next steps.\n"
    "- nurture: build value, ask discovery questions, address concerns.\n"
    "- qualify_or_exit: the client has signaled disinterest. Do NOT suggest "
    "closing tactics. Coach the salesperson to respect the no, ask one honest "
    "qualifying question, and exit gracefully leaving the door open.\n"
    "Be concise and concrete."
)


def _llm(prompt: str, max_tokens: int = 400) -> str | None:
    provider = config.LLM_PROVIDER
    if provider == "auto":
        provider = "groq" if config.GROQ_API_KEY else "rules"
    try:
        if provider == "groq":
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
                json={
                    "model": config.GROQ_MODEL,
                    "max_tokens": max_tokens,
                    "messages": [
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=20,
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
        if provider == "ollama":
            r = requests.post(
                f"{config.OLLAMA_URL}/api/generate",
                json={"model": config.OLLAMA_MODEL,
                      "prompt": f"{SYSTEM}\n\n{prompt}", "stream": False},
                timeout=60,
            )
            r.raise_for_status()
            return r.json()["response"].strip()
    except Exception:
        return None  # fall through to rules
    return None


# ------------------------------------------------------------- live coaching

def live_tip(recent_transcript: str, engagement: dict, last_tone: dict | None) -> dict:
    """One short in-the-moment nudge for the salesperson."""
    mode = engagement["mode"]
    snippets = kb.retrieve(recent_transcript, k=2)
    context = "\n".join(f"- ({s['source']}) {s['text'][:300]}" for s in snippets)

    prompt = (
        f"Coaching mode: {mode}\n"
        f"Client engagement: {engagement['score']}/100 ({engagement['level']})\n"
        f"Signals: {'; '.join(engagement['reasons'])}\n"
        f"Salesperson talk ratio: {engagement['talk_ratio']}\n"
        f"Knowledge snippets:\n{context or '(none)'}\n\n"
        f"Recent conversation:\n{recent_transcript[-1200:]}\n\n"
        "Give ONE short, immediately actionable tip (max 2 sentences) for the "
        "salesperson to use right now."
    )
    text = _llm(prompt, max_tokens=120) or _rule_tip(mode, engagement, last_tone)
    return {"type": "tip", "mode": mode, "text": text,
            "grounded_in": [s["source"] for s in snippets]}


def _rule_tip(mode: str, eng: dict, tone: dict | None) -> str:
    if tone and tone.get("label") in TONE_ADVICE:
        return TONE_ADVICE[tone["label"]]
    if mode == "qualify_or_exit":
        return ("The client isn't showing interest. Don't push — ask one honest "
                "qualifying question (e.g. 'Is this a problem you deal with at all?') "
                "and if not, thank them and leave the door open.")
    if mode == "close":
        return ("Interest is high — propose a concrete next step now: a demo slot, "
                "a trial start date, or a follow-up with the decision maker.")
    if eng["talk_ratio"] > 0.7:
        return ("You're doing most of the talking. Pause and ask an open discovery "
                "question, then listen.")
    return ("Build value: tie one specific benefit to something the client said, "
            "then ask how that would fit their workflow.")


# --------------------------------------------------------- post-call summary

def post_call_summary(utterances: list[dict], engagement: dict,
                      salesperson: str) -> dict:
    transcript = "\n".join(
        f"[{'SALES' if u['speaker'] == salesperson else 'CLIENT'}] "
        f"({u.get('tone', {}).get('label', 'neutral')}) {u['text']}"
        for u in utterances
    )
    snippets = kb.retrieve(transcript[-2000:], k=3)
    context = "\n".join(f"- ({s['source']}) {s['text'][:300]}" for s in snippets)
    mode = engagement["mode"]

    prompt = (
        f"Final coaching mode: {mode}\n"
        f"Final client engagement: {engagement['score']}/100 ({engagement['level']})\n"
        f"Signals: {'; '.join(engagement['reasons'])}\n"
        f"Knowledge snippets:\n{context or '(none)'}\n\n"
        f"Full call transcript with tones:\n{transcript[:6000]}\n\n"
        "Return STRICT JSON only, no markdown fences, with keys:\n"
        '{"summary": "3-4 sentence factual summary",\n'
        ' "outcome": "one line: realistic assessment of where this lead stands",\n'
        ' "what_went_well": ["..."],\n'
        ' "improvements": ["..."],\n'
        ' "next_steps": ["..."]}\n'
        "If the mode is qualify_or_exit, next_steps must NOT contain closing "
        "tactics — the client was not interested; say so plainly."
    )
    raw = _llm(prompt, max_tokens=600)
    if raw:
        try:
            clean = raw.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean)
            data["engine"] = "llm"
            return data
        except Exception:
            pass
    return _rule_summary(utterances, engagement, salesperson)


def _rule_summary(utterances, engagement, salesperson) -> dict:
    mode = engagement["mode"]
    client_lines = [u for u in utterances if u["speaker"] != salesperson]
    tones = [u.get("tone", {}).get("label", "neutral")
             for u in utterances if u["speaker"] == salesperson]
    went_well, improve = [], []
    if engagement["buying_signals"]:
        went_well.append(f"Surfaced {engagement['buying_signals']} buying signal(s) from the client.")
    if engagement["talk_ratio"] <= 0.6:
        went_well.append("Healthy talk ratio — the client had room to speak.")
    else:
        improve.append(f"Talk ratio was {int(engagement['talk_ratio']*100)}% — ask more, pitch less.")
    for t in ("rushed", "flat", "frustrated"):
        if tones.count(t) >= 2:
            improve.append(TONE_ADVICE[t])
    if not went_well:
        went_well.append("Completed the call and gathered signal on lead quality.")
    if not improve:
        improve.append("Keep tightening discovery questions early in the call.")

    if mode == "qualify_or_exit":
        outcome = "Client showed little to no interest — treat this as a disqualified or long-nurture lead."
        next_steps = [
            "Do not push a close; the client's disinterest was clear.",
            "Log the objection reasons in CRM and set a distant, low-touch follow-up if appropriate.",
            "Review whether this lead matched the ideal customer profile before the call.",
        ]
    elif mode == "close":
        outcome = "Client engaged strongly — this lead is live."
        next_steps = ["Send recap with agreed next step within 24h.",
                      "Confirm the decision maker and timeline.",
                      "Prepare the demo/trial referenced on the call."]
    else:
        outcome = "Lukewarm interest — needs value-building before any close attempt."
        next_steps = ["Send one tailored value asset referencing the client's stated pain point.",
                      "Book a short follow-up focused on discovery, not pitching."]
    return {
        "summary": (f"Call with {len(utterances)} exchanges; client spoke "
                    f"{len(client_lines)} time(s). Final engagement "
                    f"{engagement['score']}/100 ({engagement['level']}). "
                    f"Key signals: {'; '.join(engagement['reasons'])}."),
        "outcome": outcome,
        "what_went_well": went_well,
        "improvements": improve,
        "next_steps": next_steps,
        "engine": "rules",
    }
