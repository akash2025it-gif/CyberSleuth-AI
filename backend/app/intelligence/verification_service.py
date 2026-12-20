"""Officer verification/rejection persistence for intelligence entities, edges, and correlations."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import CaseActivity
from app.models.case_memory import InvestigationFindingVerification
from app.models.user import User
from app.schemas.intelligence import (
    FindingVerificationItem,
    FindingVerificationUpsertRequest,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case


def _to_item(row: InvestigationFindingVerification) -> FindingVerificationItem:
    return FindingVerificationItem(
        id=row.id,
        case_id=row.case_id,
        target_key=row.target_key,
        target_kind=row.target_kind,  # type: ignore[arg-type]
        target_label=row.target_label,
        status=row.status,  # type: ignore[arg-type]
        notes=row.notes,
        supporting_evidence_refs=list(row.supporting_evidence_refs or []),
        verified_by_name=row.verified_by_name,
        verified_at=row.verified_at,
        updated_at=row.updated_at,
    )


def list_finding_verifications(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
) -> list[FindingVerificationItem]:
    """Return all officer finding verification records for an isolated case."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    rows = list(
        db.execute(
            select(InvestigationFindingVerification)
            .where(InvestigationFindingVerification.case_id == case.id)
            .order_by(InvestigationFindingVerification.updated_at.desc())
        )
        .scalars()
        .all()
    )
    return [_to_item(r) for r in rows]


def upsert_finding_verification(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    payload: FindingVerificationUpsertRequest,
) -> FindingVerificationItem:
    """Create or update an officer's verification/rejection decision with audit logging."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    now = datetime.now(timezone.utc)
    clean_key = payload.target_key.strip()
    clean_notes = payload.notes.strip() if payload.notes else None

    existing = db.execute(
        select(InvestigationFindingVerification).where(
            InvestigationFindingVerification.case_id == case.id,
            InvestigationFindingVerification.target_key == clean_key,
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.target_kind = payload.target_kind
        existing.target_label = payload.target_label.strip()
        existing.status = payload.status
        existing.notes = clean_notes
        if payload.supporting_evidence_refs:
            existing.supporting_evidence_refs = payload.supporting_evidence_refs
        existing.verified_by_id = officer.id
        existing.verified_by_name = officer.full_name
        existing.verified_at = now
        existing.updated_at = now
        row = existing
    else:
        row = InvestigationFindingVerification(
            case_id=case.id,
            target_key=clean_key,
            target_kind=payload.target_kind,
            target_label=payload.target_label.strip(),
            status=payload.status,
            notes=clean_notes,
            supporting_evidence_refs=payload.supporting_evidence_refs,
            verified_by_id=officer.id,
            verified_by_name=officer.full_name,
            verified_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(row)

    action_code = (
        "FINDING_VERIFIED"
        if payload.status == "verified"
        else ("FINDING_REJECTED" if payload.status == "rejected" else "FINDING_RESET_PENDING")
    )
    db.add(
        CaseActivity(
            case_id=case.id,
            actor_id=officer.id,
            action_type=action_code,
            summary=f"{payload.status.upper()} {payload.target_kind} finding '{payload.target_label.strip()}'.",
        )
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action=action_code,
        resource_type="investigation_finding_verification",
        resource_id=clean_key,
        case_id=case.id,
        details={
            "case_id": str(case.id),
            "crime_number": case.crime_number,
            "target_kind": payload.target_kind,
            "target_label": payload.target_label.strip(),
            "status": payload.status,
            "supporting_refs_count": len(payload.supporting_evidence_refs),
        },
    )
    db.commit()
    db.refresh(row)
    return _to_item(row)
