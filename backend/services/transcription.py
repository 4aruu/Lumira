"""Turns a visitor's recording into text with Parakeet, on this computer."""

import asyncio
import io
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import av
import numpy as np

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16_000
MAX_SECONDS = 60

# Loaded by load() at startup, never at import time, so tests and tooling stay light.
_recognizer = None

# Two recordings at once; more wait their turn. Off the event loop, so a transcription never
# holds up anyone else's request.
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="transcribe")


class UndecodableAudio(Exception):
    """The upload is not a sound recording."""


class AudioTooLong(Exception):
    """The recording is longer than MAX_SECONDS."""


def load(model_dir: Path) -> None:
    """Load Parakeet. On failure speech recognition stays off (503); typing still works."""
    global _recognizer
    try:
        files = {
            part: model_dir / f"{part}.int8.onnx" for part in ("encoder", "decoder", "joiner")
        } | {"tokens": model_dir / "tokens.txt"}
        # sherpa-onnx can end the whole process on a missing file, so check first.
        for path in files.values():
            if not path.is_file():
                raise FileNotFoundError(f"{path} is missing; run scripts\\setup.ps1")

        from sherpa_onnx import OfflineRecognizer

        _recognizer = OfflineRecognizer.from_transducer(
            **{part: str(path) for part, path in files.items()},
            num_threads=4,
            model_type="nemo_transducer",
        )
        _hear(np.zeros(SAMPLE_RATE, np.float32))  # the first run is slower; have it now
        logger.info("speech recognition ready")
    except Exception:
        _recognizer = None
        logger.exception("speech recognition failed to load; /api/stt will return 503")


def is_loaded() -> bool:
    return _recognizer is not None


def check() -> None:
    if not is_loaded():
        raise RuntimeError("speech recognition is not loaded")


async def transcribe(data: bytes) -> str:
    return await asyncio.get_running_loop().run_in_executor(_pool, _transcribe, data)


def _transcribe(data: bytes) -> str:
    started = time.perf_counter()
    samples = decode_audio(data)
    text = _hear(samples)
    # How long, never what was said.
    logger.info(
        "transcribed",
        extra={
            "fields": {
                "audio_seconds": round(len(samples) / SAMPLE_RATE, 1),
                "ms": round((time.perf_counter() - started) * 1000),
            }
        },
    )
    return text


def _hear(samples: np.ndarray) -> str:
    stream = _recognizer.create_stream()
    stream.accept_waveform(SAMPLE_RATE, samples)
    _recognizer.decode_stream(stream)
    return stream.result.text.strip()


def decode_audio(data: bytes) -> np.ndarray:
    """Any recording a browser makes (webm, mp4, wav...) as 16 kHz mono samples."""
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
    parts: list[np.ndarray] = []
    length = 0

    def _keep(frames: list[av.AudioFrame]) -> None:
        nonlocal length
        for frame in frames:
            parts.append(frame.to_ndarray().ravel())
            length += frame.samples
        if length > MAX_SECONDS * SAMPLE_RATE:
            raise AudioTooLong

    try:
        with av.open(io.BytesIO(data)) as container:
            if not container.streams.audio:
                raise UndecodableAudio("no sound in the upload")
            for frame in container.decode(audio=0):
                frame.pts = None  # browsers leave gaps in the timestamps
                _keep(resampler.resample(frame))
            _keep(resampler.resample(None))
    except av.error.FFmpegError as exc:
        raise UndecodableAudio(str(exc)) from exc
    if not parts:
        raise UndecodableAudio("no sound in the upload")
    return np.concatenate(parts)
