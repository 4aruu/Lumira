import asyncio
import logging

logger = logging.getLogger(__name__)

# Loaded by load_stt_model() at app startup (see main.create_app), never at import time,
# so tests and tooling can import the app without downloading Whisper.
stt_model = None

# Concurrency Lock
inference_lock = asyncio.Semaphore(4)


def load_stt_model() -> None:
    """Load Faster-Whisper into the module-level `stt_model`. On failure it stays None (503)."""
    global stt_model
    from faster_whisper import WhisperModel
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        # "small" is the sweet spot for laptop CPUs.
        options = {"device": "cpu", "compute_type": "int8"}
        try:
            # The saved copy first: otherwise a blocked connection (an event Wi-Fi sign-in
            # page, a proxy) stops a model that is already on this computer from loading.
            stt_model = WhisperModel("small", local_files_only=True, **options)
        except LocalEntryNotFoundError:
            logger.info("faster-whisper is not saved on this computer yet; downloading it")
            stt_model = WhisperModel("small", **options)
        logger.info("faster-whisper ready", extra={"fields": {"model": "small"}})
    except Exception:
        stt_model = None
        logger.exception("faster-whisper failed to load; /api/stt will return 503")


def transcription_check() -> None:
    if stt_model is None:
        raise RuntimeError("speech recognition is not loaded")
