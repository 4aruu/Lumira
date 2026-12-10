from pathlib import Path

REQ = Path(__file__).resolve().parents[1] / "requirements.txt"


def test_requirements_is_utf8_without_bom():
    raw = REQ.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and not raw.startswith(b"\xff\xfe")
    raw.decode("utf-8")


def test_requirements_all_pinned_and_complete():
    lines = [
        line.strip()
        for line in REQ.read_text("utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert all("==" in line for line in lines)
    names = {line.split("==")[0].lower() for line in lines}
    for required in {
        "fastapi",
        "uvicorn",
        "python-multipart",
        "pydantic-settings",
        "sqlalchemy",
        "alembic",
        "fastembed",
        "faster-whisper",
        "edge-tts",
        "ollama",
        "pypdf",
        "fpdf2",
        "python-docx",
        "numpy",
        "pyjwt",
        "slowapi",
        "limits",
    }:
        assert required in names


def _pinned(name: str) -> tuple[int, ...]:
    for line in REQ.read_text("utf-8").splitlines():
        if line.lower().startswith(f"{name}=="):
            return tuple(int(part) for part in line.split("==")[1].strip().split("."))
    raise AssertionError(f"{name} is not pinned")


def test_edge_tts_is_new_enough_for_the_speech_service():
    # Microsoft's speech service rejects edge-tts 7.2.7 with 403 (seen live 2026-12-09),
    # which silenced every spoken answer. 7.4.2 is the first version verified to work.
    assert _pinned("edge-tts") >= (7, 4, 2)
