"""start.py: the one command behind "Start Lumira.cmd"."""

import http.server
import json
import threading
from pathlib import Path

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
    monkeypatch.setattr(start, "start_tunnel", _step("tunnel"))
    monkeypatch.setattr(start, "stop_tunnel", _step("stop tunnel"))
    monkeypatch.setattr(start, "open_browser", _step("browser"))
    # set first, so monkeypatch also undoes what start.main() sets
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", "")
    monkeypatch.delenv("FASTEMBED_CACHE_PATH")
    return ran


def test_a_normal_start_checks_everything_then_serves(steps, settings_env):
    import start

    assert start.main() == 0
    assert steps[0] == "port"
    assert steps[-3:] == ["tunnel", "serve", "stop tunnel"]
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


def test_the_tunnel_is_stopped_even_when_serving_fails(steps, monkeypatch):
    import start

    def _broken():
        raise RuntimeError("port taken")

    monkeypatch.setattr(start, "serve", _broken)
    with pytest.raises(RuntimeError):
        start.main()
    assert steps[-2:] == ["tunnel", "stop tunnel"]


class _Popen:
    """Records how the tunnel program would be started."""

    def __init__(self):
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        return "the tunnel"


def test_no_tunnel_without_a_tunnel_name(settings_env):
    import start
    from core.config import get_settings

    popen = _Popen()
    tunnel = start.start_tunnel(get_settings(), which=lambda _name: "cloudflared", popen=popen)
    assert tunnel is None
    assert popen.calls == []


def test_the_tunnel_carries_visitors_to_this_server(settings_env, monkeypatch, capsys):
    import start
    from core.config import ensure_data_dirs, get_settings

    monkeypatch.setenv("TUNNEL_NAME", "lumira")
    get_settings.cache_clear()
    settings = get_settings()
    ensure_data_dirs(settings)
    popen = _Popen()
    tunnel = start.start_tunnel(settings, which=lambda _name: "C:/bin/cloudflared.exe", popen=popen)
    assert tunnel == "the tunnel"
    [(args, kwargs)] = popen.calls
    assert args == [
        "C:/bin/cloudflared.exe",
        "tunnel",
        "--no-autoupdate",
        "run",
        "--url",
        f"http://127.0.0.1:{start.PORT}",
        "lumira",
    ]
    log = kwargs["stdout"]
    assert Path(log.name) == settings.log_dir / "tunnel.log"
    log.close()
    assert "tunnel" in capsys.readouterr().out.lower()


def test_a_missing_tunnel_program_still_starts_lumira_with_a_warning(
    settings_env, monkeypatch, capsys
):
    import start
    from core.config import get_settings

    monkeypatch.setenv("TUNNEL_NAME", "lumira")
    get_settings.cache_clear()
    popen = _Popen()
    assert start.start_tunnel(get_settings(), which=lambda _name: None, popen=popen) is None
    assert popen.calls == []
    out = capsys.readouterr().out
    assert "WARNING" in out and "cloudflared" in out


def test_stopping_the_tunnel_ends_its_program():
    import subprocess
    import sys

    import start

    program = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])  # noqa: S603
    start.stop_tunnel(program)
    assert program.wait(timeout=10) is not None


def test_stopping_no_tunnel_is_fine():
    import start

    start.stop_tunnel(None)


def test_lumira_says_where_visitors_go(capsys):
    import start

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"ready": True, "checks": {}}).encode())

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        start.announce_when_up(
            server.server_address[1],
            lambda _url: None,
            wait_seconds=5,
            poll_seconds=0.05,
            visitor_url="https://lumira.example.com",
        )
    finally:
        server.shutdown()
        server.server_close()
    assert "Visitors' QR codes open https://lumira.example.com" in capsys.readouterr().out


def test_ollama_is_asked_for_the_parallel_setting(steps, settings_env, monkeypatch):
    import start
    from core.config import get_settings

    monkeypatch.setenv("RAG_PARALLEL", "3")
    get_settings.cache_clear()
    given = {}
    monkeypatch.setattr(start, "ensure_ollama", lambda **kwargs: given.update(kwargs))
    start.main()
    assert given == {"parallel": 3}
