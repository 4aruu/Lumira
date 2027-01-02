"""services.transcription and POST /api/stt: Parakeet hears the visitor's recording."""

import asyncio
import io
import threading
import time
import wave

import av
import numpy as np
import pytest


def _tone(seconds: float, rate: int) -> np.ndarray:
    return np.sin(2 * np.pi * 440 * np.arange(int(seconds * rate)) / rate) * 0.5


def _wav(seconds: float = 1.0, rate: int = 44_100, channels: int = 2) -> bytes:
    samples = (_tone(seconds, rate) * 32767).astype("<i2").repeat(channels)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(channels)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(samples.tobytes())
    return buffer.getvalue()


def _phone_recording(container: str, codec: str, seconds: float = 1.0) -> bytes:
    """What Chrome (webm/opus) and Safari (mp4/aac) actually upload."""
    buffer = io.BytesIO()
    with av.open(buffer, "w", format=container) as out:
        stream = out.add_stream(codec, rate=48_000)
        stream.layout = "mono"
        pcm = (_tone(seconds, 48_000) * 32767).astype("<i2")
        source = av.AudioFrame.from_ndarray(pcm[None], format="s16", layout="mono")
        source.sample_rate = 48_000
        fifo = av.AudioFifo()
        resampler = av.AudioResampler(format=stream.format.name, layout="mono", rate=48_000)
        for frame in resampler.resample(source):
            frame.pts = None
            fifo.write(frame)
        pts = 0
        for frame in fifo.read_many(stream.codec_context.frame_size or 960):
            frame.pts, pts = pts, pts + frame.samples
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return buffer.getvalue()


class FakeRecognizer:
    """Stands in for sherpa_onnx.OfflineRecognizer."""

    def __init__(self, text=" Hello there. ", delay: float = 0.0):
        self.text, self.delay = text, delay
        self.heard: list[np.ndarray] = []
        self.busy = self.most_busy = 0
        self.lock = threading.Lock()

    def create_stream(self):
        recognizer = self

        class Stream:
            result = type("Result", (), {"text": recognizer.text})()

            def accept_waveform(self, rate, samples):
                assert rate == 16_000
                recognizer.heard.append(samples)

        return Stream()

    def decode_stream(self, _stream):
        with self.lock:
            self.busy += 1
            self.most_busy = max(self.most_busy, self.busy)
        time.sleep(self.delay)
        with self.lock:
            self.busy -= 1


@pytest.fixture
def recognizer(monkeypatch):
    from services import transcription

    fake = FakeRecognizer()
    monkeypatch.setattr(transcription, "_recognizer", fake)
    return fake


def _post(client, data: bytes):
    return client.post("/api/stt", files={"file": ("recording.webm", data)})


# --- decoding ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(_wav(), id="wav-stereo-44k"),
        pytest.param(_phone_recording("webm", "libopus"), id="chrome"),
        pytest.param(_phone_recording("mp4", "aac"), id="iphone"),
    ],
)
def test_recordings_become_one_second_of_16khz_mono(data):
    from services.transcription import decode_audio

    samples = decode_audio(data)
    assert samples.dtype == np.float32 and samples.ndim == 1
    assert len(samples) == pytest.approx(16_000, rel=0.1)
    loudest_hz = np.abs(np.fft.rfft(samples)).argmax() * 16_000 / len(samples)
    assert loudest_hz == pytest.approx(440, abs=5)


@pytest.mark.parametrize("data", [b"\0" * 5000, b"not audio", _wav()[:20]])
def test_junk_is_not_audio(data):
    from services.transcription import UndecodableAudio, decode_audio

    with pytest.raises(UndecodableAudio):
        decode_audio(data)


def test_a_video_with_no_sound_is_not_audio():
    from services.transcription import UndecodableAudio, decode_audio

    buffer = io.BytesIO()
    with av.open(buffer, "w", format="mp4") as out:
        stream = out.add_stream("mpeg4", rate=10)
        stream.width = stream.height = 64
        stream.pix_fmt = "yuv420p"
        frame = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), "uint8"), format="rgb24")
        out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    with pytest.raises(UndecodableAudio):
        decode_audio(buffer.getvalue())


