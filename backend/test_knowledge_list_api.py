import pytest
from fastapi.testclient import TestClient
from app import main, rag


@pytest.fixture
def isolated_kb(tmp_path, monkeypatch):
    bundled = tmp_path / "bundled"
    uploads = tmp_path / "uploads"
    bundled.mkdir()
    uploads.mkdir()

    monkeypatch.setattr(rag, "BUNDLED_KNOWLEDGE", bundled)
    monkeypatch.setattr(rag, "KNOWLEDGE_DIR", uploads)

    kb = rag.KnowledgeBase()
    monkeypatch.setattr(main, "kb", kb)
    return kb, bundled


def test_empty_knowledge_base(isolated_kb):
    response = TestClient(main.app).get("/api/knowledge")
    assert response.status_code == 200
    assert response.json() == {"documents": [], "chunks": 0}


def test_populated_knowledge_base(isolated_kb):
    kb, bundled = isolated_kb
    (bundled / "playbook.md").write_text(
        "Discovery questions help identify customer needs and objections."
    )
    kb.add_document(
        "pricing.txt",
        b"Pricing should be discussed after understanding customer requirements."
    )

    response = TestClient(main.app).get("/api/knowledge")

    assert response.status_code == 200
    assert response.json() == {
        "documents": ["[bundled] playbook.md", "pricing.txt"],
        "chunks": 2,
    }


def test_unsupported_method(isolated_kb):
    response = TestClient(main.app).delete("/api/knowledge")
    assert response.status_code == 405
