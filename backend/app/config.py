"""Central configuration for SalesMind backend."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
CALLS_DIR = STORAGE_DIR / "calls"
KNOWLEDGE_DIR = STORAGE_DIR / "knowledge"
MODEL_DIR = BASE_DIR / "models" / "vosk-model-small-en-us-0.15"
BUNDLED_KNOWLEDGE = BASE_DIR / "app" / "knowledge"

SAMPLE_RATE = 16000  # Hz, required by the Vosk small model

# LLM provider: "groq" (free API key at console.groq.com), "ollama" (local),
# or "rules" (deterministic fallback, zero setup). Auto-detects if unset.
LLM_PROVIDER = os.getenv("SALESMIND_LLM_PROVIDER", "auto")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

for d in (CALLS_DIR, KNOWLEDGE_DIR):
    d.mkdir(parents=True, exist_ok=True)
