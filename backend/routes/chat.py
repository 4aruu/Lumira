import os
from typing import Annotated, Literal

from pydantic import StringConstraints

from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException, Depends, Query, Request
from fastapi.responses import Response, StreamingResponse

from core.ratelimit import ip_limit, session_limit
from core.security import optional_exhibitor
from models.schemas import MAX_TEXT_LENGTH, ChatRequest, ProjectName
from rag import agent
from services import personality, speech, transcription
from services.speech_text import for_speech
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
VoiceName = Literal[tuple(speech.VOICES)]  # an unknown voice is a 422, not a silent fallback

# --- Helpers ---
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _dataset_exists(filename: str) -> bool:
    """Check if a dataset file exists on disk."""
    if not filename:
        return True  # No filter = global chat, always allowed
    return os.path.isfile(os.path.join(_BASE_DIR, "Dataset", filename))


def _may_answer_from(exhibitor: str | None):
    """Which projects a question may be routed to (FR-010): ones that exist, and for a visitor
    only those whose QR is active, the same rule as _check_access."""

    def allowed(project: str) -> bool:
        return bool(project) and _dataset_exists(project) and (
            exhibitor is not None or _is_qr_active(project)
        )

    return allowed


def _check_access(project: str, exhibitor: str | None) -> None:
    """Visitors may use a project only while its QR is active; exhibitors may test any state."""
    if not _dataset_exists(project):
        raise HTTPException(
            404,
            f"Dataset \"{project}\" no longer exists. It may have been deleted."
        )
    if exhibitor is None and not _is_qr_active(project):
        raise HTTPException(
            403,
            "This project's QR has been deactivated by the exhibitor. The bot is currently offline for this project."
        )


@router.post("/api/stt")
@ip_limit("rate_limit_stt_ip")
@session_limit("rate_limit_stt_session")
async def speech_to_text(request: Request, file: UploadFile = File(...)):
    if not file.size:
        raise HTTPException(400, "Audio file is empty.")
    if file.size > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio file is too large (max 10 MB).")
    if not transcription.is_loaded():
        raise HTTPException(503, "Speech recognition is not available.")
    try:
        text = await transcription.transcribe(await file.read())
    except transcription.UndecodableAudio as exc:
        raise HTTPException(422, "That recording could not be read.") from exc
    except transcription.AudioTooLong as exc:
        raise HTTPException(
            413, f"That recording is too long (max {transcription.MAX_SECONDS} seconds)."
        ) from exc
    return {"text": text}


@router.get("/api/speak")
@ip_limit("rate_limit_speak_ip")
@session_limit("rate_limit_speak_session")
async def speak(request: Request, text: SpeakText, voice: VoiceName | None = None):
    if not speech.is_loaded():
        raise HTTPException(503, "Lumira's voice is not available.")
    spoken = for_speech(text)
    if not spoken:
        return Response(status_code=204)

    async def _still_wanted() -> bool:
        return not await request.is_disconnected()

    mp3 = await speech.speak(spoken, voice or speech.DEFAULT_VOICE, _still_wanted)
    if mp3 is None:
        return Response(status_code=204)  # the visitor pressed Stop or asked something else
    return Response(mp3, media_type="audio/mpeg")


@router.get("/api/suggestions")
@ip_limit("rate_limit_exists_ip")
def suggestions(
    request: Request,
    project: Annotated[ProjectName, Query()],
    exhibitor: str | None = Depends(optional_exhibitor),
):
    """Questions to tap, all covered by the project's PDF."""
    _check_access(project, exhibitor)
    topics = personality.topics_in(agent.text_of(project))
    return {"questions": [topic.question for topic in topics]}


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

    if body.active_file:
        _check_access(body.active_file, exhibitor)

    # Log user message in background (non-blocking)
    if body.active_file:
        background_tasks.add_task(analytics.log_message, body.session_id, body.active_file, "user")
        background_tasks.add_task(analytics.log_message, body.session_id, body.active_file, "ai")
    return StreamingResponse(
        ask_lumira(
            body.message,
            body.active_file,
            session_id=body.session_id,
            allowed=_may_answer_from(exhibitor),
        ),
        media_type="text/plain"
    )
