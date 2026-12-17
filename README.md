# SalesMind
[![Tests](https://github.com/Pawanneetkaur/Salesmind/actions/workflows/tests.yml/badge.svg)](https://github.com/Pawanneetkaur/Salesmind/actions/workflows/tests.yml)

**AI coaching for salespeople — live, honest, and grounded in your own playbooks.**

SalesMind listens to sales conversations (live from the microphone, or from
uploaded recordings), transcribes them with speaker separation, reads the tone
of both the salesperson and the client, and coaches the salesperson in two
ways:

1. **In the moment** — short, actionable nudges while the call is happening
   ("client just asked about pricing — anchor it against the cost of the
   problem").
2. **After the call** — a debrief: what happened, what went well, what to
   improve, and realistic next steps.

### The honesty guarantee (anti-hallucination design)

Sales AI tools love to invent winning strategies for clients who were never
interested. SalesMind refuses to, by design, with two independent layers:

- **Engagement gate.** A deterministic engagement score (0–100) is computed
  from observable signals only: buying-signal phrases, rejection phrases,
  question-asking, answer length, sentiment, and talk ratio. If the client
  rejected the pitch early or shows sustained disinterest, the coaching engine
  is *locked* into `qualify_or_exit` mode — it is structurally unable to
  suggest closing tactics for a dead lead, and the debrief says plainly that
  the client wasn't interested.
- **Knowledge grounding (RAG).** Upload your industry's knowledge-transfer
  documents (playbooks, product sheets, objection guides). Coaching is
  grounded in retrieved passages from *your* material, so the model can't
  invent product facts or prices. A SaaS sales playbook is bundled as a demo;
  replace it with any industry's documents — the engine is industry-agnostic.

### Zero-cost stack

| Concern | Choice | Cost | Disk |
|---|---|---|---|
| Speech-to-text | [Vosk](https://alphacephei.com/vosk/) small English model | free, offline | ~40 MB |
| Tone / prosody | custom DSP (pitch via autocorrelation, RMS energy, speech rate) + VADER sentiment | free, offline | ~0 |
| Speaker separation | per-utterance pitch clustering (k-means) with turn-taking fallback | free, offline | ~0 |
| Retrieval (RAG) | scikit-learn TF-IDF | free, offline | ~0 |
| LLM coaching | pluggable: **Groq free tier** (default) / Ollama (local) / built-in rule engine | free | ~0 |

If no LLM is configured, the deterministic rule-based coach takes over —
the app never breaks and never requires a credit card.

## Architecture

```
                       ┌──────────────────────────────────────────────┐
  live mic ──WebSocket──►                                             │
                       │   shared analysis core                       │
  recording ──REST─────►   STT (Vosk) → diarization → tone →          │
                       │   engagement tracker ──► coaching mode gate  │
  KT docs ──REST──────►│   TF-IDF retrieval ─────► LLM / rule coach   │
                       │                                              │
                       └───► live tips (WS) · debrief JSON (WS/REST)──┘
```

- `backend/` — Python / FastAPI
  - `app/stt.py` — Vosk transcription (batch + streaming), pitch-based
    two-speaker clustering
  - `app/tone.py` — prosody + sentiment fusion into tone labels
  - `app/engagement.py` — the engagement score and coaching-mode gate
  - `app/rag.py` — KT document chunking + TF-IDF retrieval
  - `app/coach.py` — provider-agnostic LLM layer with rule-based fallback
  - `app/main.py` — REST + WebSocket API
- `frontend/` — React (Vite): live session console, recording analyzer,
  knowledge base manager

## Setup

Prereqs: Python 3.10+, Node 18+, and [ffmpeg](https://ffmpeg.org/download.html)
on your PATH (used to convert uploaded audio).

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python download_model.py          # one-time 40 MB Vosk model download
uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

### Optional: enable LLM coaching (still free)

Get a free API key at [console.groq.com](https://console.groq.com) (no card
required), then:

```bash
export GROQ_API_KEY=gsk_...        # Windows: set GROQ_API_KEY=gsk_...
```

Or run fully local with [Ollama](https://ollama.com):

```bash
export SALESMIND_LLM_PROVIDER=ollama
```

Without either, the built-in rule-based coach is used automatically.

## Using it

- **Live session** — start a session, put the call on speakerphone, and toggle
  the "who's speaking" switch as turns change. Tips and the engagement dial
  update in real time; ending the session produces the debrief.
- **Analyze a recording** — upload an MP3/WAV/M4A. Speakers are separated
  automatically by voice pitch; the salesperson is identified as the speaker
  who opens and dominates the call.
- **Knowledge base** — upload playbooks for *your* industry to ground the
  coaching. This is what makes SalesMind industry-agnostic.

## Publish to GitHub

```bash
cd salesmind
git init
git add .
git commit -m "SalesMind: real-time AI sales coaching platform"
# create a new empty repo named salesmind on github.com, then:
git remote add origin https://github.com/<your-username>/salesmind.git
git branch -M main
git push -u origin main
```

## Roadmap (derived from the original problem statement)

- Per-salesperson longitudinal coaching: trends across calls
- CRM export of debriefs and disqualification reasons
- Multilingual STT models (Vosk ships 20+ languages)
- Better diarization (ECAPA speaker embeddings) as an optional heavier mode
