"""Comprehensive Milestone 3 requirement tests (FR-1.3, FR-2.1–2.4, FR-4.2, FR-11.1–11.3, FR-13.1)."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.audit import AuditLog
from app.models.evidence import EvidenceFile
from app.services.audit_service import append_audit_log


@pytest.fixture()
def m3_client(tmp_path: Path):
    """Isolated client with Admin, Officer Alpha, Officer Beta, and configured system dirs."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    reports_dir = tmp_path / "generated_reports"
    workspaces_dir = tmp_path / "storage" / "cases"
    audit_dir = tmp_path / "storage" / "audit_exports"
    models_dir = tmp_path / "models"
    for d in (reports_dir, workspaces_dir, audit_dir, models_dir):
        d.mkdir(parents=True, exist_ok=True)

    app = create_app()
    test_settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="m3-comprehensive-test-secret-key",
        bcrypt_rounds=10,
        reports_output_root=reports_dir,
        case_workspaces_root=workspaces_dir,
        audit_export_root=audit_dir,
        local_models_dir=models_dir,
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
        client.post(
            "/api/v1/auth/bootstrap-admin",
            json={
                "username": "admin_m3",
                "full_name": "Admin M3",
                "password": "AdminPass#2026",
            },
        )
        admin_tok = client.post(
            "/api/v1/auth/login",
            json={"username": "admin_m3", "password": "AdminPass#2026"},
        ).json()["access_token"]
        admin_h = {"Authorization": f"Bearer {admin_tok}"}

        for uname, fname in [("io_one", "Officer One"), ("io_two", "Officer Two")]:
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

        tok_1 = client.post(
            "/api/v1/auth/login",
            json={"username": "io_one", "password": "OfficerPass#2026"},
        ).json()["access_token"]
        tok_2 = client.post(
            "/api/v1/auth/login",
            json={"username": "io_two", "password": "OfficerPass#2026"},
        ).json()["access_token"]

        yield (
            client,
            TestingSession,
            test_settings,
            admin_h,
            {"Authorization": f"Bearer {tok_1}"},
            {"Authorization": f"Bearer {tok_2}"},
        )

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _create_case(client: TestClient, headers: dict[str, str], crime_no: str, title: str) -> str:
    resp = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "crime_number": crime_no,
            "incident_date": "2026-12-01",
            "police_station": "Cyber PS",
            "district": "Chennai",
            "title": title,
            "description": f"Synthetic dossier for {crime_no}.",
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_folder_uniqueness_nesting_system_protection_and_reassignment_guard(
    m3_client, tmp_path: Path
) -> None:
    client, SessionLocal, settings, _admin_h, io1_h, io2_h = m3_client

    c1_id = _create_case(client, io1_h, "FIR-2026-301", "Case 301")
    c2_id = _create_case(client, io1_h, "FIR-2026-302", "Case 302")
    c3_id = _create_case(client, io2_h, "FIR-2026-303", "Case 303")

    parent_ev = tmp_path / "evidence_root"
    child_ev = parent_ev / "nested_case"
    other_ev = tmp_path / "separate_case_302"
    parent_ev.mkdir()
    child_ev.mkdir()
    other_ev.mkdir()
    sample_file = parent_ev / "raw_cdr.csv"
    sample_bytes = b"a,b\n1,2\n"
    sample_file.write_bytes(sample_bytes)

    # Protected system-managed directories must be rejected (reports, workspaces, models)
    for protected in (
        settings.reports_output_root,
        settings.case_workspaces_root,
        settings.local_models_dir,
    ):
        val = client.post(
            f"/api/v1/cases/{c1_id}/validate-folder",
            headers=io1_h,
            json={"folder_path": str(protected)},
        )
        assert val.status_code == 200
        assert val.json()["is_valid"] is False

    # Symlink folder must be rejected when OS permits creating symlinks
    symlink_dir = tmp_path / "symlink_evidence"
    try:
        os.symlink(other_ev, symlink_dir, target_is_directory=True)
    except OSError:
        symlink_dir = None
    if symlink_dir is not None:
        sym_resp = client.post(
            f"/api/v1/cases/{c1_id}/validate-folder",
            headers=io1_h,
            json={"folder_path": str(symlink_dir)},
        )
        assert sym_resp.status_code == 200
        assert sym_resp.json()["is_valid"] is False

    # Assign parent_ev to Case 1
    ok_assign = client.post(
        f"/api/v1/cases/{c1_id}/evidence-folder",
        headers=io1_h,
        json={"folder_path": str(parent_ev)},
    )
    assert ok_assign.status_code == 200
    assert sample_file.read_bytes() == sample_bytes

    # Duplicate exact folder for Case 2 (same officer) or Case 3 (other officer) must fail (422)
    dup_resp = client.post(
        f"/api/v1/cases/{c2_id}/evidence-folder",
        headers=io1_h,
        json={"folder_path": str(parent_ev)},
    )
    assert dup_resp.status_code == 422

    cross_officer_dup = client.post(
        f"/api/v1/cases/{c3_id}/evidence-folder",
        headers=io2_h,
        json={"folder_path": str(parent_ev)},
    )
    assert cross_officer_dup.status_code == 422

    # Nested child folder inside Case 1's folder must fail (422)
    nested_resp = client.post(
        f"/api/v1/cases/{c2_id}/evidence-folder",
        headers=io1_h,
        json={"folder_path": str(child_ev)},
    )
    assert nested_resp.status_code == 422

    # Once evidence_files exist for Case 1, reassigning folder even with confirm_reassign=True is blocked (409)
    with SessionLocal() as db:
        import uuid

        db.add(
            EvidenceFile(
                case_id=uuid.UUID(c1_id),
                relative_path="raw_cdr.csv",
                original_filename="raw_cdr.csv",
                file_extension=".csv",
                file_size_bytes=len(sample_bytes),
                sha256_hash="a" * 64,
            )
        )
        db.commit()

    blocked_reassign = client.post(
        f"/api/v1/cases/{c1_id}/evidence-folder",
        headers=io1_h,
        json={"folder_path": str(other_ev), "confirm_reassign": True},
    )
    assert blocked_reassign.status_code == 409


