"""Append-only, hash-chained audit logging service with concurrency safety."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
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


def _normalize_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def query_audit_logs(
    db: Session,
    *,
    action: str | None = None,
    actor_username: str | None = None,
    outcome: str | None = None,
    case_id: uuid.UUID | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    limit: int | None = 50,
    offset: int = 0,
) -> list[AuditLog]:
    """Query immutable audit entries with optional filtering (newest first)."""
    stmt = select(AuditLog)
    if action and action.strip():
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if actor_username and actor_username.strip():
        stmt = stmt.where(AuditLog.actor_username == actor_username.strip())
    if outcome and outcome.strip():
        stmt = stmt.where(AuditLog.outcome == outcome.strip().lower())
    if case_id is not None:
        stmt = stmt.where(AuditLog.case_id == case_id)
    if from_date is not None:
        stmt = stmt.where(AuditLog.created_at >= _normalize_utc(from_date))
    if to_date is not None:
        stmt = stmt.where(AuditLog.created_at <= _normalize_utc(to_date))

    stmt = stmt.order_by(AuditLog.sequence_no.desc()).offset(max(0, offset))
    if limit is not None:
        stmt = stmt.limit(max(1, min(limit, 500)))
    return list(db.execute(stmt).scalars().all())


def verify_audit_log_chain(db: Session) -> dict[str, Any]:
    """Verify sequence continuity, prev_entry_hash links, and SHA-256 digests across the entire ledger."""
    rows = list(
        db.execute(select(AuditLog).order_by(AuditLog.sequence_no.asc())).scalars().all()
    )
    now = datetime.now(timezone.utc)
    if not rows:
        return {
            "total_entries": 0,
            "chain_valid": True,
            "broken_sequence_no": None,
            "reason": "Audit ledger is currently empty (0 entries).",
            "verified_at": now,
        }

    expected_prev = GENESIS_HASH
    for idx, row in enumerate(rows, start=1):
        if row.sequence_no != idx:
            return {
                "total_entries": len(rows),
                "chain_valid": False,
                "broken_sequence_no": row.sequence_no,
                "reason": f"Sequence continuity gap detected: expected #{idx}, found #{row.sequence_no}.",
                "verified_at": now,
            }
        if row.prev_entry_hash != expected_prev:
            return {
                "total_entries": len(rows),
                "chain_valid": False,
                "broken_sequence_no": row.sequence_no,
                "reason": f"Previous hash link mismatch at sequence #{row.sequence_no}.",
                "verified_at": now,
            }
        ts = (
            row.created_at.replace(tzinfo=timezone.utc)
            if row.created_at.tzinfo is None
            else row.created_at
        )
        details_canonical = json.dumps(
            row.details_json or {}, sort_keys=True, separators=(",", ":")
        )
        recomputed = compute_audit_entry_hash(
            sequence_no=row.sequence_no,
            prev_entry_hash=row.prev_entry_hash,
            actor_username=row.actor_username,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            outcome=row.outcome,
            created_at_iso=ts.isoformat(),
            details_canonical=details_canonical,
        )
        if recomputed != row.entry_hash:
            return {
                "total_entries": len(rows),
                "chain_valid": False,
                "broken_sequence_no": row.sequence_no,
                "reason": f"SHA-256 entry hash mismatch at sequence #{row.sequence_no}.",
                "verified_at": now,
            }
        expected_prev = row.entry_hash

    return {
        "total_entries": len(rows),
        "chain_valid": True,
        "broken_sequence_no": None,
        "reason": f"All {len(rows)} audit ledger entries passed SHA-256 chain verification.",
        "verified_at": now,
    }


def export_audit_logs(
    db: Session,
    *,
    actor_id: uuid.UUID,
    actor_username: str,
    actor_role: str,
    export_format: str = "json",
    action: str | None = None,
    filter_actor: str | None = None,
    outcome: str | None = None,
    case_id: uuid.UUID | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Export filtered audit records to CSV or JSON with SHA-256 digest and audit trail entry."""
    cfg = settings or get_settings()
    verification = verify_audit_log_chain(db)
    entries = query_audit_logs(
        db,
        action=action,
        actor_username=filter_actor,
        outcome=outcome,
        case_id=case_id,
        from_date=from_date,
        to_date=to_date,
        limit=None,
        offset=0,
    )

    if export_format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "sequence_no",
                "created_at",
                "actor_username",
                "actor_role",
                "action",
                "resource_type",
                "resource_id",
                "case_id",
                "outcome",
                "prev_entry_hash",
                "entry_hash",
            ]
        )
        for e in entries:
            writer.writerow(
                [
                    e.sequence_no,
                    e.created_at.isoformat(),
                    e.actor_username,
                    e.actor_role,
                    e.action,
                    e.resource_type,
                    e.resource_id or "",
                    str(e.case_id) if e.case_id else "",
                    e.outcome,
                    e.prev_entry_hash,
                    e.entry_hash,
                ]
            )
        content = buf.getvalue()
    else:
        payload = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "chain_verified": verification["chain_valid"],
            "total_exported": len(entries),
            "entries": [
                {
                    "id": str(e.id),
                    "sequence_no": e.sequence_no,
                    "created_at": e.created_at.isoformat(),
                    "actor_username": e.actor_username,
                    "actor_role": e.actor_role,
                    "action": e.action,
                    "resource_type": e.resource_type,
                    "resource_id": e.resource_id,
                    "case_id": str(e.case_id) if e.case_id else None,
                    "outcome": e.outcome,
                    "details": e.details_json,
                    "prev_entry_hash": e.prev_entry_hash,
                    "entry_hash": e.entry_hash,
                }
                for e in entries
            ],
        }
        content = json.dumps(payload, indent=2)

    export_bytes = content.encode("utf-8")
    export_sha = hashlib.sha256(export_bytes).hexdigest()
    export_root = Path(cfg.audit_export_root).resolve()
    export_root.mkdir(parents=True, exist_ok=True)
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    filename = f"audit_export_{ts_slug}.{export_format}"
    out_file = (export_root / filename).resolve()
    out_file.relative_to(export_root)
    out_file.write_bytes(export_bytes)

    append_audit_log(
        db,
        actor_id=actor_id,
        actor_username=actor_username,
        actor_role=actor_role,
        action="AUDIT_LOGS_EXPORTED",
        resource_type="audit_export",
        resource_id=filename,
        outcome="success",
        details={
            "export_format": export_format,
            "record_count": len(entries),
            "export_sha256": export_sha,
            "chain_verified": verification["chain_valid"],
        },
    )
    db.commit()

    return {
        "filename": filename,
        "export_format": export_format,
        "record_count": len(entries),
        "export_sha256": export_sha,
        "chain_verified": verification["chain_valid"],
        "content": content,
    }
