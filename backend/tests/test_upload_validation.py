"""US5: uploads are checked by content, and a rejected file never reaches the dataset."""

import io

import pytest
from pypdf import PdfWriter


def _pdf(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=72, height=72)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _docx(text: str = "Booth facts") -> bytes:
    from docx import Document

    document = Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _zip_without_document() -> bytes:
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "not a word document")
    return buffer.getvalue()


@pytest.fixture
def ingested(monkeypatch):
    from rag import index

    calls: list[str] = []
    monkeypatch.setattr(index, "index_in_background", lambda path: calls.append(path))
    return calls


def _post(client, auth_headers, path, name, content):
    return client.post(path, files={"file": (name, content)}, headers=auth_headers())


def _dataset_files(dataset):
    return sorted(p.name for p in dataset.iterdir() if not p.name.startswith("."))


# --- /api/upload ---


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        (b"just some text, not a pdf", "not a valid PDF"),
        (_pdf(2)[:200], "not a valid PDF"),  # truncated: magic bytes intact, structure gone
        (_pdf(301), "more than 300 pages"),
    ],
    ids=["text-as-pdf", "truncated", "301-pages"],
)
def test_upload_rejects_bad_pdf(client, auth_headers, ingested, isolated_storage, content, detail):
    response = _post(client, auth_headers, "/api/upload", "Bad.pdf", content)
    assert response.status_code == 400
    assert detail in response.json()["detail"]
    assert ingested == []
    assert _dataset_files(isolated_storage) == []


def test_upload_accepts_300_pages(client, auth_headers, ingested, isolated_storage):
    response = _post(client, auth_headers, "/api/upload", "Big.pdf", _pdf(300))
    assert response.status_code == 200
    assert _dataset_files(isolated_storage) == ["Big.pdf"]
    assert len(ingested) == 1


def test_upload_size_limit_comes_from_settings(
    client, auth_headers, ingested, isolated_storage, monkeypatch
):
    from core.config import get_settings

    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    padded = _pdf(1) + b"\n%" + b"x" * (1024 * 1024)  # valid PDF, just over 1 MB
    response = _post(client, auth_headers, "/api/upload", "Pad.pdf", padded)
    assert response.status_code == 413
    assert ingested == []
    assert _dataset_files(isolated_storage) == []


# --- /api/convert ---


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("Notes.docx", _zip_without_document()),
        ("Notes.docx", b"plain bytes, not a zip"),
        ("Notes.txt", "café".encode("latin-1")),  # not UTF-8
        ("Notes.pdf", b"not a pdf at all"),
    ],
    ids=["docx-no-document-xml", "docx-not-zip", "txt-not-utf8", "pdf-invalid"],
)
def test_convert_rejects_bad_content(
    client, auth_headers, ingested, isolated_storage, name, content
):
    response = _post(client, auth_headers, "/api/convert", name, content)
    assert response.status_code == 400
    assert ingested == []
    assert _dataset_files(isolated_storage) == []


@pytest.mark.parametrize(
    ("name", "content"),
    [("Notes.docx", _docx()), ("Notes.txt", "Booth facts, café".encode())],
    ids=["docx", "txt"],
)
def test_convert_accepts_valid_content(
    client, auth_headers, ingested, isolated_storage, name, content
):
    response = _post(client, auth_headers, "/api/convert", name, content)
    assert response.status_code == 200, response.text
    assert _dataset_files(isolated_storage) == ["Notes_converted.pdf"]
    assert len(ingested) == 1
