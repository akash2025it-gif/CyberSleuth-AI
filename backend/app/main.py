"""CyberSleuth AI FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings, validate_runtime_configuration
from app.db.session import get_session_factory
from app.services.auth_service import ensure_default_demo_officer
from app.services.job_worker import evidence_job_worker
from app.services.processing_service import recover_interrupted_jobs_on_startup


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    settings = get_settings()
    validate_runtime_configuration(settings)
    if settings.database_url:
        try:
            session_factory = get_session_factory(settings.database_url)
            with session_factory() as db:
                recover_interrupted_jobs_on_startup(db)
                ensure_default_demo_officer(db, settings)
        except Exception:
            # Startup recovery is best-effort when DB is unmigrated/unavailable in test mode.
            pass
    try:
        yield
    finally:
        evidence_job_worker.shutdown(wait=False)


def create_app() -> FastAPI:
    """Create and configure the local CyberSleuth AI FastAPI application."""
    settings = get_settings()
    validate_runtime_configuration(settings)
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Local offline cybercrime investigation & intelligence backend.",
        docs_url="/api/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=_lifespan,
    )

    @app.middleware("http")
    async def _security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        if settings.deployment_mode == "web":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Setup-Token"],
    )

    app.include_router(api_v1_router)
    return app


app = create_app()
