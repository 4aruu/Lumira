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
        "sherpa-onnx",
        "av",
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


def test_the_old_search_stack_is_gone():
    """Lumira's own index replaced LangChain and Chroma (specs/004-rag-agent spec)."""
    text = REQ.read_text("utf-8").lower()
    assert "langchain" not in text
    assert "chromadb" not in text
    backend = REQ.parent
    assert not (backend / "ingest.py").exists()
    assert not (backend / "Utils").exists()
