from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from core.readiness import ReadinessRegistry, get_registry

router = APIRouter()


@router.get("/api/health")
def read_health() -> dict[str, str]:
    return {"status": "Lumira Backend Online"}


@router.get("/api/ready")
def read_ready(registry: ReadinessRegistry = Depends(get_registry)) -> JSONResponse:  # noqa: B008
    checks = registry.run()
    ready = all(result["ok"] for result in checks.values())
    return JSONResponse({"ready": ready, "checks": checks}, status_code=200 if ready else 503)
