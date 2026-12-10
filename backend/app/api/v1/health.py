"""Health check endpoint reporting real local PostgreSQL and model file state."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from app.ai.local_llm import inspect_local_model_status
from app.core.config import get_settings
from app.db.session import check_database_connection
from app.schemas.health import HealthResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Return local database, offline mode, and validated model availability."""
    settings = get_settings()
    db_ok, db_status = check_database_connection(settings.database_url)
    ms = inspect_local_model_status(settings, include_discovered=False)
    model_status = (
        "available"
        if (ms.model_file_present and ms.active_model_valid_gguf and ms.hash_verified)
        else "not_installed"
    )

    return HealthResponse(
        service=settings.app_name,
        version="0.1.0",
        status="ok" if db_ok else "degraded",
        offline_mode=ms.offline_only,
        database_status=db_status,  # type: ignore[arg-type]
        model_status=model_status,
        active_model_filename=ms.active_model_filename,
        timestamp_utc=datetime.now(timezone.utc),
    )
