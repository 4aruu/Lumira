"""The answer model is loaded at startup and stays loaded, so the first question is quick."""

import socket

import pytest

from tests.fake_ollama import fake_ollama


@pytest.fixture
def dead_ollama(monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{port}")


def _use(monkeypatch, server) -> None:
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")


def test_loading_asks_ollama_to_keep_the_model_loaded_all_day(monkeypatch):
    from services import answer_model

    with fake_ollama([answer_model.MODEL]) as server:
        _use(monkeypatch, server)
        answer_model.load_answer_model()
    [request] = server.generate_requests
    assert (request["model"], request["keep_alive"]) == (answer_model.MODEL, "24h")
    # A different size at the first question would make Ollama load the model all over again.
    assert request["options"]["num_ctx"] == answer_model.CONTEXT_TOKENS


def test_loading_survives_ollama_being_off(dead_ollama, caplog):
    from services import answer_model

    answer_model.load_answer_model()  # must not stop the rest of Lumira from starting
    assert "answer model failed to load" in caplog.text


def test_check_passes_when_model_is_installed(monkeypatch):
    from services import answer_model

    with fake_ollama([answer_model.MODEL, "other:1b"]) as server:
        _use(monkeypatch, server)
        answer_model.answer_model_check()


def test_check_fails_when_model_is_missing(monkeypatch):
    from services import answer_model

    with fake_ollama([f"{answer_model.MODEL}-vision"]) as server:
        _use(monkeypatch, server)
        with pytest.raises(RuntimeError, match=answer_model.MODEL):
            answer_model.answer_model_check()


def test_check_fails_when_ollama_is_off(dead_ollama):
    from services import answer_model

    with pytest.raises(ConnectionError):
        answer_model.answer_model_check()


def test_startup_loads_the_answer_model(app, monkeypatch):
    from fastapi.testclient import TestClient

    import main

    loaded = []
    monkeypatch.setattr(main.answer_model, "load_answer_model", lambda: loaded.append(True))
    with TestClient(app):
        assert loaded == [True]


def test_ready_reports_the_answer_model(client, dead_ollama):
    checks = client.get("/api/ready").json()["checks"]
    assert checks["answer_model"] == {"ok": False, "error": "ConnectionError"}


def test_ready_leaves_transcription_out_when_it_is_switched_off(client):
    # settings_env sets STT_ENABLED=false
    assert "transcription" not in client.get("/api/ready").json()["checks"]
