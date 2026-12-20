"""Case-isolated conversation memory and cross-case indicator models (FR-2.4, FR-11.1–11.3)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONBCompat, utcnow


class ConversationRole(StrEnum):
    """Message author roles within an isolated case conversation."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class IndicatorType(StrEnum):
    """Supported entity indicator types for FR-2.4 cross-case identification."""

    PHONE = "phone"
    IMEI = "imei"
    BANK_ACCOUNT = "bank_account"
    NAME = "name"
    IP_ADDRESS = "ip_address"


class CaseConversationMessage(Base):
    """Persistent case-scoped conversation message isolated strictly by case_id."""

    __tablename__ = "case_conversation_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=ConversationRole.USER.value,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    source_refs_json: Mapped[list | None] = mapped_column(JSONBCompat, nullable=True)
    model_metadata_json: Mapped[dict | None] = mapped_column(JSONBCompat, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        index=True,
    )


class CaseIndicator(Base):
    """Verifiable entity indicator linked to a specific case and source reference."""

    __tablename__ = "case_indicators"
    __table_args__ = (
        UniqueConstraint(
            "case_id",
            "indicator_type",
            "normalized_value",
            "source_reference",
            name="uq_case_indicators_case_type_val_src",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    indicator_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    normalized_value: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    raw_value: Mapped[str] = mapped_column(String(256), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False, default="case_intake")
    source_reference: Mapped[str] = mapped_column(String(512), nullable=False)
    confidence_note: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )


class CaseConversationSummary(Base):
    """Compacted rolling context snapshot for long case-isolated conversations (FR-11)."""

    __tablename__ = "case_conversation_summaries"
    __table_args__ = (
        UniqueConstraint(
            "case_id",
            "summary_version",
            name="uq_case_conversation_summaries_case_version",
        ),
        Index("ix_case_conv_summaries_case_active", "case_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    summary_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    compacted_message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retained_recent_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    covered_through_message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("case_conversation_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    covered_message_ids_json: Mapped[list | None] = mapped_column(JSONBCompat, nullable=True)
    token_budget: Mapped[int] = mapped_column(Integer, nullable=False, default=1600)
    compacted_token_estimate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    generation_mode: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default="deterministic_local_compaction",
    )
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    structured_memory_json: Mapped[dict | None] = mapped_column(JSONBCompat, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )


class InvestigationFindingVerification(Base):
    """Officer verification/rejection decision for an extracted entity, edge, or correlation."""

    __tablename__ = "investigation_finding_verifications"
    __table_args__ = (
        UniqueConstraint(
            "case_id",
            "target_key",
            name="uq_finding_verifications_case_target",
        ),
        Index("ix_finding_verifications_case_status", "case_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_key: Mapped[str] = mapped_column(String(256), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target_label: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_evidence_refs: Mapped[list | None] = mapped_column(JSONBCompat, nullable=True)
    verified_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    verified_by_name: Mapped[str] = mapped_column(String(200), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
