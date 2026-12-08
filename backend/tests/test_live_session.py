"""US6: the visitor heartbeat reports the project's QR state, so open pages can end."""

import json

import pytest

PROJECT = "Live.pdf"


@pytest.fixture
def heartbeat(client, monkeypatch, isolated_storage):
    import analytics
    from routes import files

    monkeypatch.setattr(analytics, "heartbeat_session", lambda *a, **k: None)

    class _NoVectors:  # delete_file's vector cleanup must not touch the real chroma_db
        def __init__(self, *a, **k):
            pass

        def delete(self, *a, **k):
            pass

    monkeypatch.setattr(files, "Chroma", _NoVectors)
    monkeypatch.setattr(files, "FastEmbedEmbeddings", lambda *a, **k: None)

    def _beat(project=PROJECT):
        return client.post(
            "/api/analytics/session/heartbeat",
            json={"session_id": "s_1_abcdef", "project": project},
        )

    return _beat


def _write_state(dataset, state):
    (dataset / PROJECT).write_bytes(b"%PDF-1.4 test")
    (dataset / ".qr_status.json").write_text(json.dumps({PROJECT: state}), "utf-8")


@pytest.mark.parametrize("state", ["active", "inactive", "destroyed"])
def test_heartbeat_reports_qr_state(heartbeat, isolated_storage, state):
    _write_state(isolated_storage, state)
    response = heartbeat()
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "qr_state": state}


def test_heartbeat_reports_missing_project(heartbeat):
    assert heartbeat("Nope.pdf").json() == {"status": "ok", "qr_state": "missing"}


def test_heartbeat_requires_project(client):
    response = client.post("/api/analytics/session/heartbeat", json={"session_id": "s_1_abcdef"})
    assert response.status_code == 422


def test_state_follows_exhibitor_actions(heartbeat, client, isolated_storage, auth_headers):
    _write_state(isolated_storage, "active")
    assert heartbeat().json()["qr_state"] == "active"

    toggle = client.post(f"/api/files/{PROJECT}/toggle-qr", headers=auth_headers())
    assert toggle.status_code == 200
    assert heartbeat().json()["qr_state"] == "inactive"

    client.post(f"/api/files/{PROJECT}/toggle-qr", headers=auth_headers())
    assert heartbeat().json()["qr_state"] == "active"

    assert (
        client.post(f"/api/files/{PROJECT}/destroy-qr", headers=auth_headers()).status_code == 200
    )
    assert heartbeat().json()["qr_state"] == "destroyed"

    assert client.delete(f"/api/files/{PROJECT}", headers=auth_headers()).status_code == 200
    assert heartbeat().json()["qr_state"] == "missing"


def test_exists_and_heartbeat_agree(heartbeat, client, isolated_storage):
    _write_state(isolated_storage, "inactive")
    assert client.get(f"/api/files/{PROJECT}/exists").json()["qr_state"] == "inactive"
    assert heartbeat().json()["qr_state"] == "inactive"
