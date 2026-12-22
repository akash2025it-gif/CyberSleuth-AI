"""Tests for default synthetic demo credentials (judge@cybersleuth.ai) and Judge Demo access during initial setup."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rbac import UserRole
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.services.auth_service import (
    DEFAULT_DEMO_EMAIL,
    DEFAULT_DEMO_PASSWORD,
    ensure_default_demo_officer,
    requires_initial_setup,
)


def _setup_app(tmp_path: Path, monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = create_app()

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    test_settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="default-demo-test-secret-key-32-chars!!",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "cases",
        reports_output_root=tmp_path / "reports",
        audit_export_root=tmp_path / "audit",
    )
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)
    return TestClient(app), TestingSession, test_settings


def test_default_demo_credentials_and_judge_demo_work_with_pending_admin_setup(tmp_path: Path, monkeypatch):
    client, TestingSession, test_settings = _setup_app(tmp_path, monkeypatch)

    with TestingSession() as db:
        ensure_default_demo_officer(db, test_settings)
        # Seeding the demo IO must NOT mark initial admin setup as completed.
        assert requires_initial_setup(db) is True

    r_setup = client.get("/api/v1/auth/setup-status")
    assert r_setup.status_code == 200
    assert r_setup.json()["requires_initial_setup"] is True

    # 1. Default demo credentials login succeeds with restricted IO role and synthetic demo case
    r_login = client.post(
        "/api/v1/auth/login",
        json={"username": DEFAULT_DEMO_EMAIL, "password": DEFAULT_DEMO_PASSWORD},
    )
    assert r_login.status_code == 200, r_login.text
    body = r_login.json()
    assert body["user"]["username"] == DEFAULT_DEMO_EMAIL
    assert body["user"]["role"] == UserRole.INVESTIGATING_OFFICER.value

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    r_cases = client.get("/api/v1/cases", headers=headers)
    assert r_cases.status_code == 200
    assert r_cases.json()["total"] >= 1
    assert "DEMO" in r_cases.json()["items"][0]["crime_number"]

    # 2. Demo IO is strictly forbidden from Admin endpoints
    r_admin = client.get("/api/v1/admin/users", headers=headers)
    assert r_admin.status_code == 403

    # 3. Judge Demo endpoint also works independently while initial admin setup is pending
    r_judge = client.post("/api/v1/auth/judge-demo")
    assert r_judge.status_code == 200, r_judge.text
    assert r_judge.json()["user"]["role"] == UserRole.INVESTIGATING_OFFICER.value
