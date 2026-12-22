"""Authentication, session management, inactivity locking, and initial setup service."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rbac import UserRole
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.models.user import User, UserSession
from app.services.audit_service import append_audit_log

# Ephemeral fallback only for non-production local runs when .env lacks SESSION_SECRET_KEY.
_DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


def _as_utc(dt: datetime | None) -> datetime | None:
    """Normalize naive datetimes (e.g. from SQLite tests) to UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def resolve_session_secret(settings: Settings) -> str:
    """Resolve session HMAC key, failing closed in production if unconfigured."""
    if settings.session_secret_key:
        return settings.session_secret_key
    if settings.app_env == "production":
        raise RuntimeError("SESSION_SECRET_KEY must be configured in production.")
    return _DEV_EPHEMERAL_SECRET


def validate_password_policy(password: str) -> None:
    """Enforce baseline workstation password strength."""
    if len(password) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be at least 10 characters long.",
        )
    has_upper = any(ch.isupper() for ch in password)
    has_lower = any(ch.islower() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    if not (has_upper and has_lower and has_digit):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must include uppercase, lowercase, and numeric characters.",
        )


def requires_initial_setup(db: Session) -> bool:
    """Return True iff no Administrator account exists in the database yet."""
    admin_count = (
        db.execute(
            select(func.count(User.id)).where(User.role == UserRole.ADMINISTRATOR.value)
        ).scalar_one()
        or 0
    )
    return int(admin_count) == 0


def bootstrap_initial_admin(
    db: Session,
    settings: Settings,
    *,
    username: str,
    full_name: str,
    password: str,
    badge_number: str | None = None,
    rank_title: str | None = None,
    setup_token: str | None = None,
) -> User:
    """Provision the very first Administrator account when the database has zero users."""
    if not requires_initial_setup(db):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Initial administrator setup has already been completed.",
        )

    expected_token = (settings.initial_setup_token or "").strip()
    if settings.deployment_mode == "web" or expected_token:
        provided = (setup_token or "").strip()
        if not expected_token or not provided or not secrets.compare_digest(provided, expected_token):
            append_audit_log(
                db,
                actor_id=None,
                actor_username=username.strip().lower() or "anonymous",
                actor_role="anonymous",
                action="BOOTSTRAP_ADMIN_DENIED",
                resource_type="user",
                outcome="denied",
                details={"reason": "invalid_or_missing_setup_token"},
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Valid initial setup token is required for administrator provisioning.",
            )

    validate_password_policy(password)
    clean_username = username.strip().lower()
    if len(clean_username) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must be at least 3 characters.",
        )

    admin = User(
        username=clean_username,
        full_name=full_name.strip(),
        badge_number=badge_number.strip() if badge_number else None,
        rank_title=rank_title.strip() if rank_title else "System Administrator",
        role=UserRole.ADMINISTRATOR.value,
        password_hash=hash_password(password, rounds=settings.bcrypt_rounds),
        is_active=True,
    )
    db.add(admin)
    db.flush()

    append_audit_log(
        db,
        actor_id=admin.id,
        actor_username=admin.username,
        actor_role=admin.role,
        action="BOOTSTRAP_ADMIN_CREATED",
        resource_type="user",
        resource_id=str(admin.id),
        outcome="success",
        details={"full_name": admin.full_name},
    )
    db.commit()
    db.refresh(admin)
    return admin


DEFAULT_DEMO_EMAIL = "judge@cybersleuth.ai"
DEFAULT_DEMO_PASSWORD = "CyberSleuth@Demo2026"


def ensure_default_demo_officer(db: Session, settings: Settings) -> User:
    """
    Idempotently ensure the dedicated synthetic-data demo Investigating Officer exists
    with restricted IO permissions (never Administrator) and a seeded synthetic demo case.
    Never overwrites existing admin accounts or resets the database.
    """
    from app.services.sample_scenario_service import create_or_get_sample_upi_fraud_case

    demo_user = db.execute(
        select(User).where(User.username == DEFAULT_DEMO_EMAIL)
    ).scalar_one_or_none()

    if demo_user is None:
        demo_user = User(
            username=DEFAULT_DEMO_EMAIL,
            full_name="Judge Evaluator (Synthetic Demo)",
            badge_number="DEMO-JUDGE-01",
            rank_title="Synthetic Demo Investigating Officer",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password(DEFAULT_DEMO_PASSWORD, rounds=settings.bcrypt_rounds),
            is_active=True,
        )
        db.add(demo_user)
        db.flush()
        append_audit_log(
            db,
            actor_id=demo_user.id,
            actor_username=demo_user.username,
            actor_role=demo_user.role,
            action="DEFAULT_DEMO_ACCOUNT_SEEDED",
            resource_type="user",
            resource_id=str(demo_user.id),
            outcome="success",
            details={"synthetic_demo_only": True, "role": demo_user.role},
        )
        db.commit()
        db.refresh(demo_user)
    elif demo_user.role != UserRole.INVESTIGATING_OFFICER.value:
        demo_user.role = UserRole.INVESTIGATING_OFFICER.value
        db.commit()
        db.refresh(demo_user)

    create_or_get_sample_upi_fraud_case(db, officer=demo_user, settings=settings)
    return demo_user


