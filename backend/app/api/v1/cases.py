"""Case Management API endpoints (strictly Investigating Officer scoped)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.context_compaction_service import build_rolling_conversation_context
from app.api.deps import require_permission
from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.db.session import get_db
from app.models.case import Case, CaseActivity
from app.models.user import User, UserSession
from app.schemas.case import (
    CaseActivityItem,
    CaseConversationMessageCreate,
    CaseConversationMessageItem,
    CaseCreateRequest,
    CaseDetailResponse,
    CaseIndicatorCreateRequest,
    CaseIndicatorItem,
    CaseListItem,
    CaseListResponse,
    CaseMemoryContextResponse,
    CaseStatusUpdateRequest,
    CaseUpdateRequest,
    ConversationContextSummaryItem,
    CrossCaseMatchesResponse,
    FolderPathRequest,
    FolderValidationResponse,
)
from app.services.audit_service import append_audit_log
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
from app.services.conversation_service import (
    add_case_conversation_message,
    list_case_conversation_messages,
)
from app.services.cross_case_service import (
    identify_cross_case_common_data,
    list_case_indicators,
    register_case_indicator,
)
from app.services.sample_scenario_service import create_or_get_sample_upi_fraud_case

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


@router.post("/sample-upi-fraud", response_model=CaseListItem, status_code=status.HTTP_201_CREATED)
def post_sample_upi_fraud_case(
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CaseListItem:
    """Create or open the synthetic UPI fraud investigation scenario using real parsers & storage."""
    officer, _ = auth_ctx
    case = create_or_get_sample_upi_fraud_case(db, officer=officer, settings=settings)
    return _to_list_item(case)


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
    settings: Settings = Depends(get_settings),
) -> FolderValidationResponse:
    """Validate a manually selected local folder before assigning it to the case."""
    officer, _ = auth_ctx
    _get_isolated_case(db, case_id=case_id, officer=officer)
    result = validate_evidence_folder_path(
        payload.folder_path,
        settings=settings,
        db=db,
        current_case_id=case_id,
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_FOLDER_VALIDATED",
        resource_type="case",
        resource_id=str(case_id),
        case_id=case_id,
        outcome="success" if result.is_valid else "failure",
        details={
            "is_valid": result.is_valid,
            "file_count": result.file_count,
            "reason": result.reason,
        },
    )
    db.commit()
    return result


@router.post("/{case_id}/evidence-folder", response_model=CaseDetailResponse)
def post_assign_folder(
    case_id: uuid.UUID,
    payload: FolderPathRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.EVIDENCE_OPERATIONS)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CaseDetailResponse:
    """Assign exactly one manually selected evidence folder to the case."""
    officer, _ = auth_ctx
    assign_evidence_folder(
        db,
        case_id=case_id,
        officer=officer,
        folder_path=payload.folder_path,
        confirm_reassign=payload.confirm_reassign,
        settings=settings,
    )
    case, activities = get_case_detail(db, case_id=case_id, officer=officer)
    return _to_detail(case, activities)


def _serialize_context_summary(summary_row) -> ConversationContextSummaryItem | None:
    if summary_row is None:
        return None
    return ConversationContextSummaryItem(
        id=summary_row.id,
        case_id=summary_row.case_id,
        summary_version=summary_row.summary_version,
        compacted_message_count=summary_row.compacted_message_count,
        retained_recent_count=summary_row.retained_recent_count,
        covered_through_message_id=summary_row.covered_through_message_id,
        token_budget=summary_row.token_budget,
        compacted_token_estimate=summary_row.compacted_token_estimate,
        generation_mode=summary_row.generation_mode,
        summary_text=summary_row.summary_text,
        structured_memory_json=summary_row.structured_memory_json,
        is_active=summary_row.is_active,
        created_at=summary_row.created_at,
        updated_at=summary_row.updated_at,
    )


@router.get("/{case_id}/memory", response_model=CaseMemoryContextResponse)
def get_case_memory_boundary(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CaseMemoryContextResponse:
    """Restore strictly isolated conversation history, active compacted context, and activity count."""
    officer, _ = auth_ctx
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    act_count = int(
        db.execute(
            select(func.count(CaseActivity.id)).where(CaseActivity.case_id == case.id)
        ).scalar_one()
        or 0
    )
    messages = list_case_conversation_messages(db, case_id=case.id, officer=officer)
    rolling_ctx = build_rolling_conversation_context(
        db,
        case_id=case.id,
        officer=officer,
        settings=settings,
        persist_if_exceeded=False,
    )
    return CaseMemoryContextResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        evidence_folder_path=case.evidence_folder_path,
        isolated_scope_key=f"case:{case.id}",
        activity_count=act_count,
        message_count=len(messages),
        messages=[
            CaseConversationMessageItem(
                id=m.id,
                case_id=m.case_id,
                user_id=m.user_id,
                role=m.role,
                content=m.content,
                language=m.language,
                source_refs_json=m.source_refs_json,
                created_at=m.created_at,
            )
            for m in messages
        ],
        context_summary=_serialize_context_summary(rolling_ctx.summary_record),
        context_management=rolling_ctx.to_metadata_dict(),
    )


@router.post("/{case_id}/memory/compact", response_model=CaseMemoryContextResponse)
def compact_case_memory_boundary(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CaseMemoryContextResponse:
    """Trigger token-budget-aware compaction for older turns while preserving complete history."""
    officer, _ = auth_ctx
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    act_count = int(
        db.execute(
            select(func.count(CaseActivity.id)).where(CaseActivity.case_id == case.id)
        ).scalar_one()
        or 0
    )
    rolling_ctx = build_rolling_conversation_context(
        db,
        case_id=case.id,
        officer=officer,
        settings=settings,
        persist_if_exceeded=True,
    )
    messages = list_case_conversation_messages(db, case_id=case.id, officer=officer)
    return CaseMemoryContextResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        evidence_folder_path=case.evidence_folder_path,
        isolated_scope_key=f"case:{case.id}",
        activity_count=act_count,
        message_count=len(messages),
        messages=[
            CaseConversationMessageItem(
                id=m.id,
                case_id=m.case_id,
                user_id=m.user_id,
                role=m.role,
                content=m.content,
                language=m.language,
                source_refs_json=m.source_refs_json,
                created_at=m.created_at,
            )
            for m in messages
        ],
        context_summary=_serialize_context_summary(rolling_ctx.summary_record),
        context_management=rolling_ctx.to_metadata_dict(),
    )


@router.post(
    "/{case_id}/memory/messages",
    response_model=CaseConversationMessageItem,
    status_code=status.HTTP_201_CREATED,
)
def post_case_memory_message(
    case_id: uuid.UUID,
    payload: CaseConversationMessageCreate,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseConversationMessageItem:
    """Persist a conversation message inside the case's isolated memory."""
    officer, _ = auth_ctx
    msg = add_case_conversation_message(
        db,
        case_id=case_id,
        officer=officer,
        role=payload.role,
        content=payload.content,
        language=payload.language,
    )
    return CaseConversationMessageItem(
        id=msg.id,
        case_id=msg.case_id,
        user_id=msg.user_id,
        role=msg.role,
        content=msg.content,
        language=msg.language,
        source_refs_json=msg.source_refs_json,
        created_at=msg.created_at,
    )


