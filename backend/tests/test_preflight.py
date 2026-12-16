"""core.preflight: every reason Lumira can't start is named in plain words before it starts."""

import http.server
import json
import socket
import threading

import pytest

from tests.fake_ollama import fake_ollama

SETTING_NAMES = ("SMTP_EMAIL", "SMTP_PASSWORD", "JWT_SECRET", "EXHIBITOR_EMAILS")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    """A .env with everything filled in; nothing comes from the real environment."""
    for name in SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / ".env"
    path.write_text(
        f"SMTP_EMAIL=booth@example.com\nSMTP_PASSWORD=pw\nJWT_SECRET={'j' * 40}\n"
        "EXHIBITOR_EMAILS=me@example.com\n",
        "utf-8",
    )
    return path


# --- settings ---------------------------------------------------------------------------


def test_complete_settings_load(env_file):
    from core.preflight import load_settings

    assert load_settings(env_file).exhibitor_emails == frozenset({"me@example.com"})


def test_every_missing_setting_is_named_with_what_to_do(env_file):
    from core.preflight import StartupProblem, load_settings

    env_file.write_text(f"JWT_SECRET={'j' * 40}\nEXHIBITOR_EMAILS=me@example.com\n", "utf-8")
    with pytest.raises(StartupProblem) as caught:
        load_settings(env_file)
    message = str(caught.value)
    assert "SMTP_EMAIL" in message and "SMTP_PASSWORD" in message
    assert str(env_file) in message
    assert "JWT_SECRET" not in message  # only what is wrong


def test_a_rejected_secret_is_never_shown(env_file):
    from core.preflight import StartupProblem, load_settings

    text = env_file.read_text("utf-8").replace("j" * 40, "tooshort-hunter2")
    env_file.write_text(text, "utf-8")
    with pytest.raises(StartupProblem) as caught:
        load_settings(env_file)
    assert "JWT_SECRET" in str(caught.value)
    assert "hunter2" not in str(caught.value)


@pytest.mark.parametrize("line", ["EXHIBITOR_EMAILS=\n", ""])
def test_missing_exhibitor_email_is_asked_for_and_saved(env_file, line):
    from core.preflight import load_settings

    before = env_file.read_text("utf-8").replace("EXHIBITOR_EMAILS=me@example.com\n", "")
    env_file.write_text(line + before, "utf-8")
    answers = iter(["not-an-email", "  New@Example.com "])

    settings = load_settings(env_file, ask=lambda _prompt: next(answers))

    assert settings.exhibitor_emails == frozenset({"new@example.com"})
    lines = env_file.read_text("utf-8").splitlines()
    assert [x for x in lines if "EXHIBITOR" in x] == ["EXHIBITOR_EMAILS=New@Example.com"]
    assert [x for x in lines if "EXHIBITOR" not in x] == before.splitlines()


def test_saved_exhibitor_email_survives_a_restart(env_file):
    from core.preflight import load_settings

    env_file.write_text(env_file.read_text("utf-8").replace("me@example.com", ""), "utf-8")
    load_settings(env_file, ask=lambda _prompt: "new@example.com")

    def _never(_prompt):
        raise AssertionError("asked twice")

    assert load_settings(env_file, ask=_never).exhibitor_emails == {"new@example.com"}


def test_closing_the_question_is_a_plain_problem(env_file):
    from core.preflight import StartupProblem, load_settings

    env_file.write_text(env_file.read_text("utf-8").replace("me@example.com", ""), "utf-8")

    def _closed(_prompt):
        raise EOFError

    with pytest.raises(StartupProblem, match="EXHIBITOR_EMAILS"):
        load_settings(env_file, ask=_closed)


# --- Ollama -----------------------------------------------------------------------------


def test_running_ollama_with_the_model_needs_nothing(monkeypatch):
    from core.preflight import ensure_ollama
    from services import answer_model

    def _no_start(parallel):
        raise AssertionError("already running")

    with fake_ollama([answer_model.MODEL]) as server:
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")
        ensure_ollama(start=_no_start)


def test_ollama_is_started_when_it_is_off(monkeypatch):
    from core.preflight import ensure_ollama
    from services import answer_model

    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{_free_port()}")
    with fake_ollama([answer_model.MODEL]) as server:

        def _start(parallel):
            monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")
            started.append(parallel)

        started = []
        ensure_ollama(start=_start, parallel=3)
        assert started == [3]


def test_ollama_that_never_comes_up_is_a_plain_problem(monkeypatch):
    from core.preflight import StartupProblem, ensure_ollama

    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{_free_port()}")
    with pytest.raises(StartupProblem, match="Ollama"):
        ensure_ollama(start=lambda parallel: None, wait_seconds=0.2)


def test_missing_answer_model_says_how_to_get_it(monkeypatch):
    from core.preflight import StartupProblem, ensure_ollama
    from services import answer_model

    with fake_ollama([]) as server:
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")
        with pytest.raises(StartupProblem, match=f"ollama pull {answer_model.MODEL}"):
            ensure_ollama()


