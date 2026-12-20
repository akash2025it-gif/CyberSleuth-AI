"""Authentication, initial setup, and session lock endpoints."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_auth_context_allow_locked
from app.core.config import Settings, get_settings
from app.core.rate_limit import login_rate_limiter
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
from app.services.audit_service import append_audit_log
from app.services.auth_service import (
    authenticate_user,
    bootstrap_initial_admin,
    create_judge_demo_session,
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
    x_setup_token: str | None = Header(default=None, alias="X-Setup-Token"),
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
        setup_token=x_setup_token or payload.setup_token,
    )
    return _to_user_summary(admin)


@router.post("/login", response_model=AuthResponse)
def post_login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate credentials, enforce rate limiting, and issue token + HttpOnly cookie."""
    client_ip = (request.client.host if request.client else None) or "unknown"
    rate_key = f"{client_ip}:{payload.username.strip().lower()}"
    allowed, retry_after = login_rate_limiter.check_and_record(
        rate_key,
        max_attempts=settings.login_rate_limit_max_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    if not allowed:
        append_audit_log(
            db,
            actor_id=None,
            actor_username=payload.username.strip().lower() or "unknown",
            actor_role="anonymous",
            action="AUTH_LOGIN_RATE_LIMITED",
            resource_type="user_session",
            outcome="denied",
            details={"client_ip": client_ip, "retry_after_seconds": retry_after},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )

    user, session, raw_token = authenticate_user(
        db,
        settings,
        username=payload.username,
        password=payload.password,
    )
    login_rate_limiter.reset_key(rate_key)

    max_age = settings.session_absolute_timeout_hours * 3600
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=raw_token,
        max_age=max_age,
        path="/api",
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=secrets.token_urlsafe(32),
        max_age=max_age,
        path="/",
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return AuthResponse(
        access_token=raw_token,
        user=_to_user_summary(user),
        session=_to_session_summary(session, settings),
    )


@router.post("/judge-demo", response_model=AuthResponse)
def post_judge_demo_login(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Create an isolated Investigating Officer demo session with synthetic UPI fraud data."""
    client_ip = (request.client.host if request.client else None) or "unknown"
    rate_key = f"judge_demo:{client_ip}"
    allowed, retry_after = login_rate_limiter.check_and_record(
        rate_key,
        max_attempts=settings.login_rate_limit_max_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many demo session requests. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user, session, raw_token = create_judge_demo_session(db, settings)
    max_age = settings.session_absolute_timeout_hours * 3600
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=raw_token,
        max_age=max_age,
        path="/api",
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=secrets.token_urlsafe(32),
        max_age=max_age,
        path="/",
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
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
    response: Response,
    auth_ctx: tuple[User, UserSession] = Depends(get_auth_context_allow_locked),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Revoke the active workstation session and clear browser session cookies."""
    user, session = auth_ctx
    logout_session(db, user, session)
    response.delete_cookie(key=settings.auth_cookie_name, path="/api")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")