def authenticate_user(
    db: Session,
    settings: Settings,
    *,
    username: str,
    password: str,
) -> tuple[User, UserSession, str]:
    """Authenticate username/password and issue a server-tracked session."""
    clean_username = username.strip().lower()
    now = datetime.now(timezone.utc)

    if clean_username == DEFAULT_DEMO_EMAIL:
        ensure_default_demo_officer(db, settings)

    user = db.execute(
        select(User).where(User.username == clean_username)
    ).scalar_one_or_none()

    if user is None:
        append_audit_log(
            db,
            actor_id=None,
            actor_username=clean_username or "unknown",
            actor_role="anonymous",
            action="AUTH_LOGIN_FAILED",
            resource_type="session",
            outcome="failure",
            details={"reason": "invalid_credentials"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    if not user.is_active:
        append_audit_log(
            db,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            action="AUTH_LOGIN_BLOCKED",
            resource_type="session",
            outcome="failure",
            details={"reason": "account_inactive"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact your Police Administrator.",
        )

    locked_until = _as_utc(user.locked_until)
    if locked_until is not None and locked_until > now:
        append_audit_log(
            db,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            action="AUTH_LOGIN_BLOCKED",
            resource_type="session",
            outcome="failure",
            details={"reason": "temporary_lockout"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account temporarily locked due to repeated failed attempts. Try again later.",
        )

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.max_failed_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.account_lockout_minutes)
        append_audit_log(
            db,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            action="AUTH_LOGIN_FAILED",
            resource_type="session",
            outcome="failure",
            details={
                "reason": "invalid_password",
                "failed_attempts": user.failed_login_attempts,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    # Reset failure counters on valid authentication
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    raw_token = generate_session_token()
    secret = resolve_session_secret(settings)
    token_hash = hash_session_token(raw_token, secret)

    session = UserSession(
        user_id=user.id,
        token_hash=token_hash,
        is_locked=False,
        last_activity_at=now,
        expires_at=now + timedelta(hours=settings.session_absolute_timeout_hours),
    )
    db.add(session)
    db.flush()

    append_audit_log(
        db,
        actor_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="session",
        resource_id=str(session.id),
        outcome="success",
    )
    db.commit()
    db.refresh(user)
    db.refresh(session)
    return user, session, raw_token


def create_judge_demo_session(
    db: Session,
    settings: Settings,
) -> tuple[User, UserSession, str]:
    """Provision an isolated Investigating Officer demo user, session, and synthetic UPI case."""
    import secrets
    from app.services.sample_scenario_service import create_or_get_sample_upi_fraud_case

    now = datetime.now(timezone.utc)
    suffix = secrets.token_hex(4)
    username = f"judge_demo_{suffix}"
    ephemeral_secret = secrets.token_urlsafe(32)

    demo_user = User(
        username=username,
        full_name=f"Hackathon Judge ({suffix.upper()})",
        badge_number=f"DEMO-{suffix.upper()}",
        rank_title="Judge Evaluator (Synthetic IO)",
        role=UserRole.INVESTIGATING_OFFICER.value,
        password_hash=hash_password(ephemeral_secret, rounds=settings.bcrypt_rounds),
        is_active=True,
        last_login_at=now,
    )
    db.add(demo_user)
    db.flush()

    raw_token = generate_session_token()
    secret = resolve_session_secret(settings)
    token_hash = hash_session_token(raw_token, secret)

    session = UserSession(
        user_id=demo_user.id,
        token_hash=token_hash,
        is_locked=False,
        last_activity_at=now,
        expires_at=now + timedelta(hours=settings.session_absolute_timeout_hours),
    )
    db.add(session)
    db.flush()

    append_audit_log(
        db,
        actor_id=demo_user.id,
        actor_username=demo_user.username,
        actor_role=demo_user.role,
        action="JUDGE_DEMO_SESSION_STARTED",
        resource_type="session",
        resource_id=str(session.id),
        outcome="success",
        details={"synthetic_demo_only": True, "role": demo_user.role},
    )
    db.commit()
    db.refresh(demo_user)
    db.refresh(session)

    # Pre-seed the isolated synthetic UPI fraud case for immediate judge exploration.
    create_or_get_sample_upi_fraud_case(db, officer=demo_user, settings=settings)
    return demo_user, session, raw_token


def validate_session_token(
    db: Session,
    settings: Settings,
    raw_token: str,
    *,
    allow_locked: bool = False,
    touch_activity: bool = True,
) -> tuple[User, UserSession]:
    """Validate Bearer token, enforce expiry, and enforce backend inactivity lock."""
    secret = resolve_session_secret(settings)
    token_hash = hash_session_token(raw_token, secret)
    now = datetime.now(timezone.utc)

    session = db.execute(
        select(UserSession).where(UserSession.token_hash == token_hash)
    ).scalar_one_or_none()

    if session is None or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication session is invalid or has been signed out.",
        )

    expires_at = _as_utc(session.expires_at)
    if expires_at is None or expires_at <= now:
        session.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        session.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable or inactive.",
        )

    last_activity = _as_utc(session.last_activity_at) or now
    inactivity_limit = timedelta(minutes=settings.session_inactivity_timeout_minutes)
    if not session.is_locked and (now - last_activity) >= inactivity_limit:
        session.is_locked = True
        append_audit_log(
            db,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            action="AUTH_SESSION_AUTO_LOCKED",
            resource_type="session",
            resource_id=str(session.id),
            outcome="success",
            details={"inactivity_minutes": settings.session_inactivity_timeout_minutes},
        )
        db.commit()

    if session.is_locked and not allow_locked:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Workstation session is locked due to inactivity. Re-authenticate to unlock.",
        )

    if touch_activity and not session.is_locked:
        session.last_activity_at = now
        db.commit()

    return user, session


def lock_session(db: Session, user: User, session: UserSession) -> UserSession:
    """Lock an active session immediately."""
    session.is_locked = True
    append_audit_log(
        db,
        actor_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        action="AUTH_SESSION_LOCKED",
        resource_type="session",
        resource_id=str(session.id),
        outcome="success",
    )
    db.commit()
    db.refresh(session)
    return session


def unlock_session(
    db: Session,
    user: User,
    session: UserSession,
    password: str,
) -> UserSession:
    """Verify user password to unlock a locked session."""
    if not verify_password(password, user.password_hash):
        append_audit_log(
            db,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            action="AUTH_SESSION_UNLOCK_FAILED",
            resource_type="session",
            resource_id=str(session.id),
            outcome="failure",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Session remains locked.",
        )

    session.is_locked = False
    session.last_activity_at = datetime.now(timezone.utc)
    append_audit_log(
        db,
        actor_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        action="AUTH_SESSION_UNLOCKED",
        resource_type="session",
        resource_id=str(session.id),
        outcome="success",
    )
    db.commit()
    db.refresh(session)
    return session


def logout_session(db: Session, user: User, session: UserSession) -> None:
    """Revoke the current session and record logout in audit_logs."""
    session.revoked_at = datetime.now(timezone.utc)
    append_audit_log(
        db,
        actor_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        action="AUTH_LOGOUT",
        resource_type="session",
        resource_id=str(session.id),
        outcome="success",
    )
    db.commit()


def create_user_account(
    db: Session,
    settings: Settings,
    *,
    actor: User,
    username: str,
    full_name: str,
    password: str,
    role: UserRole,
    badge_number: str | None = None,
    rank_title: str | None = None,
) -> User:
    """Create an Investigating Officer or Administrator account (Admin only)."""
    clean_username = username.strip().lower()
    if len(clean_username) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must be at least 3 characters.",
        )
    validate_password_policy(password)

    existing = db.execute(
        select(User).where(User.username == clean_username)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{clean_username}' already exists.",
        )

    new_user = User(
        username=clean_username,
        full_name=full_name.strip(),
        badge_number=badge_number.strip() if badge_number else None,
        rank_title=rank_title.strip() if rank_title else None,
        role=role.value,
        password_hash=hash_password(password, rounds=settings.bcrypt_rounds),
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    append_audit_log(
        db,
        actor_id=actor.id,
        actor_username=actor.username,
        actor_role=actor.role,
        action="ADMIN_USER_CREATED",
        resource_type="user",
        resource_id=str(new_user.id),
        outcome="success",
        details={"username": new_user.username, "role": new_user.role},
    )
    db.commit()
    db.refresh(new_user)
    return new_user


def set_user_active_status(
    db: Session,
    *,
    actor: User,
    target_user_id: uuid.UUID,
    is_active: bool,
) -> User:
    """Enable or disable a user account, revoking sessions on deactivation."""
    if actor.id == target_user_id and not is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate their own active account.",
        )

    target = db.get(User, target_user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    target.is_active = is_active
    now = datetime.now(timezone.utc)
    if not is_active:
        active_sessions = db.execute(
            select(UserSession).where(
                UserSession.user_id == target.id,
                UserSession.revoked_at.is_(None),
            )
        ).scalars()
        for sess in active_sessions:
            sess.revoked_at = now

    append_audit_log(
        db,
        actor_id=actor.id,
        actor_username=actor.username,
        actor_role=actor.role,
        action="ADMIN_USER_STATUS_UPDATED",
        resource_type="user",
        resource_id=str(target.id),
        outcome="success",
        details={"target_username": target.username, "is_active": is_active},
    )
    db.commit()
    db.refresh(target)
    return target
