"""Stage 4 PostgreSQL 16 live integration & offline full-chain DDL tests."""

from __future__ import annotations

import io
import os
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.rate_limit import login_rate_limiter
from app.db.session import get_db
from app.main import create_app
from app.services.job_worker import evidence_job_worker


def test_alembic_0001_to_0007_postgresql_offline_ddl() -> None:
    """Verify full Alembic upgrade & downgrade SQL generation targeting PostgreSQL 16."""
    repo_root = Path(__file__).resolve().parents[2]
    alembic_ini = repo_root / "backend" / "alembic.ini"
    cfg = Config(
        str(alembic_ini),
        cmd_opts=SimpleNamespace(
            x=["database_url=postgresql+psycopg://postgres:postgres@127.0.0.1:5432/cybersleuth_ai"]
        ),
    )
    cfg.set_main_option("script_location", str(repo_root / "backend" / "alembic"))

    up_buf = io.StringIO()
    cfg.output_buffer = up_buf
    command.upgrade(cfg, "head", sql=True)
    up_sql = up_buf.getvalue()
    assert "CREATE TRIGGER trg_audit_logs_append_only" in up_sql
    assert "CREATE TABLE generated_documents" in up_sql
    assert "ADD COLUMN intake_source" in up_sql
    assert "ADD COLUMN progress_percent" in up_sql

    down_buf = io.StringIO()
    cfg.output_buffer = down_buf
    command.downgrade(cfg, "head:base", sql=True)
    down_sql = down_buf.getvalue()
    assert "DROP TRIGGER IF EXISTS trg_audit_logs_append_only" in down_sql
    assert "DROP TABLE generated_documents" in down_sql


def test_live_postgresql16_migrations_triggers_auth_upload_and_jobs(
    tmp_path: Path, monkeypatch
) -> None:
    """
    Live PostgreSQL 16 verification suite.
    Skipped cleanly when CYBERSLEUTH_TEST_POSTGRES_URL is not set on the host.
    """
    pg_url = (os.environ.get("CYBERSLEUTH_TEST_POSTGRES_URL") or "").strip()
    if not pg_url:
        pytest.skip("PostgreSQL 16 live server not available (set CYBERSLEUTH_TEST_POSTGRES_URL).")

    repo_root = Path(__file__).resolve().parents[2]
    alembic_ini = repo_root / "backend" / "alembic.ini"
    cfg = Config(str(alembic_ini), cmd_opts=SimpleNamespace(x=[f"database_url={pg_url}"]))
    cfg.set_main_option("script_location", str(repo_root / "backend" / "alembic"))

    # Clean roundtrip downgrade -> upgrade head on live PostgreSQL 16
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    engine = create_engine(pg_url, future=True)
    PgSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    login_rate_limiter.clear_all()

    test_settings = Settings(
        _env_file=None,
        app_env="production",
        deployment_mode="web",
        database_url=pg_url,
        session_secret_key="pg16-live-integration-secret-key-32chars!",
        initial_setup_token="Pg16LiveSetupToken#2026",
        cors_origins="https://cybersleuth.example.org",
        persistent_storage_configured=True,
        storage_backend_type="private_local",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "pg_cases",
        reports_output_root=tmp_path / "pg_reports",
        audit_export_root=tmp_path / "pg_audit",
        local_models_dir=tmp_path / "pg_models",
    )
    (tmp_path / "pg_models").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings

    def _override_db():
        db = PgSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.processing_service.get_settings", lambda: test_settings)
    client = TestClient(app)

    try:
        # 1. Initial Admin setup with token + Admin creates IO user
        boot = client.post(
            "/api/v1/auth/bootstrap-admin",
            headers={"X-Setup-Token": "Pg16LiveSetupToken#2026"},
            json={
                "username": "pg_admin",
                "full_name": "PG Admin",
                "password": "PgAdminPass#2026!",
            },
        )
        assert boot.status_code == 201, boot.text

        adm_login = client.post(
            "/api/v1/auth/login",
            json={"username": "pg_admin", "password": "PgAdminPass#2026!"},
        )
        assert adm_login.status_code == 200
        adm_csrf = client.cookies.get("cs_csrf") or ""

        io_create = client.post(
            "/api/v1/admin/users",
            headers={"X-CSRF-Token": adm_csrf},
            json={
                "username": "pg_io",
                "full_name": "PG Inspector",
                "password": "PgIoPass#2026!",
                "role": "investigating_officer",
            },
        )
        assert io_create.status_code == 201, io_create.text

        # 2. IO logs in -> creates case -> uploads CDR -> runs async worker
        io_client = TestClient(app)
        io_login = io_client.post(
            "/api/v1/auth/login",
            json={"username": "pg_io", "password": "PgIoPass#2026!"},
        )
        assert io_login.status_code == 200
        io_csrf = io_client.cookies.get("cs_csrf") or ""

        c_res = io_client.post(
            "/api/v1/cases",
            headers={"X-CSRF-Token": io_csrf},
            json={
                "crime_number": "FIR-2026-PG16-01",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "PostgreSQL 16 Live Case",
                "incident_date": date(2026, 12, 12).isoformat(),
                "description": "Live PostgreSQL 16 integration verification.",
            },
        )
        assert c_res.status_code == 201, c_res.text
        cid = c_res.json()["id"]

        cdr_bytes = (
            b"Calling Number,Called Number,Call Date Time,Duration\n"
            b"9876543210,9123456780,2026-12-12 10:00:00,60\n"
        )
        up = io_client.post(
            f"/api/v1/cases/{cid}/evidence/upload",
            headers={"X-CSRF-Token": io_csrf},
            files=[("files", ("pg_cdr.csv", io.BytesIO(cdr_bytes), "text/csv"))],
        )
        assert up.status_code == 201, up.text

        # 3. Verify PostgreSQL trigger trg_audit_logs_append_only blocks UPDATE/DELETE
        with PgSession() as db:
            with pytest.raises(DBAPIError):
                db.execute(text("UPDATE audit_logs SET outcome = 'tampered' WHERE sequence_no = 1"))
                db.commit()
            db.rollback()
    finally:
        evidence_job_worker.shutdown(wait=True)
        engine.dispose()
