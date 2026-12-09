"""Case-isolated conversation memory and cross-case indicator models (FR-2.4, FR-11.1–11.3)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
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
