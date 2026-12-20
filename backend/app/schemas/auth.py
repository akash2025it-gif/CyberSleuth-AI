"""Pydantic schemas for authentication, initial setup, and session lifecycle."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.rbac import UserRole


class SetupStatusResponse(BaseModel):
    """Reports whether initial administrator provisioning is required."""

    requires_initial_setup: bool
    database_status: Literal["connected", "not_configured", "unreachable"]
    offline_mode: bool


class BootstrapAdminRequest(BaseModel):
    """Initial Administrator creation payload (only accepted when zero users exist)."""

    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=128)
    password: str = Field(..., min_length=10, max_length=128)
    badge_number: str | None = Field(default=None, max_length=48)
    rank_title: str | None = Field(default=None, max_length=64)
    setup_token: str | None = Field(default=None, max_length=256)


class LoginRequest(BaseModel):
    """Username and password credentials."""

    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class UnlockRequest(BaseModel):
    """Password re-verification to unlock an inactive workstation session."""

    password: str = Field(..., min_length=1, max_length=128)


class UserSummary(BaseModel):
    """Public user representation (never exposes password hashes)."""

    id: uuid.UUID
    username: str
    full_name: str
    badge_number: str | None
    rank_title: str | None
    role: UserRole
    permissions: list[str]
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class SessionSummary(BaseModel):
    """Active session metadata including server-enforced inactivity lock state."""

    session_id: uuid.UUID
    is_locked: bool
    inactivity_timeout_minutes: int
    last_activity_at: datetime
    expires_at: datetime


class AuthResponse(BaseModel):
    """Authenticated login response with Bearer token and session context."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserSummary
    session: SessionSummary


class SessionStateResponse(BaseModel):
    """Current authenticated user and session status."""

    user: UserSummary
    session: SessionSummary
