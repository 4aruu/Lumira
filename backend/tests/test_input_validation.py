"""US5: public input is validated before any processing (boundary pairs: at limit, one over)."""

import pytest


@pytest.fixture
def stubs(monkeypatch):
    import analytics
    from routes import chat as chat_module
    from services import speech

    monkeypatch.setattr(chat_module, "ask_lumira", lambda *a, **k: iter(["ok"]))
    monkeypatch.setattr(chat_module, "_dataset_exists", lambda f: True)
    monkeypatch.setattr(chat_module, "_is_qr_active", lambda f: True)
    monkeypatch.setattr(analytics, "log_message", lambda *a, **k: None)
    monkeypatch.setattr(analytics, "start_session", lambda *a, **k: None)
    monkeypatch.setattr(analytics, "heartbeat_session", lambda *a, **k: None)

    async def fake_speak(text, _voice, _still_wanted):
        return text.encode()

    monkeypatch.setattr(speech, "is_loaded", lambda: True)
    monkeypatch.setattr(speech, "speak", fake_speak)


def _chat(client, **fields):
    body = {"message": "hi", "active_file": "P.pdf", **fields}
    return client.post("/api/chat", json=body)


# --- ChatRequest ---


@pytest.mark.parametrize(
    ("message", "status"),
    [("x" * 1000, 200), ("x" * 1001, 422), ("   ", 422), ("", 422), ("  " + "x" * 1000, 200)],
)
def test_chat_message_bounds(client, stubs, message, status):
    assert _chat(client, message=message).status_code == status


@pytest.mark.parametrize(("length", "status"), [(255, 200), (256, 422)])
def test_chat_active_file_bounds(client, stubs, length, status):
    assert _chat(client, active_file="a" * (length - 4) + ".pdf").status_code == status


@pytest.mark.parametrize(
    ("session_id", "status"),
    [("a" * 64, 200), ("s_1_ab-CD", 200), (None, 200), ("a" * 65, 422), ("bad id!", 422)],
)
def test_chat_session_id_pattern(client, stubs, session_id, status):
    assert _chat(client, session_id=session_id).status_code == status


# --- Session start / heartbeat ---


@pytest.mark.parametrize(
    ("session_id", "project", "status"),
    [
        ("s_1_abcdef", "P.pdf", 200),
        ("s_1_abcdef", "p" * 255, 200),
        ("s_1_abcdef", "p" * 256, 422),
        ("s_1_abcdef", "", 422),
        ("bad id!", "P.pdf", 422),
        ("a" * 65, "P.pdf", 422),
    ],
)
def test_session_start_fields(client, stubs, session_id, project, status):
    body = {"session_id": session_id, "project": project}
    assert client.post("/api/analytics/session/start", json=body).status_code == status


@pytest.mark.parametrize(
    ("session_id", "status"), [("s_1_abcdef", 200), ("bad id!", 422), ("", 422)]
)
def test_heartbeat_session_id(client, stubs, session_id, status):
    body = {"session_id": session_id, "project": "P.pdf"}
    assert client.post("/api/analytics/session/heartbeat", json=body).status_code == status


# --- GET /api/speak ---


@pytest.mark.parametrize(("text", "status"), [("x" * 1000, 200), ("x" * 1001, 422), ("   ", 422)])
def test_speak_text_bounds(client, stubs, text, status):
    assert client.get("/api/speak", params={"text": text}).status_code == status


def test_speak_text_is_stripped(client, stubs):
    assert client.get("/api/speak", params={"text": "  hi  "}).content == b"hi"


@pytest.mark.parametrize(("voice", "status"), [("deep", 200), ("ava", 422), ("DEEP", 422)])
def test_speak_voice_must_be_known(client, stubs, voice, status):
    response = client.get("/api/speak", params={"text": "hi", "voice": voice})
    assert response.status_code == status


# --- POST /api/stt ---


@pytest.fixture
def stt_loaded(monkeypatch):
    from services import transcription

    async def _heard(_data):
        return ""

    monkeypatch.setattr(transcription, "is_loaded", lambda: True)
    monkeypatch.setattr(transcription, "transcribe", _heard)


def test_stt_empty_upload_is_400(client, stt_loaded):
    response = client.post("/api/stt", files={"file": ("a.webm", b"")})
    assert response.status_code == 400


@pytest.mark.parametrize(("size", "status"), [(10 * 1024 * 1024, 200), (10 * 1024 * 1024 + 1, 413)])
def test_stt_audio_size_limit(client, stt_loaded, size, status):
    response = client.post("/api/stt", files={"file": ("a.webm", b"\0" * size)})
    assert response.status_code == status
