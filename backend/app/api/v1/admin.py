"""Administrator-only API endpoints (strictly blocked for Investigating Officers)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
    AuditLogEntryRow,
    SystemReadiness,
)
from app.services.audit_service import count_audit_logs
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
    model_path = settings.local_models_dir / settings.active_model_filename
    model_status = "available" if model_path.is_file() else "not_installed"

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
            offline_mode=settings.local_ai_offline_only,
            database_status=db_status,  # type: ignore[arg-type]
            model_status=model_status,
            active_model_filename=settings.active_model_filename,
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
    _auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.AUDIT_VIEW_EXPORT)
    ),
    db: Session = Depends(get_db),
) -> list[AuditLogEntryRow]:
    """Read append-only audit log entries ordered newest first."""
    safe_limit = max(1, min(limit, 200))
    entries = db.execute(
        select(AuditLog).order_by(AuditLog.sequence_no.desc()).limit(safe_limit)
    ).scalars().all()
    return [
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
        for entry in entries
    ]
