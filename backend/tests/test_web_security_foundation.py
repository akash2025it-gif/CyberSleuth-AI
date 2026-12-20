"""Stage 1 tests: Web deployment mode, config validation, cookies/CSRF, rate limiting, setup token & path guards."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings, validate_runtime_configuration
from app.core.rate_limit import login_rate_limiter
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import User


def _build_test_client(tmp_path: Path, monkeypatch, *, deployment_mode: str = "desktop", initial_setup_token: str = ""):
    login_rate_limiter.clear_all()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    test_settings = Settings(
        _env_file=None,
        app_env="test",
        deployment_mode="desktop",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="stage1-web-foundation-secret-key-32chars!",
        initial_setup_token=initial_setup_token,
        login_rate_limit_max_attempts=4,
        login_rate_limit_window_seconds=120,
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "cases",
        reports_output_root=tmp_path / "reports",
        audit_export_root=tmp_path / "audit",
        local_models_dir=tmp_path / "models",
        cors_origins="https://app.cybersleuth.example,http://127.0.0.1:5173",
    )
    (tmp_path / "models").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    app = create_app()
    # Switch deployment_mode after create_app() when testing web endpoint guards on SQLite TestClient
    test_settings.deployment_mode = deployment_mode  # type: ignore[assignment]

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.reports.document_service.get_settings", lambda: test_settings)
    return TestClient(app), TestingSession, engine, test_settings


def test_desktop_and_web_runtime_configuration_validation(monkeypatch) -> None:
    desktop_cfg = Settings(_env_file=None, deployment_mode="desktop", app_env="development")
    validate_runtime_configuration(desktop_cfg)
    assert desktop_cfg.deployment_mode == "desktop"

    # Web mode must reject non-production app_env, SQLite, missing secret, missing setup token, and wildcard CORS
    bad_web = Settings(
        _env_file=None,
        deployment_mode="web",
        app_env="development",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="short",
        initial_setup_token="",
        cors_origins=["*"],
    )
    with pytest.raises(RuntimeError) as exc:
        validate_runtime_configuration(bad_web)
    msg = str(exc.value)
    assert "APP_ENV='production'" in msg
    assert "SESSION_SECRET_KEY" in msg
    assert "PostgreSQL" in msg
    assert "INITIAL_SETUP_TOKEN" in msg
    assert "wildcard" in msg
    assert "PERSISTENT_STORAGE_CONFIGURED" in msg

    good_web = Settings(
        _env_file=None,
        deployment_mode="web",
        app_env="production",
        database_url="postgresql+psycopg://app:pw@db.internal:5432/cybersleuth",
        session_secret_key="a-very-strong-random-32-char-plus-secret-key!",
        initial_setup_token="setup-token-at-least-16-chars",
        persistent_storage_configured=True,
        cors_origins="https://cybersleuth.example.org,https://admin.cybersleuth.example.org",
    )
    validate_runtime_configuration(good_web)
    assert good_web.cors_origins == [
        "https://cybersleuth.example.org",
        "https://admin.cybersleuth.example.org",
    ]
    assert good_web.effective_cookie_secure is True

    # Accidental multi-worker deployment (WEB_CONCURRENCY > 1) must fail fast
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    try:
        with pytest.raises(RuntimeError) as multi_exc:
            validate_runtime_configuration(good_web)
        assert "WEB_CONCURRENCY=1" in str(multi_exc.value)
    finally:
        monkeypatch.delenv("WEB_CONCURRENCY", raising=False)


def test_initial_admin_setup_token_protection_in_web_mode(tmp_path: Path, monkeypatch) -> None:
    client, _Session, engine, _cfg = _build_test_client(
        tmp_path,
        monkeypatch,
        deployment_mode="web",
        initial_setup_token="TopSecretSetupToken#2026",
    )
    try:
        # Missing token -> 403 and never leaks expected token
        missing = client.post(
            "/api/v1/auth/bootstrap-admin",
            json={
                "username": "web_admin",
                "full_name": "Web Admin",
                "password": "AdminPass#2026!",
            },
        )
        assert missing.status_code == 403
        assert "TopSecretSetupToken" not in missing.text

        # Wrong token -> 403
        wrong = client.post(
            "/api/v1/auth/bootstrap-admin",
            headers={"X-Setup-Token": "wrong-token"},
            json={
                "username": "web_admin",
                "full_name": "Web Admin",
                "password": "AdminPass#2026!",
            },
        )
        assert wrong.status_code == 403

        # Valid token -> 201, then subsequent call -> 409 disabled
        ok = client.post(
            "/api/v1/auth/bootstrap-admin",
            headers={"X-Setup-Token": "TopSecretSetupToken#2026"},
            json={
                "username": "web_admin",
                "full_name": "Web Admin",
                "password": "AdminPass#2026!",
            },
        )
        assert ok.status_code == 201, ok.text
        second = client.post(
            "/api/v1/auth/bootstrap-admin",
            headers={"X-Setup-Token": "TopSecretSetupToken#2026"},
            json={
                "username": "rogue_admin",
                "full_name": "Rogue",
                "password": "AdminPass#2026!",
            },
        )
        assert second.status_code == 409
    finally:
        engine.dispose()


def test_cookie_csrf_rate_limit_and_security_headers(tmp_path: Path, monkeypatch) -> None:
    client, SessionLocal, engine, _cfg = _build_test_client(
        tmp_path,
        monkeypatch,
        deployment_mode="web",
        initial_setup_token="TopSecretSetupToken#2026",
    )
    try:
        with SessionLocal() as db:
            db.add(
                User(
                    username="io_web",
                    full_name="IO Web",
                    role=UserRole.INVESTIGATING_OFFICER.value,
                    password_hash=hash_password("IoWebPass#2026!", rounds=10),
                )
            )
            db.commit()

        # Login rate limit triggers 429 after 4 failed attempts
        for _ in range(4):
            bad = client.post(
                "/api/v1/auth/login",
                json={"username": "io_web", "password": "WrongPassword123!"},
            )
            assert bad.status_code == 401
        limited = client.post(
            "/api/v1/auth/login",
            json={"username": "io_web", "password": "IoWebPass#2026!"},
        )
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers

        # Reset limiter (simulating window expiry) and perform valid login
        login_rate_limiter.clear_all()
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "io_web", "password": "IoWebPass#2026!"},
        )
        assert login.status_code == 200
        # Security headers present
        assert login.headers.get("X-Content-Type-Options") == "nosniff"
        assert login.headers.get("X-Frame-Options") == "DENY"
        assert login.headers.get("Cache-Control") == "no-store"
        assert "Strict-Transport-Security" in login.headers

        # HttpOnly session cookie + CSRF cookie issued
        set_cookies = login.headers.get_list("set-cookie")
        assert any("cs_session=" in c and "HttpOnly" in c for c in set_cookies)
        csrf_val = client.cookies.get("cs_csrf")
        assert csrf_val

        # Cookie auth works on GET without Bearer header
        sess_res = client.get("/api/v1/auth/session")
        assert sess_res.status_code == 200

        # Cookie auth on POST without X-CSRF-Token is blocked (403)
        no_csrf = client.post(
            "/api/v1/cases",
            json={
                "crime_number": "FIR-2026-WEB-1",
                "police_station": "Cyber PS",
                "district": "Chennai",
                "title": "CSRF Guard Case",
                "incident_date": date(2026, 12, 1).isoformat(),
            },
        )
        assert no_csrf.status_code == 403

        # With matching X-CSRF-Token, POST succeeds
        with_csrf = client.post(
            "/api/v1/cases",
            headers={"X-CSRF-Token": csrf_val},
            json={
                "crime_number": "FIR-2026-WEB-1",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "CSRF Guard Case",
                "incident_date": date(2026, 12, 1).isoformat(),
                "description": "Web CSRF guard test case",
            },
        )
        assert with_csrf.status_code == 201, with_csrf.text
        cid = with_csrf.json()["id"]

        # Web mode blocks arbitrary server folder_path and template_path
        val_res = client.post(
            f"/api/v1/cases/{cid}/validate-folder",
            headers={"X-CSRF-Token": csrf_val},
            json={"folder_path": str(tmp_path)},
        )
        assert val_res.status_code == 200
        assert val_res.json()["is_valid"] is False

        assign_res = client.post(
            f"/api/v1/cases/{cid}/evidence-folder",
            headers={"X-CSRF-Token": csrf_val},
            json={"folder_path": str(tmp_path)},
        )
        assert assign_res.status_code == 403

        tpl_res = client.post(
            f"/api/v1/cases/{cid}/reports/generate",
            headers={"X-CSRF-Token": csrf_val},
            json={
                "document_type": "case_summary",
                "output_format": "docx",
                "officer_designation": "Inspector",
                "template_path": str(tmp_path / "evil.docx"),
                "confirm_generation": True,
            },
        )
        assert tpl_res.status_code == 403

        # Logout revokes session and clears cookies
        out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_val})
        assert out.status_code == 204
        assert client.get("/api/v1/auth/session").status_code == 401
    finally:
        engine.dispose()
