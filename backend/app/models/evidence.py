"""Digital evidence inventory and integrity metadata models."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONBCompat, utcnow


class EvidenceCategory(StrEnum):
    """Supported forensic evidence file classifications."""

    CDR = "cdr"
    IPDR = "ipdr"
    CAF = "caf"
    BANK = "bank"
    DOCUMENT = "document"
    IMAGE = "image"
    OTHER = "other"
    UNSUPPORTED = "unsupported"


class EvidenceProcessingStatus(StrEnum):
    """Inventory and parsing lifecycle states."""

    INVENTORIED = "inventoried"
    CONFIRMED = "confirmed"
    QUEUED = "queued"
    PARSED = "parsed"
    PARSED_WITH_WARNINGS = "parsed_with_warnings"
    FAILED = "failed"
    SKIPPED = "skipped"
    UNSUPPORTED = "unsupported"


class IntegrityStatus(StrEnum):
    """SHA-256 verification status for immutable original evidence."""

    VERIFIED = "verified"
    MISMATCH = "mismatch"
    UNVERIFIED = "unverified"
    MISSING = "missing"


class EvidenceFile(Base):
    """Metadata and SHA-256 integrity record for an immutable original evidence file."""

    __tablename__ = "evidence_files"
    __table_args__ = (
        UniqueConstraint("case_id", "relative_path", name="uq_evidence_files_case_relpath"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(32), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    integrity_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=IntegrityStatus.VERIFIED.value,
    )
    detected_category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvidenceCategory.OTHER.value,
    )
    confirmed_category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    processing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvidenceProcessingStatus.INVENTORIED.value,
        index=True,
    )
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    detected_header_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_rows_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parsed_rows_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_rows_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warnings_json: Mapped[list | None] = mapped_column(JSONBCompat, nullable=True)
    parser_metadata_json: Mapped[dict | None] = mapped_column(JSONBCompat, nullable=True)
    ocr_recommended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ocr_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    intake_source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="local_folder",
        index=True,
    )
    storage_backend: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="local_folder",
    )
    storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceBlob(Base):
    """Persistent PostgreSQL BYTEA storage for uploaded evidence bytes (restart-safe)."""

    __tablename__ = "evidence_blobs"
    __table_args__ = (
        UniqueConstraint("case_id", "storage_key", name="uq_evidence_blobs_case_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    content_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
