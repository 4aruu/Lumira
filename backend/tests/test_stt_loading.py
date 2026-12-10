"""Whisper loads from its saved copy, so a blocked internet connection can't stop it."""

import pytest
from huggingface_hub.errors import LocalEntryNotFoundError


@pytest.fixture
def whisper(monkeypatch):
    """Stand in for WhisperModel; `saved` decides whether a local copy exists."""
    import faster_whisper

    from services import stt_service

    class FakeWhisper:
        saved = True
        attempts: list[bool] = []

        def __init__(self, _size, *, local_files_only=False, **_kwargs):
            FakeWhisper.attempts.append(local_files_only)
            if local_files_only and not FakeWhisper.saved:
                raise LocalEntryNotFoundError("not saved")

    monkeypatch.setattr(faster_whisper, "WhisperModel", FakeWhisper)
    monkeypatch.setattr(stt_service, "stt_model", None)
    return FakeWhisper


def test_a_saved_model_loads_without_the_internet(whisper):
    from services import stt_service

    whisper.saved, whisper.attempts = True, []
    stt_service.load_stt_model()
    assert isinstance(stt_service.stt_model, whisper)
    assert whisper.attempts == [True]


def test_a_missing_model_is_downloaded(whisper):
    from services import stt_service

    whisper.saved, whisper.attempts = False, []
    stt_service.load_stt_model()
    assert isinstance(stt_service.stt_model, whisper)
    assert whisper.attempts == [True, False]
