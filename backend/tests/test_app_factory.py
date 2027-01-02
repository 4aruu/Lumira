import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

# Runs in a fresh interpreter: importing main and building the app must not load the speech
# model. A subprocess keeps the re-import from leaving duplicate route modules behind for
# later tests.
_PROBE = """
import sys

import main
from core.config import get_settings
from services import transcription

app = main.create_app(get_settings())
assert app.routes
assert not transcription.is_loaded(), "the speech model was loaded"
assert "sherpa_onnx" not in sys.modules, "sherpa_onnx was imported"
print("OK")
"""


def test_create_app_builds_without_loading_the_speech_model(settings_env):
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