def test_persistent_case_conversation_restore_and_strict_isolation(m3_client) -> None:
    client, _SessionLocal, _settings, admin_h, io1_h, io2_h = m3_client

    case_a = _create_case(client, io1_h, "FIR-2026-401", "Case Alpha")
    case_b = _create_case(client, io1_h, "FIR-2026-402", "Case Beta")

    # Admin strictly blocked from conversation memory (FR-1.3)
    assert client.get(f"/api/v1/cases/{case_a}/memory", headers=admin_h).status_code == 403
    assert (
        client.post(
            f"/api/v1/cases/{case_a}/memory/messages",
            headers=admin_h,
            json={"role": "user", "content": "Unauthorized"},
        ).status_code
        == 403
    )

    # Persist Tamil + English messages in Case A (FR-11.1, FR-11.2)
    m1 = client.post(
        f"/api/v1/cases/{case_a}/memory/messages",
        headers=io1_h,
        json={
            "role": "user",
            "content": "Note suspect mobile +91 9876543210 from initial complaint.",
            "language": "en",
        },
    )
    assert m1.status_code == 201
    m2 = client.post(
        f"/api/v1/cases/{case_a}/memory/messages",
        headers=io1_h,
        json={
            "role": "user",
            "content": "இந்த வழக்கின் வங்கி கணக்கை சரிபார்க்கவும்.",
            "language": "ta",
        },
    )
    assert m2.status_code == 201

    # Close and reopen Case A, then verify full conversation history restores cleanly
    client.patch(
        f"/api/v1/cases/{case_a}/status",
        headers=io1_h,
        json={"status": "closed", "reason": "Pending bank reply."},
    )
    client.patch(
        f"/api/v1/cases/{case_a}/status",
        headers=io1_h,
        json={"status": "reopened", "reason": "Bank statement received."},
    )

    mem_a = client.get(f"/api/v1/cases/{case_a}/memory", headers=io1_h)
    assert mem_a.status_code == 200
    data_a = mem_a.json()
    assert data_a["message_count"] == 2
    assert data_a["messages"][0]["content"].startswith("Note suspect mobile")
    assert data_a["messages"][1]["language"] == "ta"

    # Case B (even owned by same officer!) must have ZERO Case A messages (FR-11.3)
    mem_b = client.get(f"/api/v1/cases/{case_b}/memory", headers=io1_h)
    assert mem_b.status_code == 200
    assert mem_b.json()["message_count"] == 0
    assert mem_b.json()["messages"] == []

    # Officer Two cannot read or write Officer One's case memory
    assert client.get(f"/api/v1/cases/{case_a}/memory", headers=io2_h).status_code == 403


