"""Infrastructure readiness tests: Neon URL normalization, /health/ready, multi-judge isolation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db, normalize_database_url
from app.main import create_app


def test_normalize_database_url_for_neon_and_local_sqlite() -> None:
    assert (
        normalize_database_url("postgres://u:p@ep-cool-pooler.neon.tech/neondb?sslmode=require")
        == "postgresql+psycopg2://u:p@ep-cool-pooler.neon.tech/neondb?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://u:p@ep-cool-pooler.neon.tech/neondb?sslmode=require")
        == "postgresql+psycopg2://u:p@ep-cool-pooler.neon.tech/neondb?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql+psycopg2://u:p@localhost:5432/cs")
        == "postgresql+psycopg2://u:p@localhost:5432/cs"
    )
    assert (
        normalize_database_url("sqlite+pysqlite:///local.db")
        == "sqlite+pysqlite:///local.db"
    )


def test_health_ready_returns_503_when_db_unconfigured(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DEPLOYMENT_MODE", "desktop")
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())
        res = client.get("/api/v1/health/ready")
        assert res.status_code == 503
        assert res.json()["status"] == "not_ready"
    finally:
        get_settings.cache_clear()


def test_multi_judge_concurrent_login_sample_case_and_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "multi_judge.db"
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(
        database_url=db_url,
        case_workspaces_root=tmp_path / "cases",
        reports_output_root=tmp_path / "reports",
        audit_export_root=tmp_path / "audit",
        local_models_dir=tmp_path / "models",
    )
    app = create_app()

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    client = TestClient(app)

    # Bootstrap admin & create 2 independent judge IO accounts
    assert (
        client.post(
            "/api/v1/auth/bootstrap-admin",
            json={
                "username": "adm_infra",
                "full_name": "Infra Admin",
                "password": "AdminInfraPassword!2026",
                "badge_number": "ADM-INF",
                "rank_title": "SP",
            },
        ).status_code
        == 201
    )
    adm_tok = client.post(
        "/api/v1/auth/login",
        json={"username": "adm_infra", "password": "AdminInfraPassword!2026"},
    ).json()["access_token"]

    for jname in ("judge_one", "judge_two"):
        r = client.post(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {adm_tok}"},
            json={
                "username": jname,
                "full_name": f"Judge {jname}",
                "password": f"{jname}StrongPass!2026",
                "role": "investigating_officer",
                "badge_number": jname.upper(),
                "rank_title": "Evaluator",
            },
        )
        assert r.status_code == 201, r.text

    # Simultaneous logins for both judges
    def _login(u: str) -> str:
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": u, "password": f"{u}StrongPass!2026"},
        )
        assert resp.status_code == 200
        return resp.json()["access_token"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        t1, t2 = list(pool.map(_login, ["judge_one", "judge_two"]))

    # Both judges load their own independent synthetic UPI fraud case
    c1 = client.post(
        "/api/v1/cases/sample-upi-fraud",
        headers={"Authorization": f"Bearer {t1}"},
    )
    c2 = client.post(
        "/api/v1/cases/sample-upi-fraud",
        headers={"Authorization": f"Bearer {t2}"},
    )
    assert c1.status_code == 201 and c2.status_code == 201
    id1, id2 = c1.json()["id"], c2.json()["id"]
    assert id1 != id2

    # Duplicate-safe idempotency for judge_one
    c1_again = client.post(
        "/api/v1/cases/sample-upi-fraud",
        headers={"Authorization": f"Bearer {t1}"},
    )
    assert c1_again.status_code == 201
    assert c1_again.json()["id"] == id1

    # Strict cross-judge isolation (judge_two blocked from judge_one's case)
    cross = client.get(
        f"/api/v1/cases/{id1}",
        headers={"Authorization": f"Bearer {t2}"},
    )
    assert cross.status_code == 403

    # Judges blocked from Admin dashboard
    for tok in (t1, t2):
        assert (
            client.get(
                "/api/v1/admin/dashboard",
                headers={"Authorization": f"Bearer {tok}"},
            ).status_code
            == 403
        )


def test_postgres_bytea_evidence_storage_survives_cache_wipe_and_0009_ddl(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import hashlib
    import io
    import uuid
    from alembic import command
    from alembic.config import Config
    from app.storage.evidence_storage import PostgresByteaEvidenceStorage

    db_file = tmp_path / "bytea_test.db"
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)

    storage = PostgresByteaEvidenceStorage(
        database_url=db_url,
        local_cache_root=tmp_path / "cases",
    )
    cid = uuid.uuid4()
    payload = b"calling_number,called_number\n919884455667,919840011223\n"
    expected_sha = hashlib.sha256(payload).hexdigest()

    stored = storage.save_stream(
        case_id=cid,
        original_filename="bytea_probe.csv",
        stream=io.BytesIO(payload),
        max_bytes=1024 * 1024,
    )
    assert stored.storage_backend == "postgres_bytea"
    assert stored.sha256_hash == expected_sha

    # Simulate ephemeral Render container restart wiping local disk cache
    cached = tmp_path / "cases" / str(cid) / "evidence" / stored.storage_key
    assert cached.exists()
    cached.unlink()
    assert not cached.exists()

    # resolve_local_path must restore exact bytes from evidence_blobs
    restored = storage.resolve_local_path(case_id=cid, storage_key=stored.storage_key)
    assert restored.exists()
    assert hashlib.sha256(restored.read_bytes()).hexdigest() == expected_sha

    # Verify Alembic 0009 PostgreSQL DDL
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://user:pass@localhost:5432/db")
    get_settings.cache_clear()
    try:
        alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
        command.upgrade(cfg, "0009_postgres_bytea_blobs", sql=True)
        sql_out = capsys.readouterr().out
        assert "CREATE TABLE evidence_blobs" in sql_out
    finally:
        get_settings.cache_clear()


def test_judge_demo_endpoint_isolation_admin_block_and_setup_preservation(tmp_path: Path) -> None:
    db_file = tmp_path / "judge_demo.db"
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(
        database_url=db_url,
        deployment_mode="web",
        app_env="production",
        session_secret_key="test-web-session-secret-key-at-least-32-chars",
        initial_setup_token="test-initial-setup-token-123456",
        cors_origins=["https://cybersleuth-ai.vercel.app"],
        storage_backend_type="postgres_bytea",
        persistent_storage_configured=True,
        case_workspaces_root=tmp_path / "cases",
        reports_output_root=tmp_path / "reports",
        audit_export_root=tmp_path / "audit",
        local_models_dir=tmp_path / "models",
    )
    app = create_app()

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    client = TestClient(app)

    # Judge 1 enters demo before any Admin exists
    j1 = client.post("/api/v1/auth/judge-demo")
    assert j1.status_code == 200, j1.text
    j1_data = j1.json()
    assert j1_data["user"]["role"] == "investigating_officer"

    # Initial Admin setup must STILL be available with INITIAL_SETUP_TOKEN
    setup_status = client.get("/api/v1/auth/setup-status")
    assert setup_status.status_code == 200
    assert setup_status.json()["requires_initial_setup"] is True

    # Judge 2 enters demo independently
    j2 = client.post("/api/v1/auth/judge-demo")
    assert j2.status_code == 200, j2.text
    j2_data = j2.json()
    assert j1_data["user"]["id"] != j2_data["user"]["id"]

    t1 = j1_data["access_token"]
    t2 = j2_data["access_token"]

    # Both judges are strictly blocked from Admin endpoints
    for tok in (t1, t2):
        assert client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {tok}"}).status_code == 403

    # Each judge has their own pre-seeded synthetic UPI case and cannot access the other's
    c1 = client.get("/api/v1/cases", headers={"Authorization": f"Bearer {t1}"}).json()["items"][0]["id"]
    c2 = client.get("/api/v1/cases", headers={"Authorization": f"Bearer {t2}"}).json()["items"][0]["id"]
    assert c1 != c2
    assert client.get(f"/api/v1/cases/{c1}", headers={"Authorization": f"Bearer {t2}"}).status_code == 403
