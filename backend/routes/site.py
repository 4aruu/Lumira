"""What the dashboard needs to know about how visitors reach Lumira."""

from fastapi import APIRouter, Depends

from core.config import get_settings
from core.security import require_exhibitor

router = APIRouter()


@router.get("/api/site", dependencies=[Depends(require_exhibitor)])
def site() -> dict[str, str | None]:
    """The address visitors' QR codes point at, or None to use the dashboard's own."""
    return {"visitor_url": get_settings().public_url}
