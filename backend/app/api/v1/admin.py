"""Administrator-only API endpoints (strictly blocked for Investigating Officers)."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.local_llm import (
    clear_loaded_model_cache,
    discover_local_models,
    inspect_local_model_status,
    inspect_model_artifact,
    resolve_effective_model_settings,
    resolve_safe_model_path,
)
from app.api.deps import require_permission
from app.core.config import Settings, get_settings
from app.core.rbac import Permission, UserRole
from app.db.session import check_database_connection, get_db
from app.models.audit import AuditLog, SystemSetting
from app.models.user import User, UserSession
from app.schemas.dashboard import (
    AdminDashboardResponse,
    AdminUserCreateRequest,
    AdminUserRow,
    AdminUserStatusUpdate,
    AuditChainVerificationResponse,
    AuditExportRequest,
    AuditExportResponse,
    AuditLogEntryRow,
    SystemReadiness,
)
from app.schemas.intelligence import (
    LocalModelManagementResponse,
    LocalModelSelectionRequest,
)
from app.services.audit_service import (
    append_audit_log,
    count_audit_logs,
    export_audit_logs,
    query_audit_logs,
    verify_audit_log_chain,
)
from app.services.auth_service import create_user_account, set_user_active_status

router = APIRouter(prefix="/admin", tags=["administrator"])


def _to_admin_user_row(u: User) -> AdminUserRow:
    return AdminUserRow(
        id=u.id,
        username=u.username,
        full_name=u.full_name,
        badge_number=u.badge_number,
        rank_title=u.rank_title,
        role=UserRole(u.role),
        is_active=u.is_active,
        failed_login_attempts=u.failed_login_attempts,
        last_login_at=u.last_login_at,
        created_at=u.created_at,
    )


@router.get("/dashboard", response_model=AdminDashboardResponse)
def get_admin_dashboard(
    _auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.SYSTEM_HEALTH_VIEW)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminDashboardResponse:
    """Return real system health, user metrics, and recent append-only audit logs."""
    total_users = int(db.execute(select(func.count(User.id))).scalar_one() or 0)
    active_officers = int(
        db.execute(
            select(func.count(User.id)).where(
                User.role == UserRole.INVESTIGATING_OFFICER.value,
                User.is_active.is_(True),
            )
        ).scalar_one()
        or 0
    )
    active_admins = int(
        db.execute(
            select(func.count(User.id)).where(
                User.role == UserRole.ADMINISTRATOR.value,
                User.is_active.is_(True),
            )
        ).scalar_one()
        or 0
    )
    inactive_users = int(
        db.execute(
            select(func.count(User.id)).where(User.is_active.is_(False))
        ).scalar_one()
        or 0
    )
    settings_count = int(
        db.execute(select(func.count(SystemSetting.key))).scalar_one() or 0
    )

    recent_users = db.execute(
        select(User).order_by(User.created_at.desc()).limit(6)
    ).scalars().all()
    recent_logs = db.execute(
        select(AuditLog).order_by(AuditLog.sequence_no.desc()).limit(12)
    ).scalars().all()

    _, db_status = check_database_connection(settings.database_url)
    effective_cfg = resolve_effective_model_settings(db, settings)
    local_ms = inspect_local_model_status(effective_cfg, include_discovered=False)
    model_status = (
        "available"
        if (local_ms.model_file_present and local_ms.active_model_valid_gguf and local_ms.hash_verified)
        else "not_installed"
    )

    return AdminDashboardResponse(
        total_users_count=total_users,
        active_officers_count=active_officers,
        active_admins_count=active_admins,
        inactive_users_count=inactive_users,
        audit_events_count=count_audit_logs(db),
        system_settings_count=settings_count,
        recent_users=[_to_admin_user_row(u) for u in recent_users],
        recent_audit_logs=[
            AuditLogEntryRow(
                id=entry.id,
                sequence_no=entry.sequence_no,
                actor_username=entry.actor_username,
                actor_role=entry.actor_role,
                action=entry.action,
                resource_type=entry.resource_type,
                resource_id=entry.resource_id,
                outcome=entry.outcome,
                entry_hash=entry.entry_hash,
                created_at=entry.created_at,
            )
            for entry in recent_logs
        ],
        system_readiness=SystemReadiness(
            offline_mode=effective_cfg.local_ai_offline_only,
            database_status=db_status,  # type: ignore[arg-type]
            model_status=model_status,
            active_model_filename=effective_cfg.active_model_filename,
            inactivity_timeout_minutes=settings.session_inactivity_timeout_minutes,
        ),
    )


@router.get("/users", response_model=list[AdminUserRow])
def list_users(
    _auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.USER_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> list[AdminUserRow]:
    """List all workstation accounts (Admin only)."""
    users = db.execute(select(User).order_by(User.created_at.desc())).scalars().all()
    return [_to_admin_user_row(u) for u in users]


@router.post("/users", response_model=AdminUserRow, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreateRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.USER_MANAGE)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminUserRow:
    """Provision a new Investigating Officer or Administrator account."""
    actor, _ = auth_ctx
    created = create_user_account(
        db,
        settings,
        actor=actor,
        username=payload.username,
        full_name=payload.full_name,
        password=payload.password,
        role=payload.role,
        badge_number=payload.badge_number,
        rank_title=payload.rank_title,
    )
    return _to_admin_user_row(created)


@router.patch("/users/{user_id}/status", response_model=AdminUserRow)
def update_user_status(
    user_id: uuid.UUID,
    payload: AdminUserStatusUpdate,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.USER_MANAGE)
    ),
    db: Session = Depends(get_db),
) -> AdminUserRow:
    """Enable or disable a workstation account."""
    actor, _ = auth_ctx
    updated = set_user_active_status(
        db,
        actor=actor,
        target_user_id=user_id,
        is_active=payload.is_active,
    )
    return _to_admin_user_row(updated)


@router.get("/audit-logs", response_model=list[AuditLogEntryRow])
def list_audit_logs(
    limit: int = 50,
    offset: int = 0,
    action: str | None = None,
    actor_username: str | None = None,
    outcome: str | None = None,
    case_id: uuid.UUID | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    _auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.AUDIT_VIEW_EXPORT)
    ),
    db: Session = Depends(get_db),
) -> list[AuditLogEntryRow]:
    """Read append-only audit log entries ordered newest first with optional filters."""
    entries = query_audit_logs(
        db,
        action=action,
        actor_username=actor_username,
        outcome=outcome,
        case_id=case_id,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    return [
        AuditLogEntryRow(
            id=entry.id,
            sequence_no=entry.sequence_no,
            actor_username=entry.actor_username,
            actor_role=entry.actor_role,
            action=entry.action,
            resource_type=entry.resource_type,
            resource_id=entry.resource_id,
            case_id=entry.case_id,
            outcome=entry.outcome,
            prev_entry_hash=entry.prev_entry_hash,
            entry_hash=entry.entry_hash,
            created_at=entry.created_at,
        )
        for entry in entries
    ]


@router.get("/audit-logs/verify", response_model=AuditChainVerificationResponse)
def verify_audit_logs(
    _auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.AUDIT_VIEW_EXPORT)
    ),
    db: Session = Depends(get_db),
) -> AuditChainVerificationResponse:
    """Verify full SHA-256 chain continuity across the append-only audit ledger."""
    res = verify_audit_log_chain(db)
    return AuditChainVerificationResponse(**res)


@router.post("/audit-logs/export", response_model=AuditExportResponse)
def export_admin_audit_logs(
    payload: AuditExportRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.AUDIT_VIEW_EXPORT)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuditExportResponse:
    """Export filtered audit logs as CSV or JSON with SHA-256 digest and audit record."""
    actor, _ = auth_ctx
    res = export_audit_logs(
        db,
        actor_id=actor.id,
        actor_username=actor.username,
        actor_role=actor.role,
        export_format=payload.export_format,
        action=payload.action,
        filter_actor=payload.actor_username,
        outcome=payload.outcome,
        case_id=payload.case_id,
        from_date=payload.from_date,
        to_date=payload.to_date,
        settings=settings,
    )
    return AuditExportResponse(**res)


@router.get("/models", response_model=LocalModelManagementResponse)
def list_local_models(
    _auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.MODEL_MANAGE)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LocalModelManagementResponse:
    """Discover local GGUF model files, validate headers/hashes, and report runtime readiness."""
    effective_cfg = resolve_effective_model_settings(db, settings)
    status_info = inspect_local_model_status(effective_cfg, include_discovered=True)
    return LocalModelManagementResponse(status=status_info, models=status_info.discovered_models)


@router.post("/models/select", response_model=LocalModelManagementResponse)
def select_active_local_model(
    payload: LocalModelSelectionRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.MODEL_MANAGE)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LocalModelManagementResponse:
    """Validate and activate a locally stored GGUF model with optional SHA-256 verification."""
    actor, _ = auth_ctx
    models_dir = Path(settings.local_models_dir)
    safe_path, path_err = resolve_safe_model_path(models_dir, payload.filename)
    if safe_path is None or path_err:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=path_err or "Invalid local GGUF model filename.",
        )
    if not safe_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Local GGUF model '{safe_path.name}' not found in '{models_dir}'.",
        )

    expected_sha = (payload.expected_sha256 or "").strip().lower()
    if expected_sha and not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="expected_sha256 must be a valid 64-character hexadecimal SHA-256 digest.",
        )
    artifact = inspect_model_artifact(
        safe_path,
        active_filename=safe_path.name,
        expected_sha256=expected_sha,
        fallback_license=settings.active_model_license,
    )
    if not artifact.is_valid_gguf:
        append_audit_log(
            db,
            actor_id=actor.id,
            actor_username=actor.username,
            actor_role=actor.role,
            action="ADMIN_MODEL_ACTIVATION_REJECTED",
            resource_type="local_model",
            resource_id=safe_path.name,
            outcome="denied",
            details={"reason": artifact.validation_error or "invalid_gguf"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=artifact.validation_error or "Invalid GGUF binary header.",
        )
    if not artifact.hash_verified:
        append_audit_log(
            db,
            actor_id=actor.id,
            actor_username=actor.username,
            actor_role=actor.role,
            action="ADMIN_MODEL_ACTIVATION_REJECTED",
            resource_type="local_model",
            resource_id=safe_path.name,
            outcome="denied",
            details={
                "reason": "sha256_mismatch",
                "actual_sha256": artifact.sha256,
                "expected_sha256": expected_sha,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=artifact.validation_error or "Model SHA-256 verification failed.",
        )

    for key, val_json, desc in (
        (
            "active_model_filename",
            {"filename": safe_path.name, "license_name": artifact.license_name},
            "Administrator-verified active offline GGUF model",
        ),
        (
            "expected_model_sha256",
            {"sha256": expected_sha},
            "Optional pinned SHA-256 checksum for active offline GGUF model",
        ),
    ):
        row = db.get(SystemSetting, key)
        if row is None:
            db.add(
                SystemSetting(
                    key=key,
                    value_json=val_json,
                    description=desc,
                    updated_by_id=actor.id,
                )
            )
        else:
            row.value_json = val_json
            row.description = desc
            row.updated_by_id = actor.id

    clear_loaded_model_cache()
    append_audit_log(
        db,
        actor_id=actor.id,
        actor_username=actor.username,
        actor_role=actor.role,
        action="ADMIN_MODEL_ACTIVATED",
        resource_type="local_model",
        resource_id=safe_path.name,
        outcome="success",
        details={
            "sha256": artifact.sha256,
            "license": artifact.license_name,
            "gguf_version": artifact.gguf_version,
            "architecture": artifact.architecture,
        },
    )
    db.commit()

    effective_cfg = resolve_effective_model_settings(db, settings)
    status_info = inspect_local_model_status(effective_cfg, include_discovered=True)
    return LocalModelManagementResponse(status=status_info, models=status_info.discovered_models)
