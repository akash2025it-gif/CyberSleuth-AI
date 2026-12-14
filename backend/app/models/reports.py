"""Immutable versioned generated reports, letters, and plain-text email drafts (FR-12)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONBCompat, utcnow


class GeneratedDocument(Base):
    """Append-only metadata ledger for investigator-confirmed generated documents."""

    __tablename__ = "generated_documents"
    __table_args__ = (
        UniqueConstraint(
            "case_id",
            "document_type",
            "output_format",
            "version_number",
            name="uq_generated_docs_case_type_fmt_ver",
        ),
        Index("ix_generated_docs_case_created", "case_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    output_format: Mapped[str] = mapped_column(String(16), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    relative_output_path: Mapped[str] = mapped_column(Text, nullable=False)
    output_sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_evidence_hashes_json: Mapped[list] = mapped_column(JSONBCompat, nullable=False, default=list)
    citations_json: Mapped[list] = mapped_column(JSONBCompat, nullable=False, default=list)
    missing_fields_json: Mapped[list] = mapped_column(JSONBCompat, nullable=False, default=list)
    confirmed_by_officer: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
