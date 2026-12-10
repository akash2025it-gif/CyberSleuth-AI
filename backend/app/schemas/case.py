"""Pydantic schemas for Milestone 3 Case Management and Evidence Folder Intake."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.case import CaseStatus
from app.models.case_memory import ConversationRole, IndicatorType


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


class CaseConversationMessageCreate(BaseModel):
    """Persist a case-specific conversation message (FR-11.1, FR-11.2)."""

    role: ConversationRole = ConversationRole.USER
    content: str = Field(..., min_length=1, max_length=8000)
    language: str = Field(default="en", max_length=16)


class CaseConversationMessageItem(BaseModel):
    """Persisted conversation message restored when opening/reopening a case."""

    id: uuid.UUID
    case_id: uuid.UUID
    user_id: uuid.UUID
    role: str
    content: str
    language: str
    source_refs_json: list | None = None
    created_at: datetime


class ConversationContextSummaryItem(BaseModel):
    """Persisted compacted summary snapshot for long case conversations."""

    id: uuid.UUID
    case_id: uuid.UUID
    summary_version: int
    compacted_message_count: int
    retained_recent_count: int
    covered_through_message_id: uuid.UUID | None = None
    token_budget: int
    compacted_token_estimate: int
    generation_mode: str
    summary_text: str
    structured_memory_json: dict | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CaseMemoryContextResponse(BaseModel):
    """Case-isolated conversation memory context (FR-11.1–11.3)."""

    case_id: uuid.UUID
    crime_number: str
    evidence_folder_path: str | None
    isolated_scope_key: str
    activity_count: int
    message_count: int
    messages: list[CaseConversationMessageItem]
    context_summary: ConversationContextSummaryItem | None = None
    context_management: dict | None = None


class CaseIndicatorCreateRequest(BaseModel):
    """Register a verifiable entity indicator for a specific case (FR-2.4)."""

    indicator_type: IndicatorType
    raw_value: str = Field(..., min_length=2, max_length=256)
    source_type: str = Field(default="case_intake", min_length=2, max_length=48)
    source_reference: str = Field(..., min_length=2, max_length=512)


class CaseIndicatorItem(BaseModel):
    """Stored indicator linked to a single case and verifiable source reference."""

    id: uuid.UUID
    case_id: uuid.UUID
    indicator_type: str
    normalized_value: str
    raw_value: str
    source_type: str
    source_reference: str
    confidence_note: str | None = None
    created_at: datetime


class CrossCaseSourceRefItem(BaseModel):
    """Source record provenance within one case for grouped cross-case matches."""

    source_type: str
    source_reference: str
    evidence_filename: str | None = None


class CrossCaseMatchItem(BaseModel):
    """Verifiable cross-case match across an officer's authorized cases."""

    indicator_type: str
    normalized_value: str
    current_case_source_type: str
    current_case_source_reference: str
    current_evidence_filename: str | None = None
    matched_case_id: uuid.UUID
    matched_crime_number: str
    matched_case_title: str
    matched_source_type: str
    matched_source_reference: str
    matched_evidence_filename: str | None = None
    current_case_sources: list[CrossCaseSourceRefItem] = []
    matched_case_sources: list[CrossCaseSourceRefItem] = []
    ambiguity_warning: str | None = None


class CrossCaseMatchesResponse(BaseModel):
    """Cross-case identification result with honest coverage note (never fabricated)."""

    case_id: uuid.UUID
    crime_number: str
    parsed_evidence_available: bool
    coverage_note: str
    matches: list[CrossCaseMatchItem]
