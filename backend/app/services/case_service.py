"""Case management service enforcing case isolation, activity history, and manual folder security."""

from __future__ import annotations

import math
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.case import Case, CaseActivity, CaseStatus
from app.models.evidence import EvidenceFile
from app.models.user import User
from app.schemas.case import (
    CaseCreateRequest,
    CaseStatusUpdateRequest,
    CaseUpdateRequest,
    FolderValidationResponse,
)
from app.services.audit_service import append_audit_log

BLOCKED_FOLDER_PREFIXES = (
    "c:\\windows",
    "c:\\program files",
    "c:\\program files (x86)",
    "/windows",
    "/etc",
    "/usr",
    "/bin",
    "/sbin",
)


def _paths_overlap(path_a: Path, path_b: Path) -> bool:
    """Return True if two resolved paths are identical or one is nested inside the other."""
    try:
        a = path_a.resolve()
        b = path_b.resolve()
    except OSError:
        return False
    return a == b or a in b.parents or b in a.parents


def _contains_symlink(candidate: Path) -> bool:
    """Return True if the candidate folder or any of its parent segments is a symlink."""
    try:
        if candidate.is_symlink():
            return True
        return any(parent.is_symlink() for parent in candidate.parents)
    except OSError:
        return True


def _get_isolated_case(db: Session, *, case_id: uuid.UUID, officer: User) -> Case:
    """Fetch case strictly scoped to the assigned Investigating Officer."""
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation case not found.",
        )
    if case.assigned_officer_id != officer.id:
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="CASE_ISOLATION_VIOLATION_BLOCKED",
            resource_type="case",
            resource_id=str(case_id),
            case_id=case_id,
            outcome="denied",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to this investigation case.",
        )
    return case


def _record_case_activity(
    db: Session,
    *,
    case: Case,
    actor: User,
    action_type: str,
    summary: str,
    details: dict | None = None,
) -> CaseActivity:
    activity = CaseActivity(
        case_id=case.id,
        actor_id=actor.id,
        action_type=action_type,
        summary=summary,
        details_json=details,
    )
    db.add(activity)
    return activity


def create_case(
    db: Session,
    *,
    officer: User,
    payload: CaseCreateRequest,
) -> Case:
    """Create a new isolated case with no automatically assigned evidence folder."""
    clean_crime_no = payload.crime_number.strip().upper()
    existing = db.execute(
        select(Case).where(Case.crime_number == clean_crime_no)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case with crime number '{clean_crime_no}' already exists.",
        )

    case = Case(
        crime_number=clean_crime_no,
        incident_date=payload.incident_date,
        police_station=payload.police_station.strip(),
        district=payload.district.strip(),
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=CaseStatus.OPEN.value,
        assigned_officer_id=officer.id,
        created_by_id=officer.id,
        evidence_folder_path=None,
    )
    db.add(case)
    db.flush()

    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="CASE_CREATED",
        summary=f"Case {case.crime_number} created by {officer.full_name}.",
        details={
            "police_station": case.police_station,
            "district": case.district,
            "incident_date": case.incident_date.isoformat(),
        },
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="CASE_CREATED",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success",
        details={"crime_number": case.crime_number},
    )
    db.commit()
    db.refresh(case)
    return case


