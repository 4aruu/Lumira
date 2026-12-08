import sys

import pytest


@pytest.fixture
def fresh_modules(monkeypatch: pytest.MonkeyPatch):
    """Force main and the STT service to be imported anew inside the test."""
    for name in ("main", "services.stt_service", "routes.chat"):
        monkeypatch.delitem(sys.modules, name, raising=False)


def test_create_app_builds_without_loading_whisper(
    settings_env, restore_root_logger, fresh_modules, monkeypatch
):
    import faster_whisper

    constructed = []

    def _no_whisper(*args, **kwargs):
        constructed.append((args, kwargs))
        raise AssertionError("WhisperModel must not be constructed in tests")

    monkeypatch.setattr(faster_whisper, "WhisperModel", _no_whisper)

    import main
    from core.config import get_settings
    from services import stt_service

    app = main.create_app(get_settings())
    assert app.routes
    assert stt_service.stt_model is None
    assert constructed == []
