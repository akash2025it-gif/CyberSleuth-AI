"""Digital evidence inventory and integrity metadata models."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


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
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
