"""FastAPI authentication and RBAC dependencies enforced on every protected route."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rbac import Permission, UserRole, role_has_permission
from app.db.session import get_db
from app.models.user import User, UserSession
from app.services.audit_service import append_audit_log
from app.services.auth_service import validate_session_token

_bearer_scheme = HTTPBearer(auto_error=False)


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> tuple[User, UserSession]:
    """Validate Bearer token and enforce unlocked active session."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )
    return validate_session_token(
        db,
        settings,
        credentials.credentials,
        allow_locked=False,
        touch_activity=True,
    )


def get_auth_context_allow_locked(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> tuple[User, UserSession]:
    """Validate Bearer token while permitting locked sessions (for unlock/status/logout)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )
    return validate_session_token(
        db,
        settings,
        credentials.credentials,
        allow_locked=True,
        touch_activity=False,
    )


def require_permission(
    permission: Permission,
) -> Callable[[Request, tuple[User, UserSession], Session], tuple[User, UserSession]]:
    """Dependency factory enforcing backend RBAC and auditing denied attempts."""

    def _dependency(
        request: Request,
        auth_ctx: tuple[User, UserSession] = Depends(get_auth_context),
        db: Session = Depends(get_db),
    ) -> tuple[User, UserSession]:
        user, _session = auth_ctx
        try:
            role = UserRole(user.role)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unrecognized role assignment.",
            ) from exc

        if not role_has_permission(role, permission):
            append_audit_log(
                db,
                actor_id=user.id,
                actor_username=user.username,
                actor_role=user.role,
                action="RBAC_ACCESS_DENIED",
                resource_type="endpoint",
                resource_id=request.url.path,
                outcome="denied",
                details={"required_permission": permission.value},
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role.value}' is not authorized for '{permission.value}'.",
            )

        return auth_ctx

    return _dependency