def list_officer_cases(
    db: Session,
    *,
    officer: User,
    search: str | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[Case], int, int]:
    """List cases assigned to the officer with optional search, status filter, and pagination."""
    stmt = select(Case).where(Case.assigned_officer_id == officer.id)
    count_stmt = select(func.count(Case.id)).where(Case.assigned_officer_id == officer.id)

    if search and search.strip():
        term = f"%{search.strip()}%"
        cond = or_(
            Case.crime_number.ilike(term),
            Case.title.ilike(term),
            Case.police_station.ilike(term),
            Case.district.ilike(term),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    if status_filter and status_filter.strip() and status_filter != "all":
        stmt = stmt.where(Case.status == status_filter.strip())
        count_stmt = count_stmt.where(Case.status == status_filter.strip())

    total = int(db.execute(count_stmt).scalar_one() or 0)
    safe_size = max(1, min(page_size, 50))
    total_pages = max(1, math.ceil(total / safe_size))
    safe_page = max(1, min(page, total_pages))

    rows = (
        db.execute(
            stmt.order_by(Case.updated_at.desc())
            .offset((safe_page - 1) * safe_size)
            .limit(safe_size)
        )
        .scalars()
        .all()
    )
    return list(rows), total, total_pages


def get_case_detail(
    db: Session, *, case_id: uuid.UUID, officer: User
) -> tuple[Case, list[CaseActivity]]:
    """Retrieve isolated case detail and chronological activity log."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    activities = (
        db.execute(
            select(CaseActivity)
            .where(CaseActivity.case_id == case.id)
            .order_by(CaseActivity.created_at.desc())
        )
        .scalars()
        .all()
    )
    return case, list(activities)


def update_case_details(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    payload: CaseUpdateRequest,
) -> Case:
    """Update permitted case fields and log activity."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    changes: dict[str, str] = {}

    if payload.title is not None and payload.title.strip() != case.title:
        changes["title"] = payload.title.strip()
        case.title = payload.title.strip()
    if payload.description is not None and payload.description.strip() != case.description:
        changes["description"] = "updated"
        case.description = payload.description.strip()
    if payload.police_station is not None and payload.police_station.strip() != case.police_station:
        changes["police_station"] = payload.police_station.strip()
        case.police_station = payload.police_station.strip()
    if payload.district is not None and payload.district.strip() != case.district:
        changes["district"] = payload.district.strip()
        case.district = payload.district.strip()
    if payload.incident_date is not None and payload.incident_date != case.incident_date:
        changes["incident_date"] = payload.incident_date.isoformat()
        case.incident_date = payload.incident_date

    if changes:
        case.updated_at = datetime.now(timezone.utc)
        _record_case_activity(
            db,
            case=case,
            actor=officer,
            action_type="CASE_UPDATED",
            summary=f"Case details updated ({', '.join(changes.keys())}).",
            details=changes,
        )
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="CASE_UPDATED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="success",
            details=changes,
        )
        db.commit()
        db.refresh(case)
    return case


