import os

from fastapi import APIRouter, Depends, Request

from core.ratelimit import ip_limit, session_limit
from core.security import require_exhibitor

from models.schemas import SessionStartRequest, SessionHeartbeatRequest
import analytics
from routes.files import project_qr_state

router = APIRouter()

# Dataset directory path
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DATASET_DIR = os.path.join(_BASE_DIR, "Dataset")


@router.post("/api/analytics/session/start")
@session_limit("rate_limit_visit_session")
@ip_limit("rate_limit_visit_ip")
def analytics_session_start(request: Request, body: SessionStartRequest):
    analytics.start_session(body.session_id, body.project)
    return {"status": "ok"}


@router.post("/api/analytics/session/heartbeat")
@session_limit("rate_limit_visit_session")
@ip_limit("rate_limit_visit_ip")
def analytics_session_heartbeat(request: Request, body: SessionHeartbeatRequest):
    analytics.heartbeat_session(body.session_id)
    # US6: the page ends its session when this is anything but "active".
    return {"status": "ok", "qr_state": project_qr_state(body.project)}


@router.get("/api/analytics", dependencies=[Depends(require_exhibitor)])
def analytics_all():
    # Get all dataset filenames so new files with 0 activity are included
    dataset_files = []
    try:
        if os.path.isdir(_DATASET_DIR):
            dataset_files = [
                f for f in os.listdir(_DATASET_DIR)
                if os.path.isfile(os.path.join(_DATASET_DIR, f))
            ]
    except OSError:
        pass
    return analytics.get_all_analytics(dataset_files=dataset_files)


# NOTE: /clear must be declared BEFORE /{project} so the exact path takes priority
@router.delete("/api/analytics/clear", dependencies=[Depends(require_exhibitor)])
def analytics_clear():
    """Wipe ALL analytics data — hard reset to zero."""
    analytics.clear_all_analytics()
    # Return fresh (all-zero) stats
    dataset_files = []
    try:
        if os.path.isdir(_DATASET_DIR):
            dataset_files = [
                f for f in os.listdir(_DATASET_DIR)
                if os.path.isfile(os.path.join(_DATASET_DIR, f))
            ]
    except OSError:
        pass
    return analytics.get_all_analytics(dataset_files=dataset_files)


@router.get("/api/analytics/{project}", dependencies=[Depends(require_exhibitor)])
def analytics_project(project: str):
    return analytics.get_project_analytics(project)
