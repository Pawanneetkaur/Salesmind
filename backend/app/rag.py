"""Knowledge-transfer (KT) document store with TF-IDF retrieval.

Users upload their industry playbooks (.md, .txt, .pdf, .docx). Coaching
suggestions are grounded in retrieved chunks so the LLM can only recommend
what the company's own material supports — the second anti-hallucination layer.
Zero model downloads: pure scikit-learn TF-IDF.
"""
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .config import BUNDLED_KNOWLEDGE, KNOWLEDGE_DIR

CHUNK_WORDS = 180
CHUNK_OVERLAP = 40


def _read_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".md", ".txt"):
        return path.read_text(errors="ignore")
    if suffix == ".pdf":
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
    if suffix == ".docx":
        import docx
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    raise ValueError(f"Unsupported file type: {suffix}")


def _chunk(text: str, source: str) -> list[dict]:
    words = re.sub(r"\s+", " ", text).split(" ")
    chunks = []
    step = CHUNK_WORDS - CHUNK_OVERLAP
    for i in range(0, max(len(words), 1), step):
        piece = " ".join(words[i:i + CHUNK_WORDS]).strip()
        if len(piece) > 40:
            chunks.append({"source": source, "text": piece})
    return chunks


class KnowledgeBase:
    def __init__(self):
        self.chunks: list[dict] = []
        self.vectorizer = None
        self.matrix = None
        self.reload()

    def documents(self) -> list[str]:
        docs = [p.name for p in KNOWLEDGE_DIR.iterdir() if p.is_file()]
        bundled = [f"[bundled] {p.name}" for p in BUNDLED_KNOWLEDGE.iterdir() if p.is_file()]
        return bundled + sorted(docs)

    def add_document(self, filename: str, data: bytes) -> int:
        dest = KNOWLEDGE_DIR / Path(filename).name
        with TemporaryDirectory() as directory:
            staged = Path(directory) / dest.name
            staged.write_bytes(data)

            try:
                chunks = _chunk(_read_file(staged), dest.name)
            except Exception as exc:
                raise ValueError("Document could not be read") from exc

            analyzer = TfidfVectorizer(stop_words="english").build_analyzer()
            if not any(analyzer(c["text"]) for c in chunks):
                raise ValueError("Document contains no searchable text")

        dest.write_bytes(data)
        self.reload()
        return len(chunks)

    def reload(self):
        self.chunks = []
        for folder in (BUNDLED_KNOWLEDGE, KNOWLEDGE_DIR):
            for p in sorted(folder.iterdir()):
                if not p.is_file():
                    continue
                try:
                    self.chunks.extend(_chunk(_read_file(p), p.name))
                except Exception:
                    continue
        if self.chunks:
            self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
            self.matrix = self.vectorizer.fit_transform(c["text"] for c in self.chunks)
        else:
            self.vectorizer = self.matrix = None

    def retrieve(self, query: str, k: int = 3) -> list[dict]:
        if self.matrix is None or not query.strip():
            return []
        qv = self.vectorizer.transform([query])
        sims = cosine_similarity(qv, self.matrix).flatten()
        order = sims.argsort()[::-1][:k]
        return [
            {**self.chunks[i], "score": round(float(sims[i]), 3)}
            for i in order if sims[i] > 0.05
        ]


kb = KnowledgeBase()