def test_ollama_is_started_with_as_many_parallel_answers_as_lumira_allows(monkeypatch, tmp_path):
    import subprocess

    from core import preflight

    started = {}
    monkeypatch.setattr(preflight.shutil, "which", lambda name: str(tmp_path / "ollama.exe"))
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kwargs: started.update(kwargs))
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:1")
    preflight.start_ollama(parallel=3)
    assert started["env"]["OLLAMA_NUM_PARALLEL"] == "3"
    assert started["env"]["OLLAMA_HOST"] == "127.0.0.1:1"  # the rest of the environment is kept


def test_a_running_ollama_without_the_parallel_setting_is_warned_about(monkeypatch, caplog):
    from core.preflight import ensure_ollama
    from services import answer_model

    monkeypatch.delenv("OLLAMA_NUM_PARALLEL", raising=False)
    with fake_ollama([answer_model.MODEL]) as server:
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")
        ensure_ollama(start=lambda parallel: None, parallel=3)
    assert "OLLAMA_NUM_PARALLEL=3" in caplog.text


def test_a_running_ollama_with_the_parallel_setting_is_not_warned_about(monkeypatch, caplog):
    from core.preflight import ensure_ollama
    from services import answer_model

    monkeypatch.setenv("OLLAMA_NUM_PARALLEL", "4")
    with fake_ollama([answer_model.MODEL]) as server:
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")
        ensure_ollama(start=lambda parallel: None)
    assert "OLLAMA_NUM_PARALLEL" not in caplog.text


def test_ollama_not_installed_says_where_to_get_it(monkeypatch, tmp_path):
    from core.preflight import StartupProblem, start_ollama

    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    with pytest.raises(StartupProblem, match="ollama.com"):
        start_ollama()


# --- port -------------------------------------------------------------------------------


def _server_replying(status: int, body: dict):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_free_port_means_not_running():
    from core.preflight import already_running

    assert already_running(_free_port()) is False


def test_a_running_lumira_is_recognised():
    from core.preflight import already_running

    server = _server_replying(200, {"status": "Lumira Backend Online"})
    try:
        assert already_running(server.server_address[1]) is True
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("reply", [(200, {"status": "ok"}), (404, {})])
def test_another_program_on_the_port_is_a_plain_problem(reply):
    from core.preflight import StartupProblem, already_running

    server = _server_replying(*reply)
    port = server.server_address[1]
    try:
        with pytest.raises(StartupProblem, match=str(port)):
            already_running(port)
    finally:
        server.shutdown()
        server.server_close()


def test_a_silent_program_on_the_port_is_a_plain_problem():
    from core.preflight import StartupProblem, already_running

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with pytest.raises(StartupProblem, match="another program"):
            already_running(listener.getsockname()[1], timeout=0.3)


# --- search model cache -----------------------------------------------------------------


def test_search_model_moves_out_of_the_temp_folder(tmp_path):
    from core.preflight import keep_search_model

    temp_cache, kept = tmp_path / "temp", tmp_path / "data" / "models"
    (temp_cache / "models--x").mkdir(parents=True)
    (temp_cache / "models--x" / "model.onnx").write_bytes(b"weights")

    keep_search_model(temp_cache, kept)

    assert (kept / "models--x" / "model.onnx").read_bytes() == b"weights"


def test_a_kept_search_model_is_not_overwritten(tmp_path):
    from core.preflight import keep_search_model

    temp_cache, kept = tmp_path / "temp", tmp_path / "kept"
    for folder, content in ((temp_cache, b"new"), (kept, b"mine")):
        (folder / "models--x").mkdir(parents=True)
        (folder / "models--x" / "model.onnx").write_bytes(content)
    keep_search_model(temp_cache, kept)
    assert (kept / "models--x" / "model.onnx").read_bytes() == b"mine"


def test_no_temp_copy_leaves_nothing_behind(tmp_path):
    from core.preflight import keep_search_model

    keep_search_model(tmp_path / "absent", tmp_path / "kept")
    assert not (tmp_path / "kept").exists()


def test_an_interrupted_copy_is_not_mistaken_for_the_model(tmp_path, monkeypatch):
    import shutil

    from core.preflight import keep_search_model

    temp_cache, kept = tmp_path / "temp", tmp_path / "kept"
    (temp_cache / "models--x").mkdir(parents=True)
    (temp_cache / "models--x" / "model.onnx").write_bytes(b"weights")

    def _power_cut(_src, dst, **_kwargs):
        dst.mkdir(parents=True)
        (dst / "half").write_bytes(b"")
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "copytree", _power_cut)
        with pytest.raises(OSError, match="disk full"):
            keep_search_model(temp_cache, kept)
    keep_search_model(temp_cache, kept)
    assert (kept / "models--x" / "model.onnx").read_bytes() == b"weights"
