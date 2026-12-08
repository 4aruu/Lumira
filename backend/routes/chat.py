import os
import shutil
import random
from typing import Annotated, Literal

from pydantic import StringConstraints

from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException, Depends, Query, Request
from fastapi.responses import StreamingResponse

from core.ratelimit import ip_limit, session_limit
from core.security import optional_exhibitor
from models.schemas import MAX_TEXT_LENGTH, ChatRequest
from services import stt_service
from services.tts_service import VOICE_MAP, speak as tts_speak
from bot import ask_lumira
from routes.files import _is_qr_active
import analytics

router = APIRouter()

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # FR-014; the body cap adds 1 MB for multipart overhead

# --- Public input rules for GET /api/speak (data-model.md) ---
SpeakText = Annotated[
    str,
    Query(),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH),
]
VoiceName = Literal[tuple(VOICE_MAP)]  # an unknown voice is a 422, not a silent fallback

# --- Helpers ---
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _dataset_exists(filename: str) -> bool:
    """Check if a dataset file exists on disk."""
    if not filename:
        return True  # No filter = global chat, always allowed
    return os.path.isfile(os.path.join(_BASE_DIR, "Dataset", filename))


@router.post("/api/stt")
@ip_limit("rate_limit_stt_ip")
@session_limit("rate_limit_stt_session")
async def speech_to_text(request: Request, file: UploadFile = File(...)):
    if not file.size:
        raise HTTPException(400, "Audio file is empty.")
    if file.size > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio file is too large (max 10 MB).")
    stt_model = stt_service.stt_model  # read at request time: loaded at app startup
    if not stt_model: raise HTTPException(503, "STT Offline")

    async with stt_service.inference_lock:
        # Preserve original file extension for correct FFmpeg/Whisper decoding
        # iOS sends .mp4, Chrome sends .webm, fallback to .wav
        original_name = file.filename or "audio.wav"
        ext = original_name.rsplit(".", 1)[-1] if "." in original_name else "wav"
        temp_path = f"temp_{random.randint(1000, 9999)}.{ext}"
        try:
            with open(temp_path, "wb") as b:
                shutil.copyfileobj(file.file, b)

            # DEBUG
            print(f"🎤 Audio ({ext}): {os.path.getsize(temp_path)} bytes")

            # --- ACCURACY SETTINGS ---
            segments, _ = stt_model.transcribe(
                temp_path,
                vad_filter=False,  # Don't cut off quiet speech
                beam_size=5,  # Look for 5 possibilities (Smarter)
                initial_prompt="This is a user asking a technical question about a software project or exhibition."
                # Context Clue
            )

            text = " ".join([s.text for s in segments]).strip()
            print(f"📝 Transcribed: {text}")
            return {"text": text}
        except Exception as e:
            print(f"STT Error: {e}")
            return {"text": ""}
        finally:
            if os.path.exists(temp_path): os.remove(temp_path)


@router.get("/api/speak")
@ip_limit("rate_limit_speak_ip")
@session_limit("rate_limit_speak_session")
async def speak(request: Request, text: SpeakText, voice: VoiceName | None = None):
    return await tts_speak(text, voice)


@router.post("/api/chat")
@ip_limit("rate_limit_chat_ip")
@session_limit("rate_limit_chat_session")
async def chat_endpoint(
    request: Request,
    body: ChatRequest,
    background_tasks: BackgroundTasks,
    exhibitor: str | None = Depends(optional_exhibitor),
):
    # --- All-projects chat is for signed-in exhibitors only (an invalid token = visitor) ---
    if not body.active_file and exhibitor is None:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})

    # --- Validate dataset still exists ---
    if body.active_file and not _dataset_exists(body.active_file):
        raise HTTPException(
            404,
            f"Dataset \"{body.active_file}\" no longer exists. It may have been deleted."
        )

    # --- Check QR is active (exhibitor hasn't disabled it); exhibitors may test any state ---
    if body.active_file and exhibitor is None and not _is_qr_active(body.active_file):
        raise HTTPException(
            403,
            "This project's QR has been deactivated by the exhibitor. The bot is currently offline for this project."
        )

    # Log user message in background (non-blocking)
    if body.active_file:
        background_tasks.add_task(analytics.log_message, body.session_id, body.active_file, "user")
        background_tasks.add_task(analytics.log_message, body.session_id, body.active_file, "ai")
    return StreamingResponse(
        ask_lumira(body.message, body.active_file, session_id=body.session_id),
        media_type="text/plain"
    )
