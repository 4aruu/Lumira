"""scripts/build-frontend.ps1 rebuilds only when needed, and needs the internet only to install."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build-frontend.ps1"
SHELL = shutil.which("pwsh") or shutil.which("powershell")
OLD, NEW = 1_600_000_000, 1_700_000_000

pytestmark = pytest.mark.skipif(SHELL is None, reason="PowerShell not installed")


@pytest.fixture
def frontend(tmp_path):
    """An up-to-date build: dist newer than src, node_modules newer than the lockfile."""
    root = tmp_path / "frontend"
    for name, when in {
        "src/App.jsx": OLD,
        "package-lock.json": OLD,
        "node_modules/.package-lock.json": NEW,
        "dist/index.html": NEW,
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", "utf-8")
        os.utime(path, (when, when))
    return root


def _run(frontend: Path, *, npm_fails: bool = False, npm_missing: bool = False):
    """Run the script with a fake npm that records its arguments; returns (process, npm calls)."""
    bin_dir = frontend.parent / "bin"
    bin_dir.mkdir()
    log = frontend.parent / "npm.log"
    code = 1 if npm_fails else 0
    if not npm_missing:
        if sys.platform == "win32":
            (bin_dir / "npm.cmd").write_text(f'@echo %*>>"{log}"\r\n@exit /b {code}\r\n', "utf-8")
        else:
            npm = bin_dir / "npm"
            npm.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexit {code}\n', "utf-8")
            npm.chmod(0o755)
    # Only the fake npm is findable, apart from the system folders PowerShell itself needs.
    system = os.environ.get("SYSTEMROOT", "")
    path = os.pathsep.join([str(bin_dir), *([rf"{system}\System32"] if system else [])])
    process = subprocess.run(  # noqa: S603 - fixed script, test-controlled arguments
        [SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
         "-Frontend", str(frontend)],
        capture_output=True, text=True, timeout=60, env={**os.environ, "PATH": path},
    )  # fmt: skip
    calls = log.read_text("utf-8").splitlines() if log.exists() else []
    return process, [c.strip() for c in calls]


def test_up_to_date_build_runs_nothing(frontend):
    process, calls = _run(frontend)
    assert process.returncode == 0, process.stderr
    assert calls == []


def test_changed_source_rebuilds_without_reinstalling(frontend):
    os.utime(frontend / "src" / "App.jsx", (NEW + 10, NEW + 10))
    process, calls = _run(frontend)
    assert process.returncode == 0, process.stderr
    assert calls == ["run build"]


def test_changed_lockfile_reinstalls_before_rebuilding(frontend):
    os.utime(frontend / "src" / "App.jsx", (NEW + 10, NEW + 10))
    os.utime(frontend / "package-lock.json", (NEW + 10, NEW + 10))
    _, calls = _run(frontend)
    assert calls == ["ci", "run build"]


def test_first_build_installs_packages(frontend):
    shutil.rmtree(frontend / "node_modules")
    shutil.rmtree(frontend / "dist")
    _, calls = _run(frontend)
    assert calls == ["ci", "run build"]


@pytest.mark.parametrize("broken", [{"npm_fails": True}, {"npm_missing": True}])
def test_failed_rebuild_keeps_the_last_good_screens_and_says_so(frontend, broken):
    os.utime(frontend / "src" / "App.jsx", (NEW + 10, NEW + 10))
    process, _ = _run(frontend, **broken)
    assert process.returncode == 0, process.stderr
    assert "previous version of the screens" in process.stdout
    assert (frontend / "dist" / "index.html").exists()


@pytest.mark.parametrize("broken", [{"npm_fails": True}, {"npm_missing": True}])
def test_failed_first_build_stops_with_a_plain_message(frontend, broken):
    shutil.rmtree(frontend / "dist")
    process, _ = _run(frontend, **broken)
    assert process.returncode == 1
    assert "Lumira's screens could not be built" in process.stdout + process.stderr
