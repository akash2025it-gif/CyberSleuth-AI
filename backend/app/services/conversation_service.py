"""Persistent case-scoped conversation memory service (FR-11.1, FR-11.2, FR-11.3)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case_memory import CaseConversationMessage, ConversationRole
from app.models.user import User
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case, _record_case_activity


def list_case_conversation_messages(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
) -> list[CaseConversationMessage]:
    """Restore full persisted conversation history strictly isolated to one case."""
    _get_isolated_case(db, case_id=case_id, officer=officer)
    rows = (
        db.execute(
            select(CaseConversationMessage)
            .where(CaseConversationMessage.case_id == case_id)
            .order_by(
                CaseConversationMessage.created_at.asc(),
                CaseConversationMessage.id.asc(),
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


def add_case_conversation_message(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    role: ConversationRole,
    content: str,
    language: str = "en",
    source_refs: list[dict] | None = None,
    model_metadata: dict | None = None,
) -> CaseConversationMessage:
    """Persist a case-specific conversation message and record audit trail."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    clean_content = content.strip()
    if not clean_content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Conversation message content cannot be empty.",
        )

    clean_lang = language.strip().lower()
    if clean_lang not in {"en", "ta", "mixed"}:
        clean_lang = "en"

    msg = CaseConversationMessage(
        case_id=case.id,
        user_id=officer.id,
        role=role.value,
        content=clean_content,
        language=clean_lang,
        source_refs_json=source_refs,
        model_metadata_json=model_metadata,
    )
    db.add(msg)
    db.flush()

    case.updated_at = datetime.now(timezone.utc)
    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="CASE_CONVERSATION_MESSAGE",
        summary=f"Conversation memory entry saved ({role.value}, {clean_lang}).",
        details={"message_id": str(msg.id), "role": role.value, "language": clean_lang},
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="CASE_CONVERSATION_MESSAGE_ADDED",
        resource_type="case_conversation",
        resource_id=str(msg.id),
        case_id=case.id,
        outcome="success",
        details={"role": role.value, "language": clean_lang},
    )
    db.commit()
    db.refresh(msg)
    return msg
