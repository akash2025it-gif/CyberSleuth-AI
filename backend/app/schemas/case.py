"""Pydantic schemas for Milestone 3 Case Management and Evidence Folder Intake."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.case import CaseStatus


class CaseCreateRequest(BaseModel):
    """Create an isolated cybercrime investigation case."""

    crime_number: str = Field(..., min_length=3, max_length=64)
    incident_date: date
    police_station: str = Field(..., min_length=2, max_length=128)
    district: str = Field(..., min_length=2, max_length=128)
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=5000)


class CaseUpdateRequest(BaseModel):
    """Update permitted descriptive metadata for an assigned case."""

    incident_date: date | None = None
    police_station: str | None = Field(default=None, min_length=2, max_length=128)
    district: str | None = Field(default=None, min_length=2, max_length=128)
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=5000)


class CaseStatusUpdateRequest(BaseModel):
    """Transition case status (including reopen with mandatory reason)."""

    status: CaseStatus
    reason: str = Field(..., min_length=3, max_length=500)


class FolderPathRequest(BaseModel):
    """Local evidence folder path chosen manually by the Investigating Officer."""

    folder_path: str = Field(..., min_length=2, max_length=1024)
    confirm_reassign: bool = False


class FolderValidationResponse(BaseModel):
    """Read-only folder validation result prior to assignment."""

    is_valid: bool
    normalized_path: str
    file_count: int
    reason: str | None = None


class CaseActivityItem(BaseModel):
    """Chronological activity record for a single case."""

    id: uuid.UUID
    case_id: uuid.UUID
    actor_id: uuid.UUID
    action_type: str
    summary: str
    details_json: dict | None = None
    created_at: datetime


class CaseDetailResponse(BaseModel):
    """Full isolated case details with activity history."""

    id: uuid.UUID
    crime_number: str
    incident_date: date
    police_station: str
    district: str
    title: str
    description: str
    status: str
    assigned_officer_id: uuid.UUID
    evidence_folder_path: str | None
    reopened_count: int
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    activities: list[CaseActivityItem]


class CaseListItem(BaseModel):
    """Summary row for Case Management listing."""

    id: uuid.UUID
    crime_number: str
    incident_date: date
    police_station: str
    district: str
    title: str
    description: str
    status: str
    evidence_folder_path: str | None
    reopened_count: int
    created_at: datetime
    updated_at: datetime


class CaseListResponse(BaseModel):
    """Paginated case directory response."""

    items: list[CaseListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class CaseMemoryContextResponse(BaseModel):
    """Case-isolated memory context boundary (populated in M4-M6)."""

    case_id: uuid.UUID
    crime_number: str
    evidence_folder_path: str | None
    isolated_scope_key: str
    activity_count: int
