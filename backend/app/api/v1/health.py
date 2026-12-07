"""Health check endpoint reporting real local PostgreSQL and model file state."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.session import check_database_connection
from app.schemas.health import HealthResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Return local database, offline mode, and model weight availability."""
    settings = get_settings()
    db_ok, db_status = check_database_connection(settings.database_url)
    model_path = settings.local_models_dir / settings.active_model_filename
    model_status = "available" if model_path.is_file() else "not_installed"

    return HealthResponse(
        service=settings.app_name,
        version="0.1.0",
        status="ok" if db_ok else "degraded",
        offline_mode=settings.local_ai_offline_only,
        database_status=db_status,  # type: ignore[arg-type]
        model_status=model_status,
        active_model_filename=settings.active_model_filename,
        timestamp_utc=datetime.now(timezone.utc),
    )
