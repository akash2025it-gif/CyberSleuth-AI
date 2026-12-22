"""Investigating Officer API endpoints (strictly blocked for Administrators)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.local_llm import inspect_local_model_status, resolve_effective_model_settings
from app.api.deps import require_permission
from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.db.session import check_database_connection, get_db
from app.models.case import Case, CaseActivity, CaseStatus
from app.models.case_memory import CaseIndicator, InvestigationFindingVerification
from app.models.evidence import EvidenceFile, EvidenceProcessingStatus
from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    IPDRRecord,
)
from app.models.reports import GeneratedDocument
from app.models.user import User, UserSession
from app.schemas.dashboard import (
    ActivityBrief,
    CaseBrief,
    IOCommandCentreResponse,
    PendingEvidenceItem,
    SystemReadiness,
)

router = APIRouter(prefix="/io", tags=["investigating-officer"])


@router.get("/command-centre", response_model=IOCommandCentreResponse)
def get_io_command_centre(
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.CASE_MANAGE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IOCommandCentreResponse:
    """Return real database counts, officer cases, and runtime readiness."""
    user, _session = auth_ctx

    officer_cases_stmt = select(Case).where(Case.assigned_officer_id == user.id)
    total_cases = int(
        db.execute(
            select(func.count(Case.id)).where(Case.assigned_officer_id == user.id)
        ).scalar_one()
        or 0
    )

    active_statuses = (
        CaseStatus.OPEN.value,
        CaseStatus.IN_PROGRESS.value,
        CaseStatus.PENDING_REVIEW.value,
        CaseStatus.REOPENED.value,
    )
    active_cases = int(
        db.execute(
            select(func.count(Case.id)).where(
                Case.assigned_officer_id == user.id,
                Case.status.in_(active_statuses),
            )
        ).scalar_one()
        or 0
    )

    recent_cases_rows = db.execute(
        officer_cases_stmt.order_by(Case.updated_at.desc()).limit(8)
    ).scalars().all()

    officer_case_ids = select(Case.id).where(Case.assigned_officer_id == user.id)

    pending_statuses = (
        EvidenceProcessingStatus.INVENTORIED.value,
        EvidenceProcessingStatus.QUEUED.value,
    )
    pending_count = int(
        db.execute(
            select(func.count(EvidenceFile.id)).where(
                EvidenceFile.case_id.in_(officer_case_ids),
                EvidenceFile.processing_status.in_(pending_statuses),
            )
        ).scalar_one()
        or 0
    )

    warning_statuses = (
        EvidenceProcessingStatus.PARSED_WITH_WARNINGS.value,
        EvidenceProcessingStatus.FAILED.value,
    )
    warnings_count = int(
        db.execute(
            select(func.count(EvidenceFile.id)).where(
                EvidenceFile.case_id.in_(officer_case_ids),
                EvidenceFile.processing_status.in_(warning_statuses),
            )
        ).scalar_one()
        or 0
    )

    pending_or_warned = db.execute(
        select(EvidenceFile)
        .where(
            EvidenceFile.case_id.in_(officer_case_ids),
            EvidenceFile.processing_status.in_(pending_statuses + warning_statuses),
        )
        .order_by(EvidenceFile.discovered_at.desc())
        .limit(8)
    ).scalars().all()

    recent_activities_rows = db.execute(
        select(CaseActivity)
        .where(CaseActivity.case_id.in_(officer_case_ids))
        .order_by(CaseActivity.created_at.desc())
        .limit(10)
    ).scalars().all()

    _, db_status = check_database_connection(settings.database_url)
    effective_cfg = resolve_effective_model_settings(db, settings)
    local_ms = inspect_local_model_status(effective_cfg, include_discovered=False)
    model_status = (
        "available"
        if (local_ms.model_file_present and local_ms.active_model_valid_gguf and local_ms.hash_verified)
        else "not_installed"
    )

    total_evidence_items_count = int(
        db.execute(
            select(func.count(EvidenceFile.id)).where(
                EvidenceFile.case_id.in_(officer_case_ids),
            )
        ).scalar_one()
        or 0
    )

    resolved_cases_count = int(
        db.execute(
            select(func.count(Case.id)).where(
                Case.assigned_officer_id == user.id,
                Case.status == CaseStatus.CLOSED.value,
            )
        ).scalar_one()
        or 0
    )

    recent_reports_count = int(
        db.execute(
            select(func.count(GeneratedDocument.id)).where(
                GeneratedDocument.case_id.in_(officer_case_ids),
            )
        ).scalar_one()
        or 0
    )

    indicators_count = int(
        db.execute(
            select(func.count(CaseIndicator.id)).where(
                CaseIndicator.case_id.in_(officer_case_ids),
            )
        ).scalar_one()
        or 0
    )
    cdr_count = int(
        db.execute(
            select(func.count(CDRRecord.id)).where(
                CDRRecord.case_id.in_(officer_case_ids),
            )
        ).scalar_one()
        or 0
    )
    ipdr_count = int(
        db.execute(
            select(func.count(IPDRRecord.id)).where(
                IPDRRecord.case_id.in_(officer_case_ids),
            )
        ).scalar_one()
        or 0
    )
    caf_count = int(
        db.execute(
            select(func.count(CAFRecord.id)).where(
                CAFRecord.case_id.in_(officer_case_ids),
            )
        ).scalar_one()
        or 0
    )
    bank_count = int(
        db.execute(
            select(func.count(BankTransaction.id)).where(
                BankTransaction.case_id.in_(officer_case_ids),
            )
        ).scalar_one()
        or 0
    )
    entities_identified_count = (
        indicators_count + cdr_count + ipdr_count + caf_count + bank_count
    )

    pending_verifications_count = int(
        db.execute(
            select(func.count(InvestigationFindingVerification.id)).where(
                InvestigationFindingVerification.case_id.in_(officer_case_ids),
                InvestigationFindingVerification.status == "pending",
            )
        ).scalar_one()
        or 0
    )

    return IOCommandCentreResponse(
        active_investigations_count=active_cases,
        total_cases_count=total_cases,
        pending_evidence_reviews_count=pending_count,
        processing_warnings_count=warnings_count,
        recent_reports_count=recent_reports_count,
        total_evidence_items_count=total_evidence_items_count,
        resolved_cases_count=resolved_cases_count,
        entities_identified_count=entities_identified_count,
        pending_verifications_count=pending_verifications_count,
        recent_cases=[
            CaseBrief(
                id=c.id,
                crime_number=c.crime_number,
                title=c.title,
                police_station=c.police_station,
                district=c.district,
                incident_date=c.incident_date,
                status=c.status,
                evidence_folder_assigned=bool(c.evidence_folder_path),
                updated_at=c.updated_at,
            )
            for c in recent_cases_rows
        ],
        pending_evidence_items=[
            PendingEvidenceItem(
                id=ev.id,
                case_id=ev.case_id,
                original_filename=ev.original_filename,
                detected_category=ev.detected_category,
                processing_status=ev.processing_status,
                error_message=ev.error_message,
            )
            for ev in pending_or_warned
        ],
        recent_activities=[
            ActivityBrief(
                id=act.id,
                case_id=act.case_id,
                action_type=act.action_type,
                summary=act.summary,
                created_at=act.created_at,
            )
            for act in recent_activities_rows
        ],
        system_readiness=SystemReadiness(
            offline_mode=effective_cfg.local_ai_offline_only,
            database_status=db_status,  # type: ignore[arg-type]
            model_status=model_status,
            active_model_filename=effective_cfg.active_model_filename,
            inactivity_timeout_minutes=settings.session_inactivity_timeout_minutes,
        ),
    )
