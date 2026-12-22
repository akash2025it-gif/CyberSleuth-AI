"""Pydantic schemas for IO Command Centre and Administrator Dashboard."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.rbac import UserRole


class SystemReadiness(BaseModel):
    """Real local workstation infrastructure state."""

    offline_mode: bool
    database_status: Literal["connected", "not_configured", "unreachable"]
    model_status: Literal["available", "not_installed"]
    active_model_filename: str
    inactivity_timeout_minutes: int


class CaseBrief(BaseModel):
    """Real case summary row for IO Command Centre."""

    id: uuid.UUID
    crime_number: str
    title: str
    police_station: str
    district: str
    incident_date: date
    status: str
    evidence_folder_assigned: bool
    updated_at: datetime


class ActivityBrief(BaseModel):
    """Real recent case activity item."""

    id: uuid.UUID
    case_id: uuid.UUID
    action_type: str
    summary: str
    created_at: datetime


class PendingEvidenceItem(BaseModel):
    """Evidence file awaiting IO confirmation or carrying a processing warning."""

    id: uuid.UUID
    case_id: uuid.UUID
    original_filename: str
    detected_category: str
    processing_status: str
    error_message: str | None


class IOCommandCentreResponse(BaseModel):
    """Authoritative data backing the Investigating Officer Command Centre."""

    active_investigations_count: int
    total_cases_count: int
    pending_evidence_reviews_count: int
    processing_warnings_count: int
    recent_reports_count: int
    total_evidence_items_count: int = 0
    resolved_cases_count: int = 0
    entities_identified_count: int = 0
    pending_verifications_count: int = 0
    recent_cases: list[CaseBrief]
    pending_evidence_items: list[PendingEvidenceItem]
    recent_activities: list[ActivityBrief]
    system_readiness: SystemReadiness


class AdminUserCreateRequest(BaseModel):
    """Administrator user provisioning payload."""

    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=128)
    password: str = Field(..., min_length=10, max_length=128)
    role: UserRole
    badge_number: str | None = Field(default=None, max_length=48)
    rank_title: str | None = Field(default=None, max_length=64)


class AdminUserStatusUpdate(BaseModel):
    """Activate or deactivate user account."""

    is_active: bool


class AdminUserRow(BaseModel):
    """User directory entry for Administrator Console."""

    id: uuid.UUID
    username: str
    full_name: str
    badge_number: str | None
    rank_title: str | None
    role: UserRole
    is_active: bool
    failed_login_attempts: int
    last_login_at: datetime | None
    created_at: datetime


class AuditLogEntryRow(BaseModel):
    """Read-only view of an append-only audit log record."""

    id: uuid.UUID
    sequence_no: int
    actor_username: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: str | None
    case_id: uuid.UUID | None = None
    outcome: str
    prev_entry_hash: str | None = None
    entry_hash: str
    created_at: datetime


class AuditChainVerificationResponse(BaseModel):
    """Result of full SHA-256 hash-chain verification over audit_logs."""

    total_entries: int
    chain_valid: bool
    broken_sequence_no: int | None = None
    reason: str
    verified_at: datetime


class AuditExportRequest(BaseModel):
    export_format: Literal["csv", "json"] = "json"
    action: str | None = Field(default=None, max_length=96)
    actor_username: str | None = Field(default=None, max_length=64)
    outcome: str | None = Field(default=None, max_length=32)
    case_id: uuid.UUID | None = None
    from_date: datetime | None = None
    to_date: datetime | None = None


class AuditExportResponse(BaseModel):
    filename: str
    export_format: Literal["csv", "json"]
    record_count: int
    export_sha256: str
    chain_verified: bool
    content: str


class AdminDashboardResponse(BaseModel):
    """Authoritative data backing the Administrator Dashboard."""

    total_users_count: int
    active_officers_count: int
    active_admins_count: int
    inactive_users_count: int
    audit_events_count: int
    system_settings_count: int
    recent_users: list[AdminUserRow]
    recent_audit_logs: list[AuditLogEntryRow]
    system_readiness: SystemReadiness
