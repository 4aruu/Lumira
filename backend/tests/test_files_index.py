"""US1 (T008): upload, convert and delete drive Lumira's own index; the list shows its state."""

import pytest

from tests.pdf_maker import filler, make_pdf

PAGES = [["GUARD Acoustic Monitor", "1. Introduction", "It listens for gunshots.", *filler("x", 4)]]


@pytest.fixture
def dataset(isolated_storage, migrated_db):
    return isolated_storage


def test_upload_indexes_the_pdf(client, auth_headers, dataset, tmp_path):
    from rag import store

    pdf = make_pdf(tmp_path / "src.pdf", PAGES).read_bytes()
    response = client.post(
        "/api/upload", files={"file": ("Guard.pdf", pdf)}, headers=auth_headers()
    )
    assert response.status_code == 200
    # TestClient runs background tasks before returning.
    assert store.active_document("Guard.pdf") is not None


def test_convert_indexes_the_new_pdf(client, auth_headers, dataset):
    from rag import store

    response = client.post(
        "/api/convert",
        files={"file": ("Notes.txt", "\n".join(filler("booth", 8)).encode())},
        headers=auth_headers(),
    )
    assert response.status_code == 200, response.text
    assert store.active_document("Notes_converted.pdf") is not None


def test_convert_reads_a_pdf_without_langchain(client, auth_headers, dataset, tmp_path):
    pdf = make_pdf(tmp_path / "src.pdf", PAGES).read_bytes()
    response = client.post("/api/convert", files={"file": ("Src.pdf", pdf)}, headers=auth_headers())
    assert response.status_code == 200, response.text
    assert response.json()["characters_extracted"] > 0


def test_delete_removes_the_index(client, auth_headers, dataset):
    from rag import index, store

    index.index_pdf(make_pdf(dataset / "Guard.pdf", PAGES))
    response = client.delete("/api/files/Guard.pdf", headers=auth_headers())
    assert response.status_code == 200
    assert store.active_document("Guard.pdf") is None
    assert index.states() == {}


def test_list_shows_each_pdfs_index_state(client, auth_headers, dataset):
    from rag import index

    index.index_pdf(make_pdf(dataset / "Guard.pdf", PAGES))
    index.index_pdf(make_pdf(dataset / "Blank.pdf", [[]]))
    make_pdf(dataset / "New.pdf", PAGES)  # not indexed yet

    files = {
        item["name"]: item
        for item in client.get("/api/files", headers=auth_headers()).json()["files"]
    }
    assert files["Guard.pdf"]["index"] == "ready"
    assert files["Guard.pdf"]["index_error"] is None
    assert files["Blank.pdf"]["index"] == "failed"
    assert "no readable text" in files["Blank.pdf"]["index_error"]
    assert files["New.pdf"]["index"] == "building"
    assert files["Guard.pdf"]["qr_state"] == "inactive"  # existing fields unchanged


# --- startup and readiness (T016) ---


def test_startup_indexes_the_dataset_and_ready_reports_it(app, monkeypatch, dataset):
    from fastapi.testclient import TestClient

    import main
    from rag import index, store

    make_pdf(dataset / "Guard.pdf", PAGES)
    monkeypatch.setattr(main.speech, "load", lambda path: None)
    monkeypatch.setattr(main.answer_model, "load_answer_model", lambda: None)
    index.synced.clear()
    with TestClient(app) as client:
        assert index.synced.wait(10)
        assert store.active_document("Guard.pdf") is not None
        assert client.get("/api/ready").json()["checks"]["search_index"] == {"ok": True}


def test_startup_survives_an_unmigrated_database(app, monkeypatch, isolated_storage, caplog):
    from fastapi.testclient import TestClient

    import main
    from rag import index

    monkeypatch.setattr(main.speech, "load", lambda path: None)
    monkeypatch.setattr(main.answer_model, "load_answer_model", lambda: None)
    index.synced.clear()
    with TestClient(app) as client:
        assert index.synced.wait(10)
        assert client.get("/api/health").status_code == 200
    assert "startup index sync failed" in caplog.text


def test_search_index_is_not_ready_without_the_embedding_model(dataset, monkeypatch):
    from rag import index, store

    monkeypatch.setattr(store, "_embedder", None)
    with pytest.raises(RuntimeError, match="embedding model"):
        index.check()


def test_search_index_is_not_ready_when_a_build_is_stuck(dataset):
    from sqlalchemy import text

    from rag import index, store

    index.synced.set()
    with store.session() as db:
        db.execute(
            text(
                "INSERT INTO documents (project, sha256, status, title, page_count, char_count, "
                "created_at) VALUES ('Guard.pdf', 'x', 'building', 'x', 0, 0, '2026-01-01')"
            )
        )
        db.commit()
    with pytest.raises(RuntimeError, match="Guard.pdf"):
        index.check()