@router.get("/{case_id}/indicators", response_model=list[CaseIndicatorItem])
def get_case_indicators(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> list[CaseIndicatorItem]:
    """List verified entity indicators registered for this case."""
    officer, _ = auth_ctx
    rows = list_case_indicators(db, case_id=case_id, officer=officer)
    return [
        CaseIndicatorItem(
            id=r.id,
            case_id=r.case_id,
            indicator_type=r.indicator_type,
            normalized_value=r.normalized_value,
            raw_value=r.raw_value,
            source_type=r.source_type,
            source_reference=r.source_reference,
            confidence_note=r.confidence_note,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post(
    "/{case_id}/indicators",
    response_model=CaseIndicatorItem,
    status_code=status.HTTP_201_CREATED,
)
def post_case_indicator(
    case_id: uuid.UUID,
    payload: CaseIndicatorCreateRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CaseIndicatorItem:
    """Register a verifiable entity indicator for cross-case common-data identification."""
    officer, _ = auth_ctx
    row = register_case_indicator(
        db,
        case_id=case_id,
        officer=officer,
        indicator_type=payload.indicator_type,
        raw_value=payload.raw_value,
        source_type=payload.source_type,
        source_reference=payload.source_reference,
    )
    return CaseIndicatorItem(
        id=row.id,
        case_id=row.case_id,
        indicator_type=row.indicator_type,
        normalized_value=row.normalized_value,
        raw_value=row.raw_value,
        source_type=row.source_type,
        source_reference=row.source_reference,
        confidence_note=row.confidence_note,
        created_at=row.created_at,
    )


@router.get("/{case_id}/cross-case-matches", response_model=CrossCaseMatchesResponse)
def get_cross_case_matches(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.CASE_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> CrossCaseMatchesResponse:
    """Identify shared indicators and evidence hashes across the officer's authorized cases."""
    officer, _ = auth_ctx
    return identify_cross_case_common_data(db, case_id=case_id, officer=officer)
