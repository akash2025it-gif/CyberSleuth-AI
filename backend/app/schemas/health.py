"""Pydantic response schemas for local system health and readiness."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Honest local runtime status returned by /api/v1/health."""

    service: str
    version: str
    status: Literal["ok", "degraded"]
    offline_mode: bool
    database_status: Literal["connected", "not_configured", "unreachable"]
    model_status: Literal["available", "not_installed"]
    active_model_filename: str
    timestamp_utc: datetime