def test_a_recording_over_a_minute_is_refused_before_it_fills_memory():
    from services.transcription import AudioTooLong, decode_audio

    decode_audio(_wav(59, rate=8_000, channels=1))
    with pytest.raises(AudioTooLong):
        decode_audio(_wav(62, rate=8_000, channels=1))


# --- route ------------------------------------------------------------------------------


def test_a_recording_is_transcribed(client, recognizer):
    response = _post(client, _wav())
    assert response.status_code == 200
    assert response.json() == {"text": "Hello there."}
    assert len(recognizer.heard) == 1


def test_junk_upload_is_422(client, recognizer):
    assert _post(client, b"not audio").status_code == 422


def test_long_recording_is_413(client, recognizer):
    response = _post(client, _wav(62, rate=8_000, channels=1))
    assert response.status_code == 413
    assert "60 seconds" in response.json()["detail"]


def test_not_loaded_is_503(client, monkeypatch):
    from services import transcription

    monkeypatch.setattr(transcription, "_recognizer", None)
    assert _post(client, _wav()).status_code == 503


def test_a_broken_transcription_is_an_error_not_silence(client, recognizer, monkeypatch):
    from fastapi.testclient import TestClient

    def _broken(_stream):
        raise RuntimeError("model crashed")

    monkeypatch.setattr(recognizer, "decode_stream", _broken)
    quiet = TestClient(client.app, raise_server_exceptions=False)
    assert _post(quiet, _wav()).status_code == 500


def test_the_visitors_words_are_never_logged_or_printed(client, recognizer, caplog, capsys):
    recognizer.text = "my secret question"
    with caplog.at_level("DEBUG"):
        _post(client, _wav())
    out = capsys.readouterr()
    logged = "".join(str(vars(record)) for record in caplog.records)
    assert "secret" not in logged + out.out + out.err


def test_nothing_is_written_to_disk(client, recognizer, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    before = set(tmp_path.rglob("*"))
    _post(client, _wav())
    assert {p for p in set(tmp_path.rglob("*")) - before if p.suffix in {".wav", ".webm"}} == set()


# --- one visitor never freezes the others -----------------------------------------------


def test_other_requests_carry_on_during_a_transcription(recognizer):
    from services import transcription

    recognizer.delay = 0.5

    async def _scenario() -> float:
        task = asyncio.create_task(transcription.transcribe(_wav()))
        started = time.perf_counter()
        await asyncio.sleep(0.05)
        waited = time.perf_counter() - started
        assert await task == "Hello there."
        return waited

    assert asyncio.run(_scenario()) < 0.3


def test_at_most_two_at_once_and_the_rest_wait_their_turn(recognizer):
    from services import transcription

    recognizer.delay = 0.1

    async def _scenario():
        return await asyncio.gather(*(transcription.transcribe(_wav(0.1)) for _ in range(5)))

    assert asyncio.run(_scenario()) == ["Hello there."] * 5
    assert recognizer.most_busy == 2


# --- loading ----------------------------------------------------------------------------


def test_a_missing_model_is_logged_and_leaves_typing_available(tmp_path, monkeypatch, caplog):
    from services import transcription

    monkeypatch.setattr(transcription, "_recognizer", None)
    transcription.load(tmp_path / "absent")  # must not stop the rest of Lumira from starting
    assert not transcription.is_loaded()
    assert "setup.ps1" in caplog.text


def test_check_fails_until_loaded(monkeypatch):
    from services import transcription

    monkeypatch.setattr(transcription, "_recognizer", None)
    with pytest.raises(RuntimeError, match="not loaded"):
        transcription.check()
    monkeypatch.setattr(transcription, "_recognizer", FakeRecognizer())
    transcription.check()


def test_startup_loads_parakeet_from_the_data_folder(monkeypatch, settings_env):
    from fastapi.testclient import TestClient

    import main
    from core.config import get_settings
    from get_models import PARAKEET

    monkeypatch.setenv("STT_ENABLED", "true")
    get_settings.cache_clear()
    loaded = []
    monkeypatch.setattr(main.transcription, "load", loaded.append)
    monkeypatch.setattr(main.answer_model, "load_answer_model", lambda: None)
    with TestClient(main.create_app(get_settings())):
        assert loaded == [settings_env / "data" / "models" / PARAKEET.name]
