"""Authentication, initial setup, and session lock endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_auth_context_allow_locked
from app.core.config import Settings, get_settings
from app.core.rbac import ROLE_PERMISSIONS, UserRole
from app.db.session import check_database_connection, get_db, get_session_factory
from app.models.user import User, UserSession
from app.schemas.auth import (
    AuthResponse,
    BootstrapAdminRequest,
    LoginRequest,
    SessionStateResponse,
    SessionSummary,
    SetupStatusResponse,
    UnlockRequest,
    UserSummary,
)
from app.services.auth_service import (
    authenticate_user,
    bootstrap_initial_admin,
    lock_session,
    logout_session,
    requires_initial_setup,
    unlock_session,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _to_user_summary(user: User) -> UserSummary:
    role = UserRole(user.role)
    perms = sorted(p.value for p in ROLE_PERMISSIONS.get(role, frozenset()))
    return UserSummary(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        badge_number=user.badge_number,
        rank_title=user.rank_title,
        role=role,
        permissions=perms,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _to_session_summary(session: UserSession, settings: Settings) -> SessionSummary:
    return SessionSummary(
        session_id=session.id,
        is_locked=session.is_locked,
        inactivity_timeout_minutes=settings.session_inactivity_timeout_minutes,
        last_activity_at=session.last_activity_at,
        expires_at=session.expires_at,
    )


@router.get("/setup-status", response_model=SetupStatusResponse)
def get_setup_status(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SetupStatusResponse:
    """Check whether the workstation requires initial administrator creation."""
    db_override = request.app.dependency_overrides.get(get_db)
    if db_override is not None:
        gen = db_override()
        db = next(gen)
        try:
            needs_setup = requires_initial_setup(db)
        finally:
            try:
                next(gen)
            except StopIteration:
                pass
        return SetupStatusResponse(
            requires_initial_setup=needs_setup,
            database_status="connected",
            offline_mode=settings.local_ai_offline_only,
        )

    db_ok, db_status = check_database_connection(settings.database_url)
    if not db_ok:
        return SetupStatusResponse(
            requires_initial_setup=False,
            database_status=db_status,  # type: ignore[arg-type]
            offline_mode=settings.local_ai_offline_only,
        )

    session_local = get_session_factory(settings.database_url)
    with session_local() as db:
        needs_setup = requires_initial_setup(db)

    return SetupStatusResponse(
        requires_initial_setup=needs_setup,
        database_status="connected",
        offline_mode=settings.local_ai_offline_only,
    )


@router.post(
    "/bootstrap-admin",
    response_model=UserSummary,
    status_code=status.HTTP_201_CREATED,
)
def post_bootstrap_admin(
    payload: BootstrapAdminRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserSummary:
    """Provision the initial Administrator account only when zero users exist."""
    admin = bootstrap_initial_admin(
        db,
        settings,
        username=payload.username,
        full_name=payload.full_name,
        password=payload.password,
        badge_number=payload.badge_number,
        rank_title=payload.rank_title,
    )
    return _to_user_summary(admin)


@router.post("/login", response_model=AuthResponse)
def post_login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate credentials and issue an auditable session token."""
    user, session, raw_token = authenticate_user(
        db,
        settings,
        username=payload.username,
        password=payload.password,
    )
    return AuthResponse(
        access_token=raw_token,
        user=_to_user_summary(user),
        session=_to_session_summary(session, settings),
    )


@router.get("/session", response_model=SessionStateResponse)
def get_session_state(
    auth_ctx: tuple[User, UserSession] = Depends(get_auth_context_allow_locked),
    settings: Settings = Depends(get_settings),
) -> SessionStateResponse:
    """Return current user and lock state for session restoration."""
    user, session = auth_ctx
    return SessionStateResponse(
        user=_to_user_summary(user),
        session=_to_session_summary(session, settings),
    )


@router.post("/lock", response_model=SessionStateResponse)
def post_lock_session(
    auth_ctx: tuple[User, UserSession] = Depends(get_auth_context_allow_locked),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionStateResponse:
    """Immediately lock the workstation session."""
    user, session = auth_ctx
    updated = lock_session(db, user, session)
    return SessionStateResponse(
        user=_to_user_summary(user),
        session=_to_session_summary(updated, settings),
    )


@router.post("/unlock", response_model=SessionStateResponse)
def post_unlock_session(
    payload: UnlockRequest,
    auth_ctx: tuple[User, UserSession] = Depends(get_auth_context_allow_locked),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionStateResponse:
    """Verify current user's password to unlock a locked session."""
    user, session = auth_ctx
    updated = unlock_session(db, user, session, payload.password)
    return SessionStateResponse(
        user=_to_user_summary(user),
        session=_to_session_summary(updated, settings),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def post_logout(
    auth_ctx: tuple[User, UserSession] = Depends(get_auth_context_allow_locked),
    db: Session = Depends(get_db),
) -> None:
    """Revoke the active workstation session."""
    user, session = auth_ctx
    logout_session(db, user, session)
