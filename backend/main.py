"""Lumira backend entry point: `uvicorn main:app` (run from backend/)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded

from core.bodylimit import BodyLimitMiddleware
from core.config import Settings, ensure_data_dirs, get_settings
from core.logging import configure_logging
from core.middleware import RequestIdMiddleware
from core.ratelimit import limiter, rate_limit_exceeded_handler
from core.readiness import database_check, registry
from get_models import PARAKEET, SUPERTONIC
from rag import index as rag_index
from rag import slots as rag_slots
from rag import store as rag_store
from routes import files as files_routes
from routes.analytics_routes import router as analytics_router
from routes.auth_routes import router as auth_router
from routes.chat import router as chat_router
from routes.files import router as files_router
from routes.health import router as health_router
from routes.site import router as site_router
from services import answer_model, speech, transcription

logger = logging.getLogger(__name__)

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def create_app(settings: Settings) -> FastAPI:
    ensure_data_dirs(settings)
    configure_logging(settings.log_level, settings.log_dir)
    rag_slots.configure(settings.rag_parallel, settings.rag_max_waiting)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Models load before the first request, so the first visitor doesn't wait for them.
        if settings.stt_enabled:
            transcription.load(settings.data_dir / "models" / PARAKEET.name)
        speech.load(settings.data_dir / "models" / SUPERTONIC.name)
        answer_model.load_answer_model()
        try:
            rag_store.load_embedder()
        except Exception:  # Lumira still starts; /api/ready reports search_index as not ok
            logger.exception("embedding model failed to load")
        rag_index.sync_in_background(Path(files_routes._get_upload_dir()))
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
    # Innermost of the three: a 413 still passes through CORS (readable by the browser)
    # and RequestIdMiddleware (carries a request id).
    app.add_middleware(BodyLimitMiddleware, max_upload_mb=settings.max_upload_mb)
    # Wrapped by RequestIdMiddleware: every response, including preflights, gets a request id.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestIdMiddleware)

    registry.register("database", database_check)
    registry.register("answer_model", answer_model.answer_model_check)
    registry.register("speech", speech.check)
    registry.register("search_index", rag_index.check)
    if settings.stt_enabled:
        registry.register("transcription", transcription.check)

    app.include_router(health_router)
    app.include_router(chat_router)
    app.include_router(files_router)
    app.include_router(analytics_router)
    app.include_router(auth_router)
    app.include_router(site_router)

    if FRONTEND_DIST.is_dir():
        logger.info("serving frontend build", extra={"fields": {"path": str(FRONTEND_DIST)}})
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="static")
    else:
        logger.info(
            "frontend build not found; API only", extra={"fields": {"path": str(FRONTEND_DIST)}}
        )

    return app


app = create_app(get_settings())

if __name__ == "__main__":
    # The booth serves visitors on the local network, so bind all interfaces.
    # log_config=None keeps the JSON logging set up by create_app.
    # proxy headers are trusted only from the local tunnel client (research R6).
    uvicorn.run(
        app,
        host="0.0.0.0",  # noqa: S104
        port=8000,
        log_config=None,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )
