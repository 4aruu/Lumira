"""services.speech and GET /api/speak: Supertonic speaks on this computer."""

import asyncio
import io
import threading
import time

import av
import numpy as np
import pytest

RATE = 44_100


class FakeVoice:
    """Stands in for sherpa_onnx.OfflineTts: 1 s of tone with silence on both ends."""

    def __init__(self, lead=0.5, tail=0.5, delay=0.0):
        self.said: list[tuple[str, int]] = []
        tone = np.sin(2 * np.pi * 440 * np.arange(RATE) / RATE) * 0.5
        self.samples = np.concatenate(
            [np.zeros(int(lead * RATE)), tone, np.zeros(int(tail * RATE))]
        ).astype(np.float32)
        self.delay, self.busy, self.most_busy = delay, 0, 0
        self.lock = threading.Lock()

    def generate(self, text, config):
        with self.lock:
            self.busy += 1
            self.most_busy = max(self.most_busy, self.busy)
        time.sleep(self.delay)
        with self.lock:
            self.busy -= 1
        self.said.append((text, config.sid))
        self.config = config
        return type("Audio", (), {"samples": self.samples, "sample_rate": RATE})()


@pytest.fixture
def voice(monkeypatch):
    from services import speech

    fake = FakeVoice()
    monkeypatch.setattr(speech, "_tts", fake)
    monkeypatch.setattr(speech, "_slots", asyncio.Semaphore(speech.AT_ONCE))
    return fake


def _seconds(mp3: bytes) -> float:
    with av.open(io.BytesIO(mp3)) as file:
        return sum(frame.samples / frame.sample_rate for frame in file.decode(audio=0))


def _quiet_seconds_at_end(mp3: bytes) -> float:
    with av.open(io.BytesIO(mp3)) as file:
        frames = list(file.decode(audio=0))
    sound = np.concatenate([frame.to_ndarray().reshape(-1) for frame in frames])
    return (len(sound) - 1 - np.flatnonzero(np.abs(sound) > 0.05)[-1]) / frames[0].sample_rate


# --- route ------------------------------------------------------------------------------


def test_text_is_spoken_as_a_small_mp3(client, voice):
    response = client.get("/api/speak", params={"text": "Hello there."})
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert len(response.content) < 20_000  # phones fetch this over the tunnel
    with av.open(io.BytesIO(response.content)) as file:
        assert file.format.name == "mp3"


def test_silence_around_the_words_is_trimmed(client, voice):
    audio = client.get("/api/speak", params={"text": "Hello there."}).content
    assert 0.95 < _seconds(audio) < 1.5  # 1 s of tone; 2 s before trimming


def test_a_sentence_ends_with_a_pause_even_if_the_voice_left_none(client, monkeypatch, voice):
    """The browser plays sentences back to back, so the gap has to be in the sound itself."""
    monkeypatch.setattr(voice, "samples", FakeVoice(lead=0.0, tail=0.0).samples)
    audio = client.get("/api/speak", params={"text": "Hello there."}).content
    assert _quiet_seconds_at_end(audio) >= 0.14


def test_the_voice_is_set_for_smooth_unhurried_speech(client, voice):
    client.get("/api/speak", params={"text": "Hello there."})
    assert voice.config.num_steps == 8  # 5 sounded robotic
    assert voice.config.speed == pytest.approx(1.05)  # 1.15 sounded rushed


def test_numbers_are_said_as_words(client, voice):
    client.get("/api/speak", params={"text": "It is 95% accurate."})
    assert voice.said[0][0] == "It is ninety-five percent accurate."


def test_nothing_to_say_is_204(client, voice):
    response = client.get("/api/speak", params={"text": "..."})
    assert response.status_code == 204
    assert voice.said == []


def test_each_voice_is_a_different_speaker(client, voice):
    from services.speech import DEFAULT_VOICE, VOICES

    client.get("/api/speak", params={"text": "Hi."})
    for name in VOICES:
        assert client.get("/api/speak", params={"text": "Hi.", "voice": name}).status_code == 200
    speakers = [sid for _, sid in voice.said]
    assert speakers[0] == VOICES[DEFAULT_VOICE] == 2  # the voice the exhibitor chose
    assert len(set(speakers)) == len(VOICES) == 2


