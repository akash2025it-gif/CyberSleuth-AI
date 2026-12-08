"""Milestone 3 tests: case CRUD, reopen history, manual folder assignment, and cross-case isolation."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


@pytest.fixture()
def case_api_client():
    """Provide isolated TestClient with Admin and two Investigating Officers."""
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
        session_secret_key="m3-test-secret-key-for-isolated-sessions",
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
        # Provision admin
        client.post(
            "/api/v1/auth/bootstrap-admin",
            json={
                "username": "sys_admin",
                "full_name": "Admin User",
                "password": "AdminPass#2026",
            },
        )
        admin_tok = client.post(
            "/api/v1/auth/login",
            json={"username": "sys_admin", "password": "AdminPass#2026"},
        ).json()["access_token"]
        admin_h = {"Authorization": f"Bearer {admin_tok}"}

        # Create Officer A and Officer B
        for uname, fname in [("io_alpha", "Officer Alpha"), ("io_beta", "Officer Beta")]:
            client.post(
                "/api/v1/admin/users",
                headers=admin_h,
                json={
                    "username": uname,
                    "full_name": fname,
                    "password": "OfficerPass#2026",
                    "role": "investigating_officer",
                },
            )

        tok_a = client.post(
            "/api/v1/auth/login",
            json={"username": "io_alpha", "password": "OfficerPass#2026"},
        ).json()["access_token"]
        tok_b = client.post(
            "/api/v1/auth/login",
            json={"username": "io_beta", "password": "OfficerPass#2026"},
        ).json()["access_token"]

        yield client, admin_h, {"Authorization": f"Bearer {tok_a}"}, {"Authorization": f"Bearer {tok_b}"}

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_case_lifecycle_reopen_and_manual_folder_assignment(
    case_api_client, tmp_path: Path
) -> None:
    client, admin_h, io_a_h, _io_b_h = case_api_client

    # Admin must NOT access case management
    assert client.get("/api/v1/cases", headers=admin_h).status_code == 403

    # Create case (evidence_folder_path must stay None initially)
    create_resp = client.post(
        "/api/v1/cases",
        headers=io_a_h,
        json={
            "crime_number": "FIR-2026-1047",
            "incident_date": "2026-11-28",
            "police_station": "Central Cyber PS",
            "district": "Chennai",
            "title": "UPI Account Takeover Probe",
            "description": "Synthetic fraud case for Milestone 3 verification.",
        },
    )
    assert create_resp.status_code == 201
    case_data = create_resp.json()
    case_id = case_data["id"]
    assert case_data["evidence_folder_path"] is None
    assert case_data["status"] == "open"
    assert len(case_data["activities"]) == 1

    # Edit case details
    edit_resp = client.patch(
        f"/api/v1/cases/{case_id}",
        headers=io_a_h,
        json={"title": "UPI Account Takeover & Mule Probe"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["title"] == "UPI Account Takeover & Mule Probe"

    # Close and reopen case with tracked history
    close_resp = client.patch(
        f"/api/v1/cases/{case_id}/status",
        headers=io_a_h,
        json={"status": "closed", "reason": "Initial report filed."},
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["status"] == "closed"

    reopen_resp = client.patch(
        f"/api/v1/cases/{case_id}/status",
        headers=io_a_h,
        json={"status": "in_progress", "reason": "Additional CDR received."},
    )
    assert reopen_resp.status_code == 200
    assert reopen_resp.json()["reopened_count"] == 1
    assert reopen_resp.json()["status"] == "in_progress"

    # Validate & manually assign local evidence folder
    ev_dir = tmp_path / "case_1047_evidence"
    ev_dir.mkdir()
    (ev_dir / "sample_cdr.csv").write_text("calling,called\n9000011111,9000022222\n")

    val_ok = client.post(
        f"/api/v1/cases/{case_id}/validate-folder",
        headers=io_a_h,
        json={"folder_path": str(ev_dir)},
    )
    assert val_ok.status_code == 200
    assert val_ok.json()["is_valid"] is True
    assert val_ok.json()["file_count"] == 1

    assign_resp = client.post(
        f"/api/v1/cases/{case_id}/evidence-folder",
        headers=io_a_h,
        json={"folder_path": str(ev_dir)},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["evidence_folder_path"] == str(ev_dir.resolve())

    # Reject non-existent folder
    bad_assign = client.post(
        f"/api/v1/cases/{case_id}/evidence-folder",
        headers=io_a_h,
        json={"folder_path": str(tmp_path / "does_not_exist"), "confirm_reassign": True},
    )
    assert bad_assign.status_code == 422


def test_cross_case_and_cross_officer_isolation(case_api_client) -> None:
    client, _admin_h, io_a_h, io_b_h = case_api_client

    c_a = client.post(
        "/api/v1/cases",
        headers=io_a_h,
        json={
            "crime_number": "FIR-2026-2001",
            "incident_date": "2026-12-01",
            "police_station": "South Cyber PS",
            "district": "Madurai",
            "title": "Officer Alpha Case",
            "description": "Strictly isolated case A.",
        },
    ).json()

    # Officer B sees zero cases in their own directory
    list_b = client.get("/api/v1/cases", headers=io_b_h).json()
    assert list_b["total"] == 0

    # Officer B is strictly blocked (403) from Officer A's case, status, folder, and memory
    cid = c_a["id"]
    assert client.get(f"/api/v1/cases/{cid}", headers=io_b_h).status_code == 403
    assert (
        client.patch(
            f"/api/v1/cases/{cid}", headers=io_b_h, json={"title": "Tamper"}
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/cases/{cid}/status",
            headers=io_b_h,
            json={"status": "closed", "reason": "Unauthorized"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/cases/{cid}/memory", headers=io_b_h).status_code == 403