def change_case_status(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    payload: CaseStatusUpdateRequest,
) -> Case:
    """Transition case status, enforcing reopen tracking when reopening closed cases."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    prev_status = case.status
    next_status = payload.status.value
    reason = payload.reason.strip()

    if prev_status == next_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Case is already in '{next_status}' status.",
        )

    now = datetime.now(timezone.utc)
    if prev_status == CaseStatus.CLOSED.value and next_status != CaseStatus.CLOSED.value:
        case.reopened_count += 1
        case.closed_at = None
        case.status = (
            CaseStatus.REOPENED.value
            if next_status == CaseStatus.OPEN.value
            else next_status
        )
        action_type = "CASE_REOPENED"
        summary = f"Closed case reopened (#{case.reopened_count}): {reason}"
    elif next_status == CaseStatus.CLOSED.value:
        case.status = CaseStatus.CLOSED.value
        case.closed_at = now
        action_type = "CASE_CLOSED"
        summary = f"Case closed: {reason}"
    else:
        case.status = next_status
        action_type = "CASE_STATUS_CHANGED"
        summary = f"Status changed from {prev_status} to {next_status}: {reason}"

    case.updated_at = now
    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type=action_type,
        summary=summary,
        details={"previous_status": prev_status, "new_status": case.status, "reason": reason},
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action=action_type,
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success",
        details={"previous_status": prev_status, "new_status": case.status, "reason": reason},
    )
    db.commit()
    db.refresh(case)
    return case


def validate_evidence_folder_path(
    raw_path: str,
    *,
    settings: Settings | None = None,
    db: Session | None = None,
    current_case_id: uuid.UUID | None = None,
) -> FolderValidationResponse:
    """Validate a manually selected evidence folder without modifying any files."""
    active_settings = settings or get_settings()
    if active_settings.deployment_mode == "web":
        return FolderValidationResponse(
            is_valid=False,
            normalized_path="",
            file_count=0,
            reason="Direct server filesystem folder paths are disabled in web deployment mode.",
        )

    cleaned = raw_path.strip().strip('"')
    if not cleaned:
        return FolderValidationResponse(
            is_valid=False,
            normalized_path="",
            file_count=0,
            reason="Folder path cannot be empty.",
        )

    candidate = Path(cleaned)
    if _contains_symlink(candidate):
        return FolderValidationResponse(
            is_valid=False,
            normalized_path=cleaned,
            file_count=0,
            reason="Symbolic links are not permitted as evidence folder paths.",
        )

    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return FolderValidationResponse(
            is_valid=False,
            normalized_path=cleaned,
            file_count=0,
            reason="Selected folder does not exist or cannot be resolved.",
        )

    if not resolved.is_dir():
        return FolderValidationResponse(
            is_valid=False,
            normalized_path=str(resolved),
            file_count=0,
            reason="Selected path is not a directory.",
        )

    lowered = str(resolved).lower()
    if any(
        lowered == p or lowered.startswith(p + "\\") or lowered.startswith(p + "/")
        for p in BLOCKED_FOLDER_PREFIXES
    ):
        return FolderValidationResponse(
            is_valid=False,
            normalized_path=str(resolved),
            file_count=0,
            reason="Operating system directories cannot be assigned as case evidence folders.",
        )

    if len(resolved.parts) <= 1:
        return FolderValidationResponse(
            is_valid=False,
            normalized_path=str(resolved),
            file_count=0,
            reason="Drive root cannot be assigned directly; select a dedicated case evidence folder.",
        )

    # Protect system-managed output, workspace, audit, and model directories.
    protected_dirs = [
        active_settings.reports_output_root,
        active_settings.case_workspaces_root,
        active_settings.audit_export_root,
        active_settings.local_models_dir,
    ]
    for protected in protected_dirs:
        if _paths_overlap(resolved, protected):
            return FolderValidationResponse(
                is_valid=False,
                normalized_path=str(resolved),
                file_count=0,
                reason="System-managed output, workspace, audit, or model directories cannot be assigned as case evidence folders.",
            )

    # Enforce cross-case folder uniqueness and prevent nested-folder conflicts.
    if db is not None:
        other_cases_stmt = select(Case.id, Case.crime_number, Case.evidence_folder_path).where(
            Case.evidence_folder_path.is_not(None)
        )
        if current_case_id is not None:
            other_cases_stmt = other_cases_stmt.where(Case.id != current_case_id)
        for _other_id, other_crime_no, other_folder in db.execute(other_cases_stmt).all():
            if other_folder and _paths_overlap(resolved, Path(other_folder)):
                return FolderValidationResponse(
                    is_valid=False,
                    normalized_path=str(resolved),
                    file_count=0,
                    reason=f"Folder conflicts with existing case '{other_crime_no}' (duplicate or nested folder paths are prohibited).",
                )

    # Read-only recursive file count without following symlinks or touching file bytes.
    file_count = 0
    try:
        for _root, _dirs, files in os.walk(resolved, followlinks=False):
            file_count += len(files)
    except PermissionError:
        return FolderValidationResponse(
            is_valid=False,
            normalized_path=str(resolved),
            file_count=0,
            reason="Permission denied reading selected folder.",
        )

    return FolderValidationResponse(
        is_valid=True,
        normalized_path=str(resolved),
        file_count=file_count,
        reason=None,
    )


def assign_evidence_folder(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    folder_path: str,
    confirm_reassign: bool = False,
    settings: Settings | None = None,
) -> Case:
    """Assign exactly one manually selected local evidence folder to the case."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    active_settings = settings or get_settings()
    if active_settings.deployment_mode == "web":
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="EVIDENCE_FOLDER_ASSIGNMENT_REJECTED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="denied",
            details={"reason": "web_mode_filesystem_path_blocked"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Direct server filesystem folder paths are disabled in web deployment mode.",
        )
    validation = validate_evidence_folder_path(
        folder_path,
        settings=settings,
        db=db,
        current_case_id=case_id,
    )
    if not validation.is_valid:
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="EVIDENCE_FOLDER_ASSIGNMENT_REJECTED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="failure",
            details={"reason": validation.reason, "requested_path": folder_path},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=validation.reason or "Invalid evidence folder.",
        )

    if case.evidence_folder_path and case.evidence_folder_path != validation.normalized_path:
        existing_evidence_count = int(
            db.execute(
                select(func.count(EvidenceFile.id)).where(EvidenceFile.case_id == case.id)
            ).scalar_one()
            or 0
        )
        if existing_evidence_count > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot reassign evidence folder after evidence files have been inventoried or verified for this case.",
            )
        if not confirm_reassign:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This case already has an assigned evidence folder. Confirm reassignment explicitly.",
            )

    case.evidence_folder_path = validation.normalized_path
    case.updated_at = datetime.now(timezone.utc)

    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="EVIDENCE_FOLDER_ASSIGNED",
        summary=f"Manual evidence folder assigned ({validation.file_count} files detected, read-only).",
        details={
            "folder_path": validation.normalized_path,
            "file_count": validation.file_count,
        },
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_FOLDER_ASSIGNED",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success",
        details={"folder_path": validation.normalized_path},
    )
    db.commit()
    db.refresh(case)
    return case
