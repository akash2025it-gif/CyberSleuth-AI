"""Role definitions and backend RBAC permission matrix."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    """Authoritative CyberSleuth AI application roles."""

    INVESTIGATING_OFFICER = "investigating_officer"
    ADMINISTRATOR = "administrator"


class Permission(StrEnum):
    """Granular backend-enforced permissions separating IO and Admin duties."""

    # Investigating Officer capabilities
    CASE_MANAGE = "case:manage"
    EVIDENCE_OPERATIONS = "evidence:operations"
    EVIDENCE_OCR = "evidence:ocr"
    INTELLIGENCE_ANALYSIS = "intelligence:analysis"
    INVESTIGATION_CHAT = "investigation:chat"
    DOCUMENT_GENERATION = "document:generation"

    # Administrator capabilities
    USER_MANAGE = "admin:users"
    AUDIT_VIEW_EXPORT = "admin:audit"
    DATA_ANONYMISATION = "admin:anonymise"
    MODEL_MANAGE = "admin:models"
    SYSTEM_CONFIG = "admin:config"
    SYSTEM_HEALTH_VIEW = "admin:health"


ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.INVESTIGATING_OFFICER: frozenset(
        {
            Permission.CASE_MANAGE,
            Permission.EVIDENCE_OPERATIONS,
            Permission.EVIDENCE_OCR,
            Permission.INTELLIGENCE_ANALYSIS,
            Permission.INVESTIGATION_CHAT,
            Permission.DOCUMENT_GENERATION,
        }
    ),
    UserRole.ADMINISTRATOR: frozenset(
        {
            Permission.USER_MANAGE,
            Permission.AUDIT_VIEW_EXPORT,
            Permission.DATA_ANONYMISATION,
            Permission.MODEL_MANAGE,
            Permission.SYSTEM_CONFIG,
            Permission.SYSTEM_HEALTH_VIEW,
        }
    ),
}


def role_has_permission(role: UserRole, permission: Permission) -> bool:
    """Return True iff the role is explicitly granted the requested permission."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