def test_not_loaded_is_503(client, monkeypatch):
    from services import speech

    monkeypatch.setattr(speech, "_tts", None)
    assert client.get("/api/speak", params={"text": "Hi."}).status_code == 503


def test_a_broken_voice_hides_the_details(client, voice, monkeypatch):
    from fastapi.testclient import TestClient

    def _broken(*_args):
        raise RuntimeError("secret path")

    monkeypatch.setattr(voice, "generate", _broken)
    quiet = TestClient(client.app, raise_server_exceptions=False)
    response = quiet.get("/api/speak", params={"text": "Hi."})
    assert response.status_code == 500
    assert "secret path" not in response.text


def test_the_spoken_words_are_never_logged(client, voice, caplog):
    with caplog.at_level("DEBUG", logger="services"):
        client.get("/api/speak", params={"text": "my secret answer"})
    logged = "".join(str(vars(r)) for r in caplog.records if r.name.startswith("services"))
    assert "secret" not in logged


# --- sharing the laptop between visitors ------------------------------------------------


async def _wanted() -> bool:
    return True


def test_other_requests_carry_on_while_speaking(voice):
    from services import speech

    voice.delay = 0.5

    async def _scenario() -> float:
        task = asyncio.create_task(speech.speak("Hi.", "bright", _wanted))
        started = time.perf_counter()
        await asyncio.sleep(0.05)
        waited = time.perf_counter() - started
        await task
        return waited

    assert asyncio.run(_scenario()) < 0.3


def test_at_most_two_sentences_are_made_at_once(voice):
    from services import speech

    voice.delay = 0.1

    async def _scenario():
        await asyncio.gather(*(speech.speak(f"Hi {i}.", "bright", _wanted) for i in range(5)))

    asyncio.run(_scenario())
    assert len(voice.said) == 5
    assert voice.most_busy == speech.AT_ONCE == 2


def test_a_sentence_nobody_is_waiting_for_is_skipped(voice):
    """Pressing Stop, or asking something new, must not delay the next answer."""
    from services import speech

    async def _gone() -> bool:
        return False

    async def _scenario():
        return await speech.speak("Old answer.", "bright", _gone)

    assert asyncio.run(_scenario()) is None
    assert voice.said == []


# --- loading ----------------------------------------------------------------------------


def test_a_missing_voice_is_logged_and_lumira_still_starts(tmp_path, monkeypatch, caplog):
    from services import speech

    monkeypatch.setattr(speech, "_tts", None)
    speech.load(tmp_path / "absent")
    assert not speech.is_loaded()
    assert "setup.ps1" in caplog.text


def test_check_fails_until_loaded(monkeypatch):
    from services import speech

    monkeypatch.setattr(speech, "_tts", None)
    with pytest.raises(RuntimeError, match="not loaded"):
        speech.check()
    monkeypatch.setattr(speech, "_tts", FakeVoice())
    speech.check()


def test_startup_loads_the_voice_and_ready_reports_it(app, monkeypatch, settings_env):
    from fastapi.testclient import TestClient

    import main
    from get_models import SUPERTONIC

    loaded = []
    monkeypatch.setattr(main.speech, "load", loaded.append)
    monkeypatch.setattr(main.answer_model, "load_answer_model", lambda: None)
    with TestClient(app) as client:
        assert loaded == [settings_env / "data" / "models" / SUPERTONIC.name]
        assert client.get("/api/ready").json()["checks"]["speech"]["ok"] is False


def test_the_browser_knows_the_same_voices():
    import re
    from pathlib import Path

    from services.speech import DEFAULT_VOICE, VOICES

    hook = Path(__file__).resolve().parents[2] / "frontend" / "src" / "hooks" / "useAudio.js"
    listed = re.search(r"const VOICES = \[(.*?)\]", hook.read_text("utf-8")).group(1)
    names = re.findall(r"'([^']+)'", listed)
    assert set(names) == set(VOICES)
    assert names[0] == DEFAULT_VOICE
