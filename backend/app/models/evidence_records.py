"""Parsed evidence records, resumable processing jobs, and rejected-row tracking models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONBCompat, utcnow


class ProcessingJobStatus(StrEnum):
    """Lifecycle states for resumable evidence processing batches."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class ProcessingJobType(StrEnum):
    """Supported investigator-triggered evidence job types."""

    PARSE = "parse"
    OCR = "ocr"
    VERIFY_INTEGRITY = "verify_integrity"


class EvidenceProcessingJob(Base):
    """Checkpointable job ledger tracking selected files, progress, and summaries."""

    __tablename__ = "evidence_processing_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    initiated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ProcessingJobType.PARSE.value,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ProcessingJobStatus.QUEUED.value,
        index=True,
    )
    selected_file_ids_json: Mapped[list] = mapped_column(JSONBCompat, nullable=False, default=list)
    completed_file_ids_json: Mapped[list] = mapped_column(JSONBCompat, nullable=False, default=list)
    last_checkpoint_file_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    total_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_rows_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_parsed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_warnings: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceRejectedRow(Base):
    """Explicit record of every rejected row/item during parsing (zero silent drops)."""

    __tablename__ = "evidence_rejected_rows"
    __table_args__ = (
        Index("ix_evidence_rejected_case_file", "case_id", "evidence_file_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_processing_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_sheet_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    reason_detail: Mapped[str] = mapped_column(Text, nullable=False)
    raw_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CDRRecord(Base):
    """Normalized Call Detail Record strictly isolated per case with source provenance."""

    __tablename__ = "cdr_records"
    __table_args__ = (
        UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            name="uq_cdr_records_file_sheet_row",
        ),
        Index("ix_cdr_records_case_file", "case_id", "evidence_file_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_sheet_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    source_sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    calling_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    called_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    call_datetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    call_datetime_raw: Mapped[str | None] = mapped_column(String(128), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    call_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imei: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    imsi: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cell_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tower_location: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_row_json: Mapped[dict | None] = mapped_column(JSONBCompat, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class IPDRRecord(Base):
    """Normalized Internet Protocol Detail Record with NAT/port metadata and provenance."""

    __tablename__ = "ipdr_records"
    __table_args__ = (
        UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            name="uq_ipdr_records_file_sheet_row",
        ),
        Index("ix_ipdr_records_case_file", "case_id", "evidence_file_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_sheet_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    source_sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_ip: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    destination_ip: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    source_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    destination_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    public_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nat_info: Mapped[str | None] = mapped_column(String(255), nullable=True)
    protocol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    session_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    session_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    session_start_raw: Mapped[str | None] = mapped_column(String(128), nullable=True)
    data_volume_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    subscriber_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_row_json: Mapped[dict | None] = mapped_column(JSONBCompat, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CAFRecord(Base):
    """Normalized Customer Application Form subscriber record with source provenance."""

    __tablename__ = "caf_records"
    __table_args__ = (
        UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            "source_page_number",
            name="uq_caf_records_file_sheet_row_page",
        ),
        Index("ix_caf_records_case_file", "case_id", "evidence_file_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_page_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_sheet_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    source_sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    msisdn: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    subscriber_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    father_or_spouse_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dob: Mapped[str | None] = mapped_column(String(64), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    identity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    identity_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sim_iccid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imei_at_activation: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    activation_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    operator_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    circle_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_row_json: Mapped[dict | None] = mapped_column(JSONBCompat, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class BankTransaction(Base):
    """Normalized bank statement transaction with row/page provenance."""

    __tablename__ = "bank_transactions"
    __table_args__ = (
        UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            "source_page_number",
            name="uq_bank_transactions_file_sheet_row_page",
        ),
        Index("ix_bank_transactions_case_file", "case_id", "evidence_file_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_page_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_sheet_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    source_sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    account_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    transaction_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    transaction_date_raw: Mapped[str | None] = mapped_column(String(64), nullable=True)
    narration: Mapped[str | None] = mapped_column(Text, nullable=True)
    debit_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    credit_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    balance_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    payment_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    counterparty: Mapped[str | None] = mapped_column(String(255), nullable=True)
    upi_reference: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    raw_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_row_json: Mapped[dict | None] = mapped_column(JSONBCompat, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class DocumentExtract(Base):
    """Page-level PDF text, plain-text extract, or explicit IO-triggered OCR extract."""

    __tablename__ = "document_extracts"
    __table_args__ = (
        UniqueConstraint(
            "evidence_file_id",
            "source_page_number",
            "extraction_method",
            name="uq_document_extracts_file_page_method",
        ),
        Index("ix_document_extracts_case_file", "case_id", "evidence_file_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_page_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(32), nullable=False, default="pymupdf_text")
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_low_confidence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="not_applicable",
        index=True,
    )
    reviewed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    page_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