def test_cross_case_common_data_identification_with_sources_and_no_fabrication(
    m3_client,
) -> None:
    client, _SessionLocal, _settings, admin_h, io1_h, io2_h = m3_client

    case_1 = _create_case(client, io1_h, "FIR-2026-501", "Mule Probe 1")
    case_2 = _create_case(client, io1_h, "FIR-2026-502", "Mule Probe 2")
    case_other = _create_case(client, io2_h, "FIR-2026-503", "Other Officer Case")

    # Admin blocked from FR-2.4 endpoints
    assert (
        client.get(f"/api/v1/cases/{case_1}/cross-case-matches", headers=admin_h).status_code
        == 403
    )

    # Empty indicators -> zero fabricated matches and honest coverage note
    empty_resp = client.get(f"/api/v1/cases/{case_1}/cross-case-matches", headers=io1_h)
    assert empty_resp.status_code == 200
    assert empty_resp.json()["matches"] == []
    assert empty_resp.json()["parsed_evidence_available"] is False

    # Register all 5 FR-2.4 indicator types across Case 1 & Case 2 (and matching phone in Officer Two's case)
    indicators_c1 = [
        ("phone", "+91 98765-43210", "FIR complaint p.1"),
        ("imei", "356938035643809", "Handset seizure memo"),
        ("bank_account", "SBIN0001234-998877", "Victim bank slip"),
        ("name", "Ramesh Kumar", "Complaint narrative"),
        ("ip_address", "203.0.113.45", "Login alert email"),
    ]
    indicators_c2 = [
        ("phone", "9876543210", "Case 502 FIR"),
        ("imei", "356938035643809", "Case 502 tower dump"),
        ("bank_account", "sbin0001234998877", "Case 502 freeze request"),
        ("name", "  ramesh   kumar ", "Case 502 witness note"),
        ("ip_address", "203.0.113.45", "Case 502 web log"),
    ]

    for itype, val, src in indicators_c1:
        r = client.post(
            f"/api/v1/cases/{case_1}/indicators",
            headers=io1_h,
            json={"indicator_type": itype, "raw_value": val, "source_reference": src},
        )
        assert r.status_code == 201

    for itype, val, src in indicators_c2:
        r = client.post(
            f"/api/v1/cases/{case_2}/indicators",
            headers=io1_h,
            json={"indicator_type": itype, "raw_value": val, "source_reference": src},
        )
        assert r.status_code == 201

    # Register same phone in Officer Two's isolated case (must NEVER leak to Officer One!)
    client.post(
        f"/api/v1/cases/{case_other}/indicators",
        headers=io2_h,
        json={
            "indicator_type": "phone",
            "raw_value": "9876543210",
            "source_reference": "Officer Two secret case",
        },
    )

    matches_resp = client.get(f"/api/v1/cases/{case_1}/cross-case-matches", headers=io1_h)
    assert matches_resp.status_code == 200
    body = matches_resp.json()
    assert body["parsed_evidence_available"] is False
    assert len(body["matches"]) == 5

    matched_types = {m["indicator_type"]: m for m in body["matches"]}
    assert set(matched_types.keys()) == {"phone", "imei", "bank_account", "name", "ip_address"}
    assert all(m["matched_crime_number"] == "FIR-2026-502" for m in body["matches"])
    assert matched_types["phone"]["current_case_source_reference"] == "FIR complaint p.1"
    assert matched_types["phone"]["matched_source_reference"] == "Case 502 FIR"
    assert matched_types["name"]["ambiguity_warning"] is not None
    assert "non-unique" in matched_types["name"]["ambiguity_warning"]


def test_concurrent_audit_sequence_integrity(m3_client) -> None:
    _client, SessionLocal, _settings, _admin_h, _io1_h, _io2_h = m3_client

    def _write_one(idx: int) -> None:
        with SessionLocal() as db:
            append_audit_log(
                db,
                actor_id=None,
                actor_username="concurrency_probe",
                actor_role="system",
                action="CONCURRENT_TEST",
                resource_type="test",
                resource_id=str(idx),
                outcome="success",
            )
            db.commit()

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(_write_one, range(12)))

    with SessionLocal() as db:
        rows = db.execute(select(AuditLog).order_by(AuditLog.sequence_no.asc())).scalars().all()
        seqs = [r.sequence_no for r in rows]
        assert seqs == list(range(1, len(rows) + 1))
        for i in range(1, len(rows)):
            assert rows[i].prev_entry_hash == rows[i - 1].entry_hash
