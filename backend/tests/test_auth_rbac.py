"""Milestone 2 authentication, session lock, RBAC, and dashboard API tests."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.audit import AuditLog
from app.models.case import Case, CaseActivity, CaseStatus
from app.models.user import User, UserSession


@pytest.fixture()
def api_client():
    """Provide FastAPI TestClient backed by an isolated in-memory SQLite DB."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = create_app()
    test_settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="test-secret-key-for-hmac-session-hashing-only",
        session_inactivity_timeout_minutes=30,
        bcrypt_rounds=10,
    )

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as client:
        yield client, TestingSession

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_bootstrap_initial_admin_and_login_flow(api_client) -> None:
    client, _ = api_client

    status_resp = client.get("/api/v1/auth/setup-status")
    assert status_resp.status_code == 200
    assert status_resp.json()["requires_initial_setup"] is True

    # Bootstrap initial admin
    boot_resp = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "chief_admin",
            "full_name": "Chief System Admin",
            "password": "AdminPass#2026",
            "badge_number": "ADM-01",
        },
    )
    assert boot_resp.status_code == 201
    assert boot_resp.json()["role"] == UserRole.ADMINISTRATOR.value

    # Second bootstrap must be rejected (409 Conflict)
    second_boot = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "rogue_admin",
            "full_name": "Rogue",
            "password": "AdminPass#2026",
        },
    )
    assert second_boot.status_code == 409

    # Valid login succeeds
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "chief_admin", "password": "AdminPass#2026"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["username"] == "chief_admin"
    assert body["session"]["is_locked"] is False
    assert body["session"]["inactivity_timeout_minutes"] == 30


def test_invalid_login_and_account_lockout(api_client) -> None:
    client, _ = api_client

    client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "admin_one",
            "full_name": "Admin One",
            "password": "StrongPass#2026",
        },
    )

    for _ in range(5):
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "admin_one", "password": "WrongPassword!"},
        )
        assert resp.status_code == 401

    # 6th attempt even with right password is temporarily locked (423)
    locked_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "admin_one", "password": "StrongPass#2026"},
    )
    assert locked_resp.status_code == 423


def test_session_inactivity_lock_unlock_and_logout(api_client) -> None:
    client, SessionLocal = api_client

    client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "admin_lock",
            "full_name": "Admin Lock Test",
            "password": "LockPass#2026",
        },
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"username": "admin_lock", "password": "LockPass#2026"},
    ).json()["access_token"]

    headers = {"Authorization": f"Bearer {token}"}

    # Simulate 31 minutes of inactivity in DB
    with SessionLocal() as db:
        sess = db.execute(select(UserSession)).scalar_one()
        sess.last_activity_at = datetime.now(timezone.utc) - timedelta(minutes=31)
        db.commit()

    # Protected route must reject with 423 Locked
    dash_resp = client.get("/api/v1/admin/dashboard", headers=headers)
    assert dash_resp.status_code == 423

    # Wrong unlock password rejected
    bad_unlock = client.post(
        "/api/v1/auth/unlock",
        headers=headers,
        json={"password": "Incorrect!"},
    )
    assert bad_unlock.status_code == 401

    # Valid unlock restores session
    good_unlock = client.post(
        "/api/v1/auth/unlock",
        headers=headers,
        json={"password": "LockPass#2026"},
    )
    assert good_unlock.status_code == 200
    assert good_unlock.json()["session"]["is_locked"] is False

    # Protected route works again
    assert client.get("/api/v1/admin/dashboard", headers=headers).status_code == 200

    # Logout revokes token
    logout_resp = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 204
    assert client.get("/api/v1/admin/dashboard", headers=headers).status_code == 401


def test_strict_rbac_isolation_and_real_dashboards(api_client) -> None:
    client, SessionLocal = api_client

    # Unauthenticated access rejected
    assert client.get("/api/v1/io/command-centre").status_code == 401
    assert client.get("/api/v1/admin/dashboard").status_code == 401

    # Provision Admin
    client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "sys_admin",
            "full_name": "System Admin",
            "password": "AdminPass#2026",
        },
    )
    admin_token = client.post(
        "/api/v1/auth/login",
        json={"username": "sys_admin", "password": "AdminPass#2026"},
    ).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Admin CANNOT access IO Command Centre
    io_blocked = client.get("/api/v1/io/command-centre", headers=admin_headers)
    assert io_blocked.status_code == 403

    # Admin creates Investigating Officer
    create_io = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "username": "io_kavitha",
            "full_name": "Inspector Kavitha R",
            "password": "OfficerPass#2026",
            "role": "investigating_officer",
            "badge_number": "TN-CYB-104",
            "rank_title": "Inspector of Police",
        },
    )
    assert create_io.status_code == 201
    io_id = create_io.json()["id"]

    # IO logs in
    io_token = client.post(
        "/api/v1/auth/login",
        json={"username": "io_kavitha", "password": "OfficerPass#2026"},
    ).json()["access_token"]
    io_headers = {"Authorization": f"Bearer {io_token}"}

    # IO CANNOT access Admin endpoints
    assert client.get("/api/v1/admin/dashboard", headers=io_headers).status_code == 403
    assert client.get("/api/v1/admin/users", headers=io_headers).status_code == 403
    assert client.get("/api/v1/admin/audit-logs", headers=io_headers).status_code == 403

    # Empty IO Command Centre returns honest zero counts
    empty_cc = client.get("/api/v1/io/command-centre", headers=io_headers)
    assert empty_cc.status_code == 200
    assert empty_cc.json()["active_investigations_count"] == 0
    assert empty_cc.json()["recent_cases"] == []

    # Add a real case in DB and verify IO Command Centre reflects real DB data
    with SessionLocal() as db:
        officer = db.execute(select(User).where(User.username == "io_kavitha")).scalar_one()
        case = Case(
            crime_number="CR-2026-019",
            incident_date=date(2026, 12, 1),
            police_station="Chennai Cyber PS",
            district="Chennai",
            title="Synthetic Sim-Swap Probe",
            description="Real DB case row for Milestone 2 test.",
            status=CaseStatus.IN_PROGRESS.value,
            assigned_officer_id=officer.id,
            created_by_id=officer.id,
        )
        db.add(case)
        db.flush()
        db.add(
            CaseActivity(
                case_id=case.id,
                actor_id=officer.id,
                action_type="CASE_CREATED",
                summary="Case CR-2026-019 registered.",
            )
        )
        db.commit()

    populated_cc = client.get("/api/v1/io/command-centre", headers=io_headers)
    assert populated_cc.status_code == 200
    cc_data = populated_cc.json()
    assert cc_data["active_investigations_count"] == 1
    assert len(cc_data["recent_cases"]) == 1
    assert cc_data["recent_cases"][0]["crime_number"] == "CR-2026-019"
    assert len(cc_data["recent_activities"]) == 1

    # Admin dashboard reflects real user counts and audit chain
    admin_dash = client.get("/api/v1/admin/dashboard", headers=admin_headers)
    assert admin_dash.status_code == 200
    dash_data = admin_dash.json()
    assert dash_data["total_users_count"] == 2
    assert dash_data["active_officers_count"] == 1
    assert dash_data["active_admins_count"] == 1
    assert dash_data["audit_events_count"] >= 4
    assert len(dash_data["recent_users"]) == 2

    # Deactivating IO revokes active IO session immediately
    deact = client.patch(
        f"/api/v1/admin/users/{io_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert client.get("/api/v1/io/command-centre", headers=io_headers).status_code == 401
