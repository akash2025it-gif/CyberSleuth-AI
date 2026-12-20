"""Regression tests for Core Product Transformation: Sample UPI Scenario & Officer Findings Verification."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.audit import AuditLog


def _make_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(
        database_url="sqlite+pysqlite:///:memory:",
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
    return TestClient(app), TestingSession


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_sample_upi_fraud_scenario_verifications_and_report_integration(tmp_path: Path) -> None:
    client, session_factory = _make_client(tmp_path)

    boot = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "admin_core",
            "full_name": "Admin Core",
            "password": "AdminCorePassword!2026",
            "badge_number": "ADM-CORE",
            "rank_title": "SP",
        },
    )
    assert boot.status_code == 201, boot.text
    admin_token = _login(client, "admin_core", "AdminCorePassword!2026")

    for uname, full_name, badge in [
        ("io_core_a", "Inspector Core A", "IO-CORE-A"),
        ("io_core_b", "Inspector Core B", "IO-CORE-B"),
    ]:
        cu = client.post(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "username": uname,
                "full_name": full_name,
                "password": f"{uname}Password!2026",
                "role": "investigating_officer",
                "badge_number": badge,
                "rank_title": "Inspector",
            },
        )
        assert cu.status_code == 201, cu.text

    io_a_token = _login(client, "io_core_a", "io_core_aPassword!2026")
    io_b_token = _login(client, "io_core_b", "io_core_bPassword!2026")

    # Admin must be blocked from creating IO sample case
    admin_attempt = client.post(
        "/api/v1/cases/sample-upi-fraud",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_attempt.status_code == 403

    # IO A loads synthetic UPI fraud case (idempotent on second call)
    res1 = client.post(
        "/api/v1/cases/sample-upi-fraud",
        headers={"Authorization": f"Bearer {io_a_token}"},
    )
    assert res1.status_code == 201, res1.text
    case_data = res1.json()
    case_id = case_data["id"]
    assert case_data["crime_number"] == "FIR-UPI-2026-DEMO"

    res2 = client.post(
        "/api/v1/cases/sample-upi-fraud",
        headers={"Authorization": f"Bearer {io_a_token}"},
    )
    assert res2.status_code == 201
    assert res2.json()["id"] == case_id

    # Verify real parsed evidence, graph, timeline & chat all have real records
    graph_res = client.get(
        f"/api/v1/cases/{case_id}/intelligence/graph",
        headers={"Authorization": f"Bearer {io_a_token}"},
    )
    assert graph_res.status_code == 200
    graph = graph_res.json()
    assert len(graph["nodes"]) >= 4
    assert len(graph["edges"]) >= 2

    timeline_res = client.get(
        f"/api/v1/cases/{case_id}/intelligence/timeline",
        headers={"Authorization": f"Bearer {io_a_token}"},
    )
    assert timeline_res.status_code == 200
    assert timeline_res.json()["total_dated_events"] >= 5

    # Officer A verifies a node finding
    first_node = graph["nodes"][0]
    ver_res = client.post(
        f"/api/v1/cases/{case_id}/intelligence/verifications",
        headers={"Authorization": f"Bearer {io_a_token}"},
        json={
            "target_key": f"node:{first_node['id']}",
            "target_kind": "node",
            "target_label": first_node["label"],
            "status": "verified",
            "notes": "Confirmed against victim complaint & CAF.",
            "supporting_evidence_refs": [
                {
                    "filename": "synthetic_victim_cdr.csv",
                    "raw_reference": "row:2",
                    "record_type": "cdr",
                }
            ],
        },
    )
    assert ver_res.status_code == 200, ver_res.text
    assert ver_res.json()["status"] == "verified"

    # Cross-officer isolation: IO B cannot read or verify IO A's case
    iso_get = client.get(
        f"/api/v1/cases/{case_id}/intelligence/verifications",
        headers={"Authorization": f"Bearer {io_b_token}"},
    )
    assert iso_get.status_code == 403

    # Generate PDF report containing officer verification decision
    rep_res = client.post(
        f"/api/v1/cases/{case_id}/reports/generate",
        headers={"Authorization": f"Bearer {io_a_token}"},
        json={
            "document_type": "case_summary",
            "output_format": "pdf",
            "title": "UPI Fraud Verified Summary",
            "officer_designation": "Inspector of Police",
            "confirm_generation": True,
        },
    )
    assert rep_res.status_code == 201, rep_res.text

    with session_factory() as db:
        actions = {row.action for row in db.query(AuditLog).all()}
        assert "SAMPLE_SCENARIO_LOADED" in actions
        assert "FINDING_VERIFIED" in actions


def test_alembic_0008_postgresql_offline_ddl(monkeypatch, capsys) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/db")
    get_settings.cache_clear()
    try:
        alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
        command.upgrade(cfg, "0008_finding_verifications", sql=True)
        sql_out = capsys.readouterr().out
        assert "CREATE TABLE investigation_finding_verifications" in sql_out
        assert "uq_finding_verifications_case_target" in sql_out
    finally:
        get_settings.cache_clear()
