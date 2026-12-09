"""Append-only, hash-chained audit logging service with concurrency safety."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import compute_audit_entry_hash
from app.models.audit import AuditLog

GENESIS_HASH = "0" * 64
_AUDIT_PG_ADVISORY_LOCK_ID = 72491031
_AUDIT_THREAD_LOCK = threading.RLock()


def _acquire_dialect_lock(db: Session) -> None:
    """Serialize audit sequence allocation on PostgreSQL transactions."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": _AUDIT_PG_ADVISORY_LOCK_ID},
        )


def append_audit_log(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    actor_username: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    case_id: uuid.UUID | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append a tamper-evident audit entry chained to the previous entry hash."""
    details_canonical = json.dumps(details or {}, sort_keys=True, separators=(",", ":"))

    with _AUDIT_THREAD_LOCK:
        _acquire_dialect_lock(db)
        last_error: Exception | None = None
        for _attempt in range(3):
            latest = db.execute(
                select(AuditLog).order_by(AuditLog.sequence_no.desc()).limit(1)
            ).scalar_one_or_none()

            next_seq = 1 if latest is None else latest.sequence_no + 1
            prev_hash = GENESIS_HASH if latest is None else latest.entry_hash
            created_at = datetime.now(timezone.utc)

            entry_hash = compute_audit_entry_hash(
                sequence_no=next_seq,
                prev_entry_hash=prev_hash,
                actor_username=actor_username,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                created_at_iso=created_at.isoformat(),
                details_canonical=details_canonical,
            )

            entry = AuditLog(
                sequence_no=next_seq,
                actor_id=actor_id,
                actor_username=actor_username,
                actor_role=actor_role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                case_id=case_id,
                outcome=outcome,
                details_json=details,
                prev_entry_hash=prev_hash,
                entry_hash=entry_hash,
                created_at=created_at,
            )
            try:
                with db.begin_nested():
                    db.add(entry)
                    db.flush()
                return entry
            except IntegrityError as exc:
                last_error = exc
                continue

        raise RuntimeError("Failed to allocate unique audit sequence number.") from last_error


def count_audit_logs(db: Session) -> int:
    """Return total number of audit log entries."""
    return int(db.execute(select(func.count(AuditLog.id))).scalar_one() or 0)
