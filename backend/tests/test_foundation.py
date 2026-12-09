"""Milestone 1 foundation tests: config, security, RBAC, ORM metadata, and health."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.core.config import Settings
from app.core.rbac import Permission, UserRole, role_has_permission
from app.core.security import (
    compute_audit_entry_hash,
    compute_file_sha256,
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.db.base import Base
from app.main import create_app
from app.models.case import Case, CaseStatus
from app.models.user import User


def test_default_settings_never_hardcode_credentials() -> None:
    settings = Settings(_env_file=None)
    assert settings.database_url == ""
    assert settings.session_secret_key == ""
    assert settings.session_inactivity_timeout_minutes == 30
    assert settings.local_ai_offline_only is True


def test_bcrypt_password_roundtrip_and_failure() -> None:
    hashed = hash_password("Investigator#2026!", rounds=10)
    assert hashed != "Investigator#2026!"
    assert verify_password("Investigator#2026!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("", hashed) is False


def test_session_token_hashing_and_sha256_integrity(tmp_path: Path) -> None:
    raw = generate_session_token()
    assert len(raw) >= 48
    digest_a = hash_session_token(raw, "test-secret-key")
    digest_b = hash_session_token(raw, "test-secret-key")
    assert digest_a == digest_b
    assert len(digest_a) == 64

    evidence = tmp_path / "sample_cdr.csv"
    content = b"calling,called,duration\n9876543210,9123456789,45\n"
    evidence.write_bytes(content)

    computed = compute_file_sha256(evidence)
    assert computed == hashlib.sha256(content).hexdigest()
    # Read-only verification must leave original bytes untouched
    assert evidence.read_bytes() == content


def test_rbac_strict_separation_between_io_and_admin() -> None:
    # Investigating Officer permissions
    assert role_has_permission(UserRole.INVESTIGATING_OFFICER, Permission.CASE_MANAGE)
    assert role_has_permission(UserRole.INVESTIGATING_OFFICER, Permission.INVESTIGATION_CHAT)
    assert role_has_permission(UserRole.INVESTIGATING_OFFICER, Permission.DOCUMENT_GENERATION)
    assert not role_has_permission(UserRole.INVESTIGATING_OFFICER, Permission.USER_MANAGE)
    assert not role_has_permission(UserRole.INVESTIGATING_OFFICER, Permission.AUDIT_VIEW_EXPORT)

    # Administrator must not access investigation chat, parsing, OCR, or doc generation
    assert role_has_permission(UserRole.ADMINISTRATOR, Permission.USER_MANAGE)
    assert role_has_permission(UserRole.ADMINISTRATOR, Permission.AUDIT_VIEW_EXPORT)
    assert role_has_permission(UserRole.ADMINISTRATOR, Permission.DATA_ANONYMISATION)
    assert not role_has_permission(UserRole.ADMINISTRATOR, Permission.INVESTIGATION_CHAT)
    assert not role_has_permission(UserRole.ADMINISTRATOR, Permission.EVIDENCE_OPERATIONS)
    assert not role_has_permission(UserRole.ADMINISTRATOR, Permission.EVIDENCE_OCR)
    assert not role_has_permission(UserRole.ADMINISTRATOR, Permission.DOCUMENT_GENERATION)


def test_orm_tables_and_case_creation(db_session) -> None:
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    expected = {
        "users",
        "user_sessions",
        "cases",
        "case_activities",
        "case_conversation_messages",
        "case_indicators",
        "evidence_files",
        "evidence_processing_jobs",
        "evidence_rejected_rows",
        "cdr_records",
        "ipdr_records",
        "caf_records",
        "bank_transactions",
        "document_extracts",
        "audit_logs",
        "system_settings",
    }
    assert expected.issubset(tables)
    assert expected.issubset(set(Base.metadata.tables.keys()))

    officer = User(
        username="io_test_01",
        full_name="Inspector Test Officer",
        role=UserRole.INVESTIGATING_OFFICER.value,
        password_hash=hash_password("TempPass#123", rounds=10),
    )
    db_session.add(officer)
    db_session.commit()

    case = Case(
        crime_number="CR-2026-001",
        incident_date=date(2026, 11, 15),
        police_station="Cyber Crime PS",
        district="Chennai",
        title="Synthetic UPI Fraud Probe",
        description="Initial case shell created in foundation test.",
        status=CaseStatus.OPEN.value,
        assigned_officer_id=officer.id,
        created_by_id=officer.id,
        evidence_folder_path=None,
    )
    db_session.add(case)
    db_session.commit()
    db_session.refresh(case)
    assert case.evidence_folder_path is None
    assert case.reopened_count == 0


def test_audit_hash_chain_is_deterministic() -> None:
    ts = datetime(2026, 12, 7, 16, 0, tzinfo=timezone.utc).isoformat()
    h1 = compute_audit_entry_hash(
        sequence_no=1,
        prev_entry_hash="0" * 64,
        actor_username="admin",
        action="USER_CREATED",
        resource_type="user",
        resource_id="u-1",
        outcome="success",
        created_at_iso=ts,
        details_canonical='{"role":"investigating_officer"}',
    )
    h2 = compute_audit_entry_hash(
        sequence_no=1,
        prev_entry_hash="0" * 64,
        actor_username="admin",
        action="USER_CREATED",
        resource_type="user",
        resource_id="u-1",
        outcome="success",
        created_at_iso=ts,
        details_canonical='{"role":"investigating_officer"}',
    )
    assert h1 == h2
    assert len(h1) == 64


def test_health_endpoint_honestly_reports_unconfigured_db(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    from app.core.config import get_settings

    get_settings.cache_clear()
    app = create_app()
    client = TestClient(app)

    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "CyberSleuth AI"
    assert body["offline_mode"] is True
    assert body["database_status"] == "not_configured"
    assert body["status"] == "degraded"
    get_settings.cache_clear()
