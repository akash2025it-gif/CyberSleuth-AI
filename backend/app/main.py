"""CyberSleuth AI FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.services.processing_service import recover_interrupted_jobs_on_startup


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.database_url:
        try:
            session_factory = get_session_factory(settings.database_url)
            with session_factory() as db:
                recover_interrupted_jobs_on_startup(db)
        except Exception:
            # Startup recovery is best-effort when DB is unmigrated/unavailable in test mode.
            pass
    yield


def create_app() -> FastAPI:
    """Create and configure the local CyberSleuth AI FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Local offline cybercrime investigation & intelligence backend.",
        docs_url="/api/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(api_v1_router)
    return app


app = create_app()
