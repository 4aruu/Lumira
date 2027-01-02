"""Checks run before Lumira starts. Each failure is a StartupProblem in plain words."""

import http.client
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import httpx
from pydantic import ValidationError

from core.config import BACKEND_DIR, EMAIL_PATTERN, Settings
from services import answer_model

ENV_FILE = BACKEND_DIR / ".env"
PARALLEL = Settings.model_fields["rag_parallel"].default

logger = logging.getLogger(__name__)

SETTING_HINTS = {
    "smtp_email": "the Gmail address that sends dashboard sign-in codes",
    "smtp_password": "the Gmail App Password for that address",
    "jwt_secret": "at least 32 characters; scripts\\setup.ps1 generates one",
    "exhibitor_emails": "the email addresses allowed to sign in to the dashboard",
}


class StartupProblem(Exception):
    """Lumira can't start. The message is shown as is to whoever opened it."""


def load_settings(env_file: Path = ENV_FILE, ask: Callable[[str], str] | None = None) -> Settings:
    """Load the settings, asking for the sign-in email if it is the one thing a person must give."""
    try:
        return Settings(_env_file=env_file)
    except ValidationError as exc:
        wrong = [str(error["loc"][0]) for error in exc.errors()]
    if ask and "exhibitor_emails" in wrong:
        _save_setting(env_file, "EXHIBITOR_EMAILS", _ask_for_email(ask))
        return load_settings(env_file)
    lines = [f"  {name.upper()} - {SETTING_HINTS.get(name, 'not valid')}" for name in wrong]
    raise StartupProblem(
        f"Some settings are missing or not valid. Fix them in {env_file}:\n" + "\n".join(lines)
    ) from None  # the original error could be mistaken for a crash


def _ask_for_email(ask: Callable[[str], str]) -> str:
    while True:
        try:
            email = ask("Email address for signing in to the dashboard: ").strip()
        except (EOFError, KeyboardInterrupt):
            raise StartupProblem(
                "Lumira needs EXHIBITOR_EMAILS, the email address for signing in to the dashboard."
            ) from None
        if EMAIL_PATTERN.fullmatch(email):
            return email
        print("That doesn't look like an email address.")


def _save_setting(env_file: Path, name: str, value: str) -> None:
    with env_file.open(encoding="utf-8", newline="") as file:
        text = file.read()
    newline = "\r\n" if "\r\n" in text else "\n"
    pattern = re.compile(rf"^[ \t]*{name}[ \t]*=.*?(?=\r?$)", re.MULTILINE)
    if pattern.search(text):
        text = pattern.sub(lambda _match: f"{name}={value}", text, count=1)
    else:
        if text and not text.endswith("\n"):
            text += newline
        text += f"{name}={value}{newline}"
    with env_file.open("w", encoding="utf-8", newline="") as file:
        file.write(text)


def start_ollama(parallel: int = PARALLEL) -> None:
    """Start Ollama in the background, answering `parallel` questions at once (research R13).
    It keeps running after Lumira closes."""
    local = Path(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    exe = shutil.which("ollama") or (str(local) if local.is_file() else None)
    if exe is None:
        raise StartupProblem("Ollama is not installed. Install it from https://ollama.com/download")
    subprocess.Popen(  # noqa: S603 - fixed arguments
        [exe, "serve"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env={**os.environ, "OLLAMA_NUM_PARALLEL": str(parallel)},
    )


def ensure_ollama(
    start: Callable[[int], None] = start_ollama, wait_seconds: float = 30, parallel: int = PARALLEL
) -> None:
    """Make sure Ollama is running, answering `parallel` questions at once, with the model."""
    installed = _model_installed()
    if installed is not None and "OLLAMA_NUM_PARALLEL" not in os.environ:
        # Ollama started on its own (at sign-in, say), so Lumira couldn't tell it how many to
        # answer at once. Lumira still sends it no more than RAG_PARALLEL.
        logger.warning(
            "Ollama was already running without OLLAMA_NUM_PARALLEL, so it may answer one "
            "visitor at a time. Set OLLAMA_NUM_PARALLEL=%s as a Windows user variable, then "
            "quit and reopen Ollama.",
            parallel,
        )
    if installed is None:
        print("Starting Ollama")
        start(parallel)
        deadline = time.monotonic() + wait_seconds
        while (installed := _model_installed()) is None:
            if time.monotonic() > deadline:
                raise StartupProblem("Ollama did not start. Open Ollama yourself, then try again.")
            time.sleep(0.25)
    if not installed:
        raise StartupProblem(
            "The answer model is not installed. Connect to the internet and run:\n"
            f"  ollama pull {answer_model.MODEL}"
        )


def _model_installed() -> bool | None:
    """None when Ollama can't be reached."""
    try:
        return answer_model.is_installed()
    except (ConnectionError, httpx.HTTPError):
        return None


def already_running(port: int, timeout: float = 2) -> bool:
    """True when Lumira is already on this port; StartupProblem when something else is."""
    try:
        # On Windows a closed local port can time out instead of refusing.
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except OSError:
        return False
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request("GET", "/api/health")
        if json.loads(connection.getresponse().read()).get("status") == "Lumira Backend Online":
            return True
    except (OSError, http.client.HTTPException, ValueError, AttributeError):
        pass  # not Lumira: reported below
    finally:
        connection.close()
    raise StartupProblem(
        f"Lumira needs port {port}, but another program is using it. Close it, then try again."
    )


def keep_search_model(temp_cache: Path, kept: Path) -> None:
    """Copy the search model out of the Temp folder, which Windows may empty at any time."""
    if kept.exists() or not temp_cache.is_dir():
        return
    partial = kept.with_name(kept.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)  # left by an interrupted copy
    shutil.copytree(temp_cache, partial)
    partial.rename(kept)
