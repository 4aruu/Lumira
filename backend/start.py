"""Start Lumira: check everything it needs, serve it, then open it in the browser.

Run from backend/ by scripts/run.ps1, which is what "Start Lumira.cmd" opens.
"""

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path

import uvicorn

from core.config import BACKEND_DIR, ensure_data_dirs
from core.preflight import (
    StartupProblem,
    already_running,
    ensure_ollama,
    keep_search_model,
    load_settings,
)

PORT = 8000

NOT_WORKING = {
    "database": "The dashboard's database is not working.",
    "answer_model": "Lumira can't answer questions: Ollama or its model is not available.",
    "transcription": "Lumira can't hear voice questions: speech recognition did not load. "
    "Connect to the internet and run scripts\\setup.ps1.",
    "speech": "Lumira can't speak its answers: the voice did not load. "
    "Connect to the internet and run scripts\\setup.ps1.",
}


def main() -> int:
    try:
        if already_running(PORT):
            print("Lumira is already running. Opening it in the browser.")
            open_browser(f"http://localhost:{PORT}")
            return 0
        prepare()
    except StartupProblem as problem:
        print(f"\nLumira can't start yet.\n\n{problem}\n")
        return 1
    print("Starting Lumira. This takes about 15 seconds.")
    threading.Thread(target=announce_when_up, args=(PORT, open_browser), daemon=True).start()
    serve()
    return 0


def prepare() -> None:
    settings = load_settings(ask=input if sys.stdin and sys.stdin.isatty() else None)
    ensure_ollama()
    ensure_data_dirs(settings)
    migrate_database()

    kept = settings.data_dir / "models" / "fastembed"
    kept.parent.mkdir(parents=True, exist_ok=True)
    keep_search_model(Path(tempfile.gettempdir()) / "fastembed_cache", kept)
    # Read by fastembed when main is imported, so it has to be set before serve().
    os.environ.setdefault("FASTEMBED_CACHE_PATH", str(kept))


def migrate_database() -> None:
    # In its own process: Alembic would otherwise set up logging here, doubling every log line.
    result = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        reason = (result.stderr.strip().splitlines() or ["no reason given"])[-1]
        raise StartupProblem(f"The database could not be prepared: {reason}")


def announce_when_up(
    port: int,
    open_url: Callable[[str], object],
    wait_seconds: float = 300,
    poll_seconds: float = 0.5,
) -> None:
    """Wait for the server, say what is not working, then open the browser."""
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        try:
            checks = _readiness(port)
        except (OSError, http.client.HTTPException, ValueError, KeyError):
            time.sleep(poll_seconds)
            continue
        url = f"http://localhost:{port}"
        failed = [name for name, check in checks.items() if not check["ok"]]
        for name in failed:
            print(f"\nWARNING: {NOT_WORKING.get(name, f'{name} is not working.')}")
        if not failed:
            print(f"\nLumira is ready at {url}")
        print("Keep this window open. Close it to stop Lumira.\n", flush=True)
        open_url(url)
        return


def _readiness(port: int) -> dict[str, dict]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        connection.request("GET", "/api/ready")
        return json.loads(connection.getresponse().read())["checks"]
    finally:
        connection.close()


def open_browser(url: str) -> None:
    webbrowser.open(url)


def serve() -> None:
    # Same settings as main.py: every interface for the booth's network, JSON logging from
    # create_app, proxy headers only from the local tunnel client.
    uvicorn.run(
        "main:app",
        host="0.0.0.0",  # noqa: S104
        port=PORT,
        log_config=None,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )


if __name__ == "__main__":
    sys.exit(main())
