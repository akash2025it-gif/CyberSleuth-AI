"""Pydantic schemas for Milestone 7 Reports, Letters, Plain-Text Email Drafts, and Audit Export."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.intelligence import SourceCitationItem

DocumentType = Literal["investigation_report", "case_summary", "request_letter", "email_draft"]
OutputFormat = Literal["pdf", "docx", "txt"]


class MissingFieldItem(BaseModel):
    field_name: str
    label: str
    required: bool = True


class SourceEvidenceHashItem(BaseModel):
    filename: str
    sha256_hash: str
    integrity_status: str
    category: str


class ReportPreviewRequest(BaseModel):
    document_type: DocumentType
    output_format: OutputFormat
    title: str | None = Field(default=None, max_length=255)
    language: Literal["en", "ta", "mixed"] = "en"
    recipient_name: str | None = Field(default=None, max_length=200)
    recipient_designation: str | None = Field(default=None, max_length=200)
    recipient_organization: str | None = Field(default=None, max_length=200)
    recipient_email: str | None = Field(default=None, max_length=200)
    requested_records: str | None = Field(default=None, max_length=1000)
    officer_designation: str | None = Field(default=None, max_length=200)
    investigator_notes: str | None = Field(default=None, max_length=4000)
    subject_identifiers: list[str] = Field(default_factory=list)
    template_path: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _validate_format_compatibility(self) -> "ReportPreviewRequest":
        if self.document_type == "email_draft" and self.output_format != "txt":
            raise ValueError("Plain-text email drafts must use output_format='txt'.")
        if self.document_type != "email_draft" and self.output_format == "txt":
            raise ValueError(
                "Formal reports, case summaries, and request letters must use output_format 'pdf' or 'docx'."
            )
        return self


class ReportGenerateRequest(ReportPreviewRequest):
    confirm_generation: bool = Field(
        ...,
        description="Investigator must explicitly confirm document generation after previewing.",
    )
    acknowledge_missing_fields: bool = Field(
        default=False,
        description="Explicitly allow draft generation when optional/missing fields remain blank.",
    )


class ReportPreviewResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    document_type: DocumentType
    output_format: OutputFormat
    suggested_title: str
    next_version_number: int
    missing_fields: list[MissingFieldItem] = Field(default_factory=list)
    ready_to_generate: bool
    preview_text: str
    citations: list[SourceCitationItem] = Field(default_factory=list)
    source_evidence_hashes: list[SourceEvidenceHashItem] = Field(default_factory=list)
    mandatory_disclaimer: str
    email_sending_disabled_notice: str | None = None


class GeneratedDocumentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    created_by_id: uuid.UUID | None
    document_type: str
    output_format: str
    version_number: int
    title: str
    language: str
    relative_output_path: str
    output_sha256_hash: str
    source_evidence_hashes_json: list[dict[str, Any]] = Field(default_factory=list)
    citations_json: list[dict[str, Any]] = Field(default_factory=list)
    missing_fields_json: list[dict[str, Any]] = Field(default_factory=list)
    confirmed_by_officer: bool
    created_at: datetime
