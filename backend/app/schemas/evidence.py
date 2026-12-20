"""Pydantic schemas for Milestone 4 evidence intake, SHA-256 verification, processing jobs, and parsed records."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.evidence import EvidenceCategory


class EvidenceFileItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    relative_path: str
    original_filename: str
    file_extension: str
    file_size_bytes: int
    sha256_hash: str
    integrity_status: str
    detected_category: str
    confirmed_category: str | None
    processing_status: str
    is_selected: bool
    detected_header_row: int | None
    total_rows_read: int
    parsed_rows_count: int
    rejected_rows_count: int
    warning_count: int
    warnings_json: list[Any] | None = None
    parser_metadata_json: dict[str, Any] | None = None
    ocr_recommended: bool
    ocr_status: str | None = None
    error_message: str | None = None
    discovered_at: datetime
    verified_at: datetime | None = None
    last_parsed_at: datetime | None = None
    intake_source: str = "local_folder"
    storage_backend: str = "local_folder"
    uploaded_by_id: uuid.UUID | None = None
    uploaded_at: datetime | None = None


class UploadSkippedItem(BaseModel):
    filename: str
    reason: str
    sha256_hash: str | None = None


class EvidenceUploadResponse(BaseModel):
    case_id: uuid.UUID
    uploaded_files: list[EvidenceFileItem] = Field(default_factory=list)
    skipped_duplicates: list[UploadSkippedItem] = Field(default_factory=list)
    rejected_files: list[UploadSkippedItem] = Field(default_factory=list)


class FolderScanResponse(BaseModel):
    case_id: uuid.UUID
    folder_path: str
    scanned_count: int
    supported_count: int
    unsupported_count: int
    integrity_mismatch_count: int
    missing_count: int
    warnings: list[str] = Field(default_factory=list)
    files: list[EvidenceFileItem] = Field(default_factory=list)


class EvidenceFileSelectionUpdate(BaseModel):
    confirmed_category: EvidenceCategory | None = None
    is_selected: bool | None = None


class IntegrityFileResult(BaseModel):
    file_id: str
    relative_path: str
    expected_sha256: str
    observed_sha256: str | None
    integrity_status: str
    detail: str | None = None


class IntegrityVerificationResponse(BaseModel):
    case_id: uuid.UUID
    verified_at: datetime
    total_files: int
    verified_count: int
    mismatch_count: int
    missing_count: int
    results: list[IntegrityFileResult] = Field(default_factory=list)


class ProcessEvidenceRequest(BaseModel):
    confirm_processing: bool = Field(
        ...,
        description="Investigator must explicitly confirm before any file parsing runs.",
    )
    file_ids: list[uuid.UUID] | None = None
    async_mode: bool = Field(
        default=False,
        description="When true, enqueue processing on the persistent background worker and return immediately.",
    )


class OcrTriggerRequest(BaseModel):
    confirm_ocr: bool = Field(
        ...,
        description="Optional OCR runs strictly on explicit investigator instruction.",
    )
    file_ids: list[uuid.UUID] = Field(..., min_length=1)
    language: str = Field(default="eng", min_length=2, max_length=24)


class RejectedRowItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_row_number: int
    source_page_number: int | None = None
    source_sheet_name: str
    reason_code: str
    reason_detail: str
    raw_excerpt: str
    created_at: datetime


class ProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    initiated_by_id: uuid.UUID | None
    job_type: str
    status: str
    selected_file_ids_json: list[Any]
    completed_file_ids_json: list[Any]
    last_checkpoint_file_id: uuid.UUID | None = None
    total_files: int
    completed_files: int
    failed_files: int
    total_rows_read: int
    total_parsed_rows: int
    total_rejected_rows: int
    total_warnings: int
    progress_percent: int = 0
    current_file_name: str | None = None
    retry_count: int = 0
    error_summary: str | None = None
    started_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class FileImportReportResponse(BaseModel):
    file: EvidenceFileItem
    rejected_rows: list[RejectedRowItem] = Field(default_factory=list)


class CDRRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_file_id: uuid.UUID
    source_row_number: int
    source_sheet_name: str
    source_sha256_hash: str
    calling_number: str | None
    called_number: str | None
    call_datetime: datetime | None
    call_datetime_raw: str | None
    duration_seconds: int | None
    call_type: str | None
    imei: str | None
    imsi: str | None
    cell_id: str | None
    tower_location: str | None
    raw_reference: str


class IPDRRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_file_id: uuid.UUID
    source_row_number: int
    source_sheet_name: str
    source_sha256_hash: str
    source_ip: str | None
    destination_ip: str | None
    source_port: int | None
    destination_port: int | None
    public_ip: str | None
    nat_info: str | None
    protocol: str | None
    session_start: datetime | None
    session_end: datetime | None
    data_volume_bytes: int | None
    subscriber_id: str | None
    raw_reference: str


class CAFRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_file_id: uuid.UUID
    source_row_number: int
    source_page_number: int
    source_sheet_name: str
    source_sha256_hash: str
    msisdn: str | None
    subscriber_name: str | None
    father_or_spouse_name: str | None
    dob: str | None
    address: str | None
    identity_type: str | None
    identity_number: str | None
    sim_iccid: str | None
    imei_at_activation: str | None
    activation_date: str | None
    operator_name: str | None
    circle_name: str | None
    raw_reference: str


class BankTransactionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_file_id: uuid.UUID
    source_row_number: int
    source_page_number: int
    source_sheet_name: str
    source_sha256_hash: str
    account_number: str | None
    transaction_date: datetime | None
    transaction_date_raw: str | None
    narration: str | None
    debit_amount: Decimal | None
    credit_amount: Decimal | None
    balance_amount: Decimal | None
    payment_mode: str | None
    counterparty: str | None
    upi_reference: str | None
    raw_reference: str


class DocumentExtractItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_file_id: uuid.UUID
    source_page_number: int
    source_sha256_hash: str
    extraction_method: str
    extracted_text: str
    ocr_confidence: float | None
    is_low_confidence: bool = False
    review_status: str = "not_applicable"
    reviewed_text: str | None = None
    review_notes: str | None = None
    reviewed_by_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    page_error: str | None = None
    raw_reference: str


class OcrReviewRequest(BaseModel):
    decision: Literal["approved", "corrected", "rejected_unusable"]
    reviewed_text: str | None = None
    review_notes: str | None = Field(default=None, max_length=1000)


class OcrStatusResponse(BaseModel):
    case_id: uuid.UUID
    ocr_available: bool
    engine_name: str
    executable_path: str | None = None
    status_message: str
    low_confidence_threshold: float
    pending_review_count: int = 0
    total_ocr_pages: int = 0
    supported_extensions: list[str] = Field(default_factory=list)


class ParsedRecordsPageResponse(BaseModel):
    record_type: Literal["cdr", "ipdr", "caf", "bank", "documents"]
    total_count: int
    page: int
    page_size: int
    items: list[dict[str, Any]] = Field(default_factory=list)


class OcrResultResponse(BaseModel):
    case_id: uuid.UUID
    ocr_available: bool
    processed_count: int
    failed_count: int
    pages_extracted: int = 0
    failed_pages_count: int = 0
    low_confidence_count: int = 0
    unsupported_count: int = 0
    message: str
    files: list[EvidenceFileItem] = Field(default_factory=list)
    extracts: list[DocumentExtractItem] = Field(default_factory=list)
