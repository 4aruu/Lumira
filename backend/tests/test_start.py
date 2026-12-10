"""start.py: the one command behind "Start Lumira.cmd"."""

import http.server
import json
import threading

import pytest


@pytest.fixture
def steps(monkeypatch, settings_env):
    """Replace the slow or machine-wide steps; returns the order they ran in."""
    import start
    from core.config import get_settings

    ran: list[str] = []

    def _step(name, result=None):
        def _run(*_args, **_kwargs):
            ran.append(name)
            return result

        return _run

    monkeypatch.setattr(start, "already_running", _step("port", False))
    monkeypatch.setattr(start, "load_settings", lambda *_a, **_k: get_settings())
    monkeypatch.setattr(start, "ensure_ollama", _step("ollama"))
    monkeypatch.setattr(start, "keep_search_model", _step("search model"))
    monkeypatch.setattr(start, "announce_when_up", _step("announce"))
    monkeypatch.setattr(start, "serve", _step("serve"))
    monkeypatch.setattr(start, "open_browser", _step("browser"))
    # set first, so monkeypatch also undoes what start.main() sets
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", "")
    monkeypatch.delenv("FASTEMBED_CACHE_PATH")
    return ran


def test_a_normal_start_checks_everything_then_serves(steps, settings_env):
    import start

    assert start.main() == 0
    assert steps[0] == "port"
    assert steps[-1] == "serve"
    assert {"ollama", "search model"} <= set(steps)
    assert (settings_env / "data" / "lumira.db").exists()  # migrated


def test_search_model_is_read_from_the_data_folder(steps, settings_env):
    import os

    import start

    start.main()
    kept = settings_env / "data" / "models" / "fastembed"
    assert os.environ["FASTEMBED_CACHE_PATH"] == str(kept)


def test_starting_twice_just_opens_the_browser(steps, monkeypatch):
    import start

    monkeypatch.setattr(start, "already_running", lambda *_a, **_k: True)
    assert start.main() == 0
    assert steps == ["browser"]


def test_a_problem_is_explained_without_a_traceback(steps, monkeypatch, capsys):
    import start
    from core.preflight import StartupProblem

    def _broken(*_args, **_kwargs):
        raise StartupProblem("Ollama is not installed.")

    monkeypatch.setattr(start, "ensure_ollama", _broken)
    assert start.main() == 1
    out = capsys.readouterr()
    assert "Ollama is not installed." in out.out
    assert "Traceback" not in out.out + out.err
    assert "serve" not in steps


@pytest.mark.parametrize(
    ("checks", "expected"),
    [
        ({"database": {"ok": True}}, "Lumira is ready"),
        ({"answer_model": {"ok": False, "error": "ConnectionError"}}, "can't answer questions"),
        ({"transcription": {"ok": False, "error": "RuntimeError"}}, "can't hear voice questions"),
    ],
)
def test_browser_opens_once_up_and_says_what_is_not_working(checks, expected, capsys):
    import start

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            ready = all(c["ok"] for c in checks.values())
            self.send_response(200 if ready else 503)
            self.end_headers()
            self.wfile.write(json.dumps({"ready": ready, "checks": checks}).encode())

        def log_message(self, *args):
            pass

    opened = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        start.announce_when_up(
            server.server_address[1], opened.append, wait_seconds=5, poll_seconds=0.05
        )
    finally:
        server.shutdown()
        server.server_close()
    assert opened == [f"http://localhost:{server.server_address[1]}"]
    assert expected in capsys.readouterr().out


def test_browser_stays_closed_when_lumira_never_comes_up(capsys):
    import socket

    import start

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    opened = []
    start.announce_when_up(port, opened.append, wait_seconds=0.2, poll_seconds=0.05)
    assert opened == []


def test_migrating_leaves_logging_to_the_app(steps, monkeypatch):
    import logging

    import start

    # Otherwise every log line is printed twice once the app adds its own handler.
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    start.main()
    assert logging.getLogger().handlers == []


def test_a_failed_migration_is_a_plain_problem(steps, monkeypatch, tmp_path, capsys):
    import start

    blocker = tmp_path / "data" / "lumira.db"
    blocker.mkdir(parents=True)  # a folder where the database file should be
    assert start.main() == 1
    assert "database" in capsys.readouterr().out
    assert "serve" not in steps
