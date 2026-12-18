# SalesMind

### Real-time AI Sales Intelligence & Coaching Platform

[![Tests](https://github.com/Pawanneetkaur/Salesmind/actions/workflows/tests.yml/badge.svg)](https://github.com/Pawanneetkaur/Salesmind/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react)
![RAG](https://img.shields.io/badge/AI-RAG-blueviolet)
![WebSocket](https://img.shields.io/badge/Streaming-WebSocket-orange)

> Not every sales conversation should end in a sale.
> Good intelligence knows when to close, nurture, or walk away.

SalesMind transforms sales conversations into actionable intelligence through real-time speech recognition, conversational analytics, engagement scoring, and knowledge-grounded AI coaching.

## ✨ Key Features

| Feature | Capability |
|---|---|
| 🎙️ Live Intelligence | Streaming transcription and actionable coaching |
| 📊 Engagement Analytics | Dynamic client engagement scoring and conversation signals |
| 🧠 Knowledge-Grounded AI | Retrieval-augmented coaching using business-specific documents |
| 🎭 Tone Analysis | Sentiment, pitch, energy and speech-rate analysis |
| 👥 Speaker Separation | Heuristic speaker identification for recorded calls |
| 📋 Post-Call Intelligence | Conversation summaries, improvements and recommended next steps |
| 🔄 Resilient AI | Pluggable LLM providers with deterministic fallback |

## 🧠 Beyond a Conventional AI Wrapper

SalesMind combines deterministic decision-making with generative AI.

### Engagement-Aware Coaching

Client engagement is estimated using buying signals, rejection patterns, question detection, response length and sentiment.

The engagement engine selects one of three coaching modes:

| Mode | Strategy |
|---|---|
| `close` | Guide toward concrete next steps |
| `nurture` | Explore requirements and build value |
| `qualify_or_exit` | Respect disinterest and avoid unnecessary pressure |

Talk ratio is tracked separately to identify conversations dominated by the salesperson.

### Retrieval-Augmented Generation

Business playbooks, product documentation and objection-handling guides can be uploaded in PDF, DOCX, TXT and Markdown formats.

Documents are processed, chunked and indexed using TF-IDF retrieval. Relevant passages provide context to the coaching engine, reducing reliance on unsupported product claims.

### Provider-Agnostic AI

- Groq for cloud-based LLM inference
- Ollama for local LLM inference
- Deterministic rule-based coaching when no LLM is configured or inference fails

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[Live Microphone] -->|WebSocket| C[FastAPI Backend]
    B[Uploaded Recording] -->|REST API| C
    C --> D[Vosk Speech Recognition]
    D --> E[Speaker Attribution]
    E --> F[Tone and Sentiment Analysis]
    F --> G[Engagement Engine]
    G --> H[Coaching Mode Selection]
    I[Business Knowledge Documents] --> J[TF-IDF Retrieval]
    J --> K[Coaching Engine]
    H --> K
    K --> L[Groq / Ollama / Rules]
    L --> M[Live Recommendations]
    L --> N[Post-Call Intelligence]
    M --> O[React Dashboard]
    N --> O
```

## ⚙️ Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite |
| Backend | Python, FastAPI, Uvicorn |
| Real-Time Communication | WebSockets |
| Speech Recognition | Vosk |
| Audio Processing | FFmpeg, NumPy, Digital Signal Processing |
| Sentiment Analysis | VADER |
| Information Retrieval | scikit-learn, TF-IDF |
| Generative AI | Groq, Ollama |
| Testing | Pytest, FastAPI TestClient |
| CI/CD | GitHub Actions |
| Persistence | Local filesystem, JSON |

## 🛡️ Engineering & Reliability

- 63 passing automated backend tests
- Automated CI on pushes and pull requests
- API contract and regression testing
- File validation and upload size limits
- Audio conversion timeout handling
- Temporary audio file cleanup
- Background execution of blocking audio processing
- Graceful handling of malformed stored call records
- Structured HTTP error responses
- Deterministic testing without external AI service dependencies

## 🔌 API Reference

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Service health |
| GET | `/api/knowledge` | List indexed documents |
| POST | `/api/knowledge` | Upload knowledge documents |
| POST | `/api/calls/upload` | Analyze recorded conversations |
| GET | `/api/calls` | Retrieve call history |
| GET | `/api/calls/{call_id}` | Retrieve detailed call analysis |
| WS | `/ws/live` | Live conversation intelligence |

Document uploads are limited to 10 MiB and recording uploads to 50 MiB.

## 🚀 Getting Started

### Backend

Prerequisites: Python, FFmpeg and Node.js.
Python 3.12 is used in CI.

```bash
git clone https://github.com/Pawanneetkaur/Salesmind.git
cd Salesmind/backend

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
python download_model.py

uvicorn app.main:app --port 8000
```

### Frontend

From the repository root, in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open: http://localhost:5173

Interactive API documentation: http://localhost:8000/docs

### Optional LLM Configuration

Configure before starting the backend.

**Groq:**

```bash
export GROQ_API_KEY=your_api_key
```

**Ollama:**

```bash
export SALESMIND_LLM_PROVIDER=ollama
```

Ollama requires a running local server and a downloaded model.

Without configuration, SalesMind uses its built-in rule-based engine.

## 🧪 Running Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

The current API test suite covers all six REST endpoints and the live WebSocket endpoint, including success paths, invalid input, failure handling and resource cleanup.

## 📌 Design Trade-offs

- Lightweight lexical retrieval instead of a dedicated vector database.
- Explainable heuristic engagement scoring instead of a trained prediction model.
- Offline speech recognition rather than mandatory cloud transcription.
- Automatic heuristic speaker separation for recordings and manual speaker selection for live sessions.
- LLM grounding and coaching-mode instructions reduce unsupported recommendations but do not guarantee their elimination.

SalesMind is currently a local-first prototype. Authentication, multi-user isolation and production-scale persistence are not yet implemented. Groq-based coaching sends relevant conversation and knowledge context to an external service.

Vosk installation compatibility may vary across operating systems.

## 🗺️ Roadmap

- WebSocket resource limits and service failure handling
- End-to-end audio pipeline evaluation
- Semantic retrieval and embedding-based search
- Advanced speaker diarization
- LLM response validation
- CRM integration
- Longitudinal salesperson performance analytics
- Multilingual speech recognition

---

Built at the intersection of AI, real-time systems and intelligent decision-making.
