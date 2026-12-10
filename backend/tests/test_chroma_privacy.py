"""Chroma must not send usage reports over the internet."""

import ast
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


def _chroma_calls() -> list:
    """Every Chroma(...) in the app."""
    found = []
    for path in BACKEND.rglob("*.py"):
        name = path.relative_to(BACKEND).as_posix()
        if name.startswith("tests/"):
            continue
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Chroma":
                found.append(pytest.param(node, id=f"{name}:{node.lineno}"))
    return found


@pytest.mark.parametrize("call", _chroma_calls())
def test_every_place_that_opens_chroma_turns_usage_reports_off(call):
    given = {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords}
    assert given.get("client_settings") == "chroma_settings()"


def test_the_running_vector_store_sends_no_usage_reports():
    from Utils.pdfvectorising import vectorstore

    assert vectorstore._client.get_settings().anonymized_telemetry is False


def test_the_setting_can_be_shared_by_every_place(tmp_path):
    """Chroma refuses to open one folder twice with different settings."""
    from langchain_chroma import Chroma

    from services.chroma import chroma_settings

    for _ in range(2):
        Chroma(persist_directory=str(tmp_path / "db"), client_settings=chroma_settings())
