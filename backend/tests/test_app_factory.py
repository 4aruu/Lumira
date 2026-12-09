import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

# Runs in a fresh interpreter: importing main and building the app must not construct
# WhisperModel. A subprocess keeps the re-import from leaving duplicate route modules behind
# for later tests.
_PROBE = """
import faster_whisper

constructed = []

def _no_whisper(*args, **kwargs):
    constructed.append(args)
    raise AssertionError("WhisperModel must not be constructed")

faster_whisper.WhisperModel = _no_whisper

import main
from core.config import get_settings
from services import stt_service

app = main.create_app(get_settings())
assert app.routes
assert stt_service.stt_model is None, "stt_model was loaded"
assert constructed == [], f"WhisperModel constructed: {constructed}"
print("OK")
"""


def test_create_app_builds_without_loading_whisper(settings_env):
    result = subprocess.run(  # noqa: S603  (fixed interpreter and script)
        [sys.executable, "-c", _PROBE],
        cwd=BACKEND,
        # legacy modules print emoji at import; piped stdout must accept them
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.strip().endswith("OK")
