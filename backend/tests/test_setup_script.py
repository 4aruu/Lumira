"""T050: scripts/ensure-env.ps1 fills in JWT_SECRET once and warns about EXHIBITOR_EMAILS."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ensure-env.ps1"
SHELL = shutil.which("pwsh") or shutil.which("powershell")

pytestmark = pytest.mark.skipif(SHELL is None, reason="PowerShell not installed")


def _run(env_file: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed script, test-controlled arguments
        [SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
         "-EnvFile", str(env_file), "-Python", sys.executable],
        capture_output=True, text=True, timeout=60, check=True,
    )  # fmt: skip


def _secret_lines(env_file: Path) -> list[str]:
    return [line for line in env_file.read_text("utf-8").splitlines() if "JWT_SECRET" in line]


def test_blank_secret_is_filled_once(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SMTP_EMAIL=a@b.c\nJWT_SECRET=\nEXHIBITOR_EMAILS=x@example.com\n", "utf-8")

    _run(env_file)
    lines = _secret_lines(env_file)
    assert len(lines) == 1
    assert re.fullmatch(r"JWT_SECRET=[A-Za-z0-9_-]{64}", lines[0])
    after_first = env_file.read_bytes()

    _run(env_file)
    assert env_file.read_bytes() == after_first  # second run changes nothing


def test_missing_secret_is_appended(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SMTP_EMAIL=a@b.c\nEXHIBITOR_EMAILS=x@example.com\n", "utf-8")
    _run(env_file)
    text = env_file.read_text("utf-8")
    assert text.startswith("SMTP_EMAIL=a@b.c\nEXHIBITOR_EMAILS=x@example.com\n")
    assert len(_secret_lines(env_file)) == 1


def test_existing_secret_is_kept(tmp_path):
    env_file = tmp_path / ".env"
    original = "JWT_SECRET=keep-this-value-keep-this-value-1234\nEXHIBITOR_EMAILS=x@e.com\n"
    env_file.write_text(original, "utf-8")
    _run(env_file)
    assert env_file.read_text("utf-8") == original


@pytest.mark.parametrize("content", ["EXHIBITOR_EMAILS=\n", "SMTP_EMAIL=a@b.c\n"])
def test_warns_when_exhibitor_emails_missing_or_blank(tmp_path, content):
    env_file = tmp_path / ".env"
    env_file.write_text(content, "utf-8")
    assert "EXHIBITOR_EMAILS" in _run(env_file).stdout


def test_no_warning_when_exhibitor_emails_set(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("EXHIBITOR_EMAILS=x@example.com\n", "utf-8")
    assert "EXHIBITOR_EMAILS" not in _run(env_file).stdout
