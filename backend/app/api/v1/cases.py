"""Case Management API endpoints (strictly Investigating Officer scoped)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.rbac import Permission
from app.db.session import get_db
from app.models.case import Case, CaseActivity
from app.models.user import User, UserSession
from app.schemas.case import (
    CaseActivityItem,
    CaseCreateRequest,
    CaseDetailResponse,
    CaseListItem,
    CaseListResponse,
    CaseMemoryContextResponse,
    CaseStatusUpdateRequest,
    CaseUpdateRequest,
    FolderPathRequest,
    FolderValidationResponse,
)
from app.services.case_service import (
    _get_isolated_case,
    assign_evidence_folder,
    change_case_status,
    create_case,
    get_case_detail,
    list_officer_cases,
    update_case_details,
    validate_evidence_folder_path,
)

router = APIRouter(prefix="/cases", tags=["cases"])


def _to_list_item(c: Case) -> CaseListItem:
    return CaseListItem(
        id=c.id,
        crime_number=c.crime_number,
        incident_date=c.incident_date,
        police_station=c.police_station,
        district=c.district,
        title=c.title,
        description=c.description,
        status=c.status,
        evidence_folder_path=c.evidence_folder_path,
        reopened_count=c.reopened_count,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _to_detail(c: Case, activities: list[CaseActivity]) -> CaseDetailResponse:
    return CaseDetailResponse(
        id=c.id,
        crime_number=c.crime_number,
        incident_date=c.incident_date,
        police_station=c.police_station,
        district=c.district,
        title=c.title,
        description=c.description,
        status=c.status,
        assigned_officer_id=c.assigned_officer_id,
        evidence_folder_path=c.evidence_folder_path,
        reopened_count=c.reopened_count,
        closed_at=c.closed_at,
        created_at=c.created_at,
        updated_at=c.updated_at,
        activities=[
            CaseActivityItem(
                id=a.id,
                case_id=a.case_id,
                actor_id=a.actor_id,
                action_type=a.action_type,
                summary=a.summary,
                details_json=a.details_json,
                created_at=a.created_at,
            )
            for a in activities
        ],
    )


@router.get("", response_model=CaseListResponse)
def get_cases(
    q: str | None = Query(default=None, max_length=128),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseListResponse:
    """List cases assigned exclusively to the authenticated Investigating Officer."""
    officer, _ = auth_ctx
    rows, total, total_pages = list_officer_cases(
        db,
        officer=officer,
        search=q,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )
    return CaseListResponse(
        items=[_to_list_item(c) for c in rows],
        total=total,
        page=min(page, total_pages),
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("", response_model=CaseDetailResponse, status_code=status.HTTP_201_CREATED)
def post_create_case(
    payload: CaseCreateRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseDetailResponse:
    """Create a new isolated cybercrime investigation case."""
    officer, _ = auth_ctx
    case = create_case(db, officer=officer, payload=payload)
    _, activities = get_case_detail(db, case_id=case.id, officer=officer)
    return _to_detail(case, activities)


@router.get("/{case_id}", response_model=CaseDetailResponse)
def get_single_case(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseDetailResponse:
    """Fetch isolated case details and activity history."""
    officer, _ = auth_ctx
    case, activities = get_case_detail(db, case_id=case_id, officer=officer)
    return _to_detail(case, activities)


@router.patch("/{case_id}", response_model=CaseDetailResponse)
def patch_case(
    case_id: uuid.UUID,
    payload: CaseUpdateRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseDetailResponse:
    """Update permitted case metadata."""
    officer, _ = auth_ctx
    update_case_details(db, case_id=case_id, officer=officer, payload=payload)
    case, activities = get_case_detail(db, case_id=case_id, officer=officer)
    return _to_detail(case, activities)


@router.patch("/{case_id}/status", response_model=CaseDetailResponse)
def patch_case_status(
    case_id: uuid.UUID,
    payload: CaseStatusUpdateRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseDetailResponse:
    """Change status or reopen a closed case with mandatory reason."""
    officer, _ = auth_ctx
    change_case_status(db, case_id=case_id, officer=officer, payload=payload)
    case, activities = get_case_detail(db, case_id=case_id, officer=officer)
    return _to_detail(case, activities)


@router.post("/{case_id}/validate-folder", response_model=FolderValidationResponse)
def post_validate_folder(
    case_id: uuid.UUID,
    payload: FolderPathRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.EVIDENCE_OPERATIONS)
    ),
    db: Session = Depends(get_db),
) -> FolderValidationResponse:
    """Validate a manually selected local folder before assigning it to the case."""
    officer, _ = auth_ctx
    _get_isolated_case(db, case_id=case_id, officer=officer)
    return validate_evidence_folder_path(payload.folder_path)


@router.post("/{case_id}/evidence-folder", response_model=CaseDetailResponse)
def post_assign_folder(
    case_id: uuid.UUID,
    payload: FolderPathRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.EVIDENCE_OPERATIONS)
    ),
    db: Session = Depends(get_db),
) -> CaseDetailResponse:
    """Assign exactly one manually selected evidence folder to the case."""
    officer, _ = auth_ctx
    assign_evidence_folder(
        db,
        case_id=case_id,
        officer=officer,
        folder_path=payload.folder_path,
        confirm_reassign=payload.confirm_reassign,
    )
    case, activities = get_case_detail(db, case_id=case_id, officer=officer)
    return _to_detail(case, activities)


@router.get("/{case_id}/memory", response_model=CaseMemoryContextResponse)
def get_case_memory_boundary(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseMemoryContextResponse:
    """Return case-isolated memory scope metadata."""
    officer, _ = auth_ctx
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    act_count = int(
        db.execute(
            select(func.count(CaseActivity.id)).where(CaseActivity.case_id == case.id)
        ).scalar_one()
        or 0
    )
    return CaseMemoryContextResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        evidence_folder_path=case.evidence_folder_path,
        isolated_scope_key=f"case:{case.id}",
        activity_count=act_count,
    )
