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

    try:
        # "small" is the sweet spot for laptop CPUs.
        stt_model = WhisperModel("small", device="cpu", compute_type="int8")
        logger.info("faster-whisper ready", extra={"fields": {"model": "small"}})
    except Exception:
        stt_model = None
        logger.exception("faster-whisper failed to load; /api/stt will return 503")
