import pytest
from fastapi.testclient import TestClient
from app import main, rag


@pytest.fixture
def client(tmp_path, monkeypatch):
    bundled = tmp_path / "bundled"
    uploads = tmp_path / "uploads"
    bundled.mkdir()
    uploads.mkdir()

    monkeypatch.setattr(rag, "BUNDLED_KNOWLEDGE", bundled)
    monkeypatch.setattr(rag, "KNOWLEDGE_DIR", uploads)
    monkeypatch.setattr(main, "kb", rag.KnowledgeBase())

    return TestClient(main.app)


@pytest.mark.parametrize("extension", ["txt", "md"])
def test_valid_document(client, extension):
    filename = f"pricing.{extension}"
    response = client.post(
        "/api/knowledge",
        files={"file": (
            filename,
            b"Discuss pricing after understanding customer requirements.",
            "text/plain"
        )}
    )

    assert response.status_code == 200
    assert response.json()["chunks_indexed"] == 1
    assert filename in client.get("/api/knowledge").json()["documents"]


def test_unsupported_format(client):
    response = client.post(
        "/api/knowledge",
        files={"file": ("sample.exe", b"invalid")}
    )
    assert response.status_code == 400


def test_missing_file(client):
    assert client.post("/api/knowledge").status_code == 422


@pytest.mark.parametrize("filename,content", [
    ("empty.txt", b""),
    ("corrupted.pdf", b"Not a valid PDF"),
])
def test_invalid_document(client, filename, content):
    response = client.post(
        "/api/knowledge",
        files={"file": (filename, content)}
    )

    assert response.status_code == 422
    assert filename not in client.get("/api/knowledge").json()["documents"]
def test_valid_pdf(client):
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import (
        DictionaryObject, NameObject, DecodedStreamObject
    )

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)

    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })

    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): font
        })
    })

    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 12 Tf 50 700 Td "
        b"(Understand customer requirements before discussing pricing.) Tj ET"
    )
    page[NameObject("/Contents")] = writer._add_object(stream)

    buffer = BytesIO()
    writer.write(buffer)

    response = client.post(
        "/api/knowledge",
        files={"file": ("playbook.pdf", buffer.getvalue())}
    )

    assert response.status_code == 200
    assert response.json()["chunks_indexed"] == 1
    assert "playbook.pdf" in client.get("/api/knowledge").json()["documents"]


def test_valid_docx(client):
    from io import BytesIO
    from docx import Document

    document = Document()
    document.add_paragraph(
        "Understand customer requirements before discussing pricing."
    )

    buffer = BytesIO()
    document.save(buffer)

    response = client.post(
        "/api/knowledge",
        files={"file": ("playbook.docx", buffer.getvalue())}
    )

    assert response.status_code == 200
    assert response.json()["chunks_indexed"] == 1
    assert "playbook.docx" in client.get("/api/knowledge").json()["documents"]
@pytest.mark.parametrize("exceeds_limit, expected", [
    (False, 200),
    (True, 413),
])
def test_upload_size_limit(client, monkeypatch, exceeds_limit, expected):
    from app import main

    content = b"Understand customer requirements before discussing pricing."
    limit = len(content) - int(exceeds_limit)

    monkeypatch.setattr(main, "MAX_KNOWLEDGE_UPLOAD_BYTES", limit)

    response = client.post(
        "/api/knowledge",
        files={"file": ("document.txt", content)}
    )

    assert response.status_code == expected
    documents = client.get("/api/knowledge").json()["documents"]
    assert ("document.txt" in documents) == (expected == 200)


def test_invalid_replacement_preserves_document(client):
    from app import rag

    original = b"Understand customer requirements before discussing pricing."

    response = client.post(
        "/api/knowledge",
        files={"file": ("existing.txt", original)}
    )
    assert response.status_code == 200

    response = client.post(
        "/api/knowledge",
        files={"file": ("existing.txt", b"")}
    )
    assert response.status_code == 422

    assert (rag.KNOWLEDGE_DIR / "existing.txt").read_bytes() == original
