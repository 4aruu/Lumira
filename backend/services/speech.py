"""Speaks answers aloud with Supertonic, on this computer."""

import asyncio
import io
import logging
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

import av
import numpy as np

logger = logging.getLogger(__name__)

# name: Supertonic speaker number. Must match VOICES in frontend/src/hooks/useAudio.js.
VOICES = {"bright": 2, "deep": 8}
DEFAULT_VOICE = "bright"

SPEED = 1.05
STEPS = 8  # more sounds smoother but takes proportionally longer
PAUSE_SECONDS = 0.15  # after each sentence; the browser plays them back to back
AT_ONCE = 2

MP3_RATE = 24_000
MP3_BITS_PER_SECOND = 64_000
_QUIET = 0.01  # amplitude below which the start or end counts as silence

_FILES = {
    "duration_predictor": "duration_predictor.int8.onnx",
    "text_encoder": "text_encoder.int8.onnx",
    "vector_estimator": "vector_estimator.int8.onnx",
    "vocoder": "vocoder.int8.onnx",
    "tts_json": "tts.json",
    "unicode_indexer": "unicode_indexer.bin",
    "voice_style": "voice.bin",
}

# Loaded by load() at startup, never at import time, so tests and tooling stay light.
_tts = None
_slots = asyncio.Semaphore(AT_ONCE)


def load(model_dir: Path) -> None:
    """Load Supertonic. On failure answers are not spoken (503); they still show on screen."""
    global _tts
    try:
        files = {part: model_dir / name for part, name in _FILES.items()}
        # sherpa-onnx can end the whole process on a missing file, so check first.
        for path in files.values():
            if not path.is_file():
                raise FileNotFoundError(f"{path} is missing; run scripts\\setup.ps1")

        import sherpa_onnx

        _tts = sherpa_onnx.OfflineTts(
            sherpa_onnx.OfflineTtsConfig(
                model=sherpa_onnx.OfflineTtsModelConfig(
                    supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
                        **{part: str(path) for part, path in files.items()}
                    ),
                    num_threads=4,
                )
            )
        )
        _make_mp3("Hello.", DEFAULT_VOICE)  # the first run is slower; have it now
        logger.info("voice ready")
    except Exception:
        _tts = None
        logger.exception("the voice failed to load; /api/speak will return 503")


def is_loaded() -> bool:
    return _tts is not None


def check() -> None:
    if not is_loaded():
        raise RuntimeError("the voice is not loaded")


async def speak(text: str, voice: str, still_wanted: Callable[[], Awaitable[bool]]) -> bytes | None:
    """The text as an MP3, or None if nobody wanted it any more once its turn came."""
    async with _slots:
        if not await still_wanted():
            return None
        return await asyncio.to_thread(_make_mp3, text, voice)


def _make_mp3(text: str, voice: str) -> bytes:
    from sherpa_onnx import GenerationConfig

    started = time.perf_counter()
    config = GenerationConfig()
    config.sid = VOICES[voice]
    config.num_steps = STEPS
    config.speed = SPEED
    config.extra = {"lang": "en"}
    audio = _tts.generate(text, config)
    words = _trim(np.asarray(audio.samples, dtype=np.float32), audio.sample_rate)
    pause = np.zeros(int(PAUSE_SECONDS * audio.sample_rate), dtype=np.float32)
    samples = np.concatenate([words, pause])
    mp3 = _encode(samples, audio.sample_rate)
    # How long, never what was said.
    logger.info(
        "spoken",
        extra={
            "fields": {
                "audio_seconds": round(len(samples) / audio.sample_rate, 1),
                "ms": round((time.perf_counter() - started) * 1000),
            }
        },
    )
    return mp3


def _trim(samples: np.ndarray, rate: int) -> np.ndarray:
    """Supertonic adds up to half a second of silence before and after the words."""
    loud = np.flatnonzero(np.abs(samples) > _QUIET)
    if not len(loud):
        return samples[: rate // 10]
    start = max(0, loud[0] - rate // 20)
    return samples[start : loud[-1] + rate * 3 // 20]


def _encode(samples: np.ndarray, rate: int) -> bytes:
    """MP3 is a tenth the size of raw sound, which matters on a phone over the tunnel."""
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="mp3") as out:
        stream = out.add_stream("libmp3lame", rate=MP3_RATE)
        stream.bit_rate = MP3_BITS_PER_SECOND
        stream.layout = "mono"
        pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
        source = av.AudioFrame.from_ndarray(pcm[None], format="s16", layout="mono")
        source.sample_rate = rate
        resampler = av.AudioResampler(format=stream.format.name, layout="mono", rate=MP3_RATE)
        fifo = av.AudioFifo()
        for frame in resampler.resample(source) + resampler.resample(None):
            frame.pts = None
            fifo.write(frame)
        pts = 0
        frame_size = stream.codec_context.frame_size
        while fifo.samples:
            frame = fifo.read(min(frame_size, fifo.samples))
            frame.pts, pts = pts, pts + frame.samples
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return buffer.getvalue()
