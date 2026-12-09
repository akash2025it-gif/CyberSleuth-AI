"""Milestone 4 Stage 5 integration & scale tests: evidence APIs, RBAC, batch isolation, resume, OCR, and 100k CDR."""

from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import CDRRecord, EvidenceProcessingJob, ProcessingJobStatus, User


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _setup_users_and_client(tmp_path: Path, monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = create_app()

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    test_settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="test-m4-secret-key-at-least-32-chars!!",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "storage_cases",
        reports_output_root=tmp_path / "generated_reports",
        audit_export_root=tmp_path / "audit_exports",
        local_models_dir=tmp_path / "models",
    )
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)

    with TestingSession() as db:
        admin = User(
            username="admin_m4",
            full_name="Admin M4",
            role=UserRole.ADMINISTRATOR.value,
            password_hash=hash_password("AdminPass#2026!", rounds=10),
        )
        io1 = User(
            username="io1_m4",
            full_name="Inspector One M4",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoOnePass#2026!", rounds=10),
        )
        io2 = User(
            username="io2_m4",
            full_name="Inspector Two M4",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoTwoPass#2026!", rounds=10),
        )
        db.add_all([admin, io1, io2])
        db.commit()
        db.refresh(admin)
        db.refresh(io1)
        db.refresh(io2)

    client = TestClient(app)
    return client, TestingSession, engine, io1, io2, admin


def test_m4_end_to_end_scan_confirm_process_isolation_and_rbac(
    tmp_path: Path, monkeypatch
) -> None:
    client, _TestingSession, engine, _io1, _io2, _admin = _setup_users_and_client(tmp_path, monkeypatch)
    try:
        return _run_m4_e2e_test(client, tmp_path, monkeypatch)
    finally:
        engine.dispose()


def _run_m4_e2e_test(client: TestClient, tmp_path: Path, monkeypatch) -> None:
    io1_tok = _login(client, "io1_m4", "IoOnePass#2026!")
    io2_tok = _login(client, "io2_m4", "IoTwoPass#2026!")
    admin_tok = _login(client, "admin_m4", "AdminPass#2026!")

    ev_dir = tmp_path / "evidence_case_m4"
    ev_dir.mkdir()

    cdr_path = ev_dir / "suspect_cdr.csv"
    cdr_bytes = (
        "Operator: Airtel\n"
        "Calling Number,Called Number,Call Date Time,Duration,Call Type,IMEI\n"
        "9876543210,9123456789,2026-12-01 23:10:00,60,CALL-OUT,356789012345678\n"
        "9876543210,9000000001,BAD_DATE,10,CALL-OUT,356789012345678\n"
    ).encode("utf-8")
    cdr_path.write_bytes(cdr_bytes)

    bank_path = ev_dir / "bank_records.csv"
    bank_path.write_text(
        "Txn Date,Narration,Debit,Credit,Balance\n"
        "2026-12-01 23:15:00,UPI/DR/433600112233/FRAUD/HDFC,25000.00,,75000.00\n",
        encoding="utf-8",
    )

    tamper_path = ev_dir / "tampered_ipdr.csv"
    tamper_path.write_text(
        "Source IP,Destination IP,Source Port,Destination Port\n10.0.0.1,203.0.113.5,50000,443\n",
        encoding="utf-8",
    )

    img_path = ev_dir / "cheque.png"
    img_path.write_bytes(b"\x89PNG\r\n\x1a\nfakeimg")

    # 1. Create case & assign folder manually
    c_res = client.post(
        "/api/v1/cases",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={
            "crime_number": "CR-2026-M4-API",
            "incident_date": "2026-12-01",
            "police_station": "Cyber Crime PS",
            "district": "Chennai",
            "title": "M4 API End-to-End Test",
            "description": "Tests scan, SHA-256, confirmation, processing, and RBAC.",
        },
    )
    assert c_res.status_code == 201
    case_id = c_res.json()["id"]

    f_res = client.post(
        f"/api/v1/cases/{case_id}/evidence-folder",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={"folder_path": str(ev_dir), "confirm_reassign": False},
    )
    assert f_res.status_code == 200

    # 2. Scan folder (read-only, zero records parsed automatically)
    scan_res = client.post(
        f"/api/v1/cases/{case_id}/evidence/scan",
        headers={"Authorization": f"Bearer {io1_tok}"},
    )
    assert scan_res.status_code == 200
    scan_body = scan_res.json()
    assert scan_body["scanned_count"] == 4
    files_by_name = {f["original_filename"]: f for f in scan_body["files"]}

    # Verify zero auto-parsed rows after scan
    cdr_before = client.get(
        f"/api/v1/cases/{case_id}/evidence/records/cdr",
        headers={"Authorization": f"Bearer {io1_tok}"},
    )
    assert cdr_before.status_code == 200
    assert cdr_before.json()["total_count"] == 0

    # 3. Subset selection & category confirmation + deselect image
    patch_img = client.patch(
        f"/api/v1/cases/{case_id}/evidence/files/{files_by_name['cheque.png']['id']}",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={"is_selected": False},
    )
    assert patch_img.status_code == 200
    assert patch_img.json()["processing_status"] == "skipped"

    patch_cdr = client.patch(
        f"/api/v1/cases/{case_id}/evidence/files/{files_by_name['suspect_cdr.csv']['id']}",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={"confirmed_category": "cdr", "is_selected": True},
    )
    assert patch_cdr.status_code == 200
    assert patch_cdr.json()["processing_status"] == "confirmed"

    # 4. Require explicit confirmation before parsing
    unconfirmed = client.post(
        f"/api/v1/cases/{case_id}/evidence/process",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={"confirm_processing": False},
    )
    assert unconfirmed.status_code == 400

    # Tamper one file post-scan to verify file-level failure isolation (other selected files still process!)
    tamper_path.write_text("tampered bytes", encoding="utf-8")

    proc_res = client.post(
        f"/api/v1/cases/{case_id}/evidence/process",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={"confirm_processing": True},
    )
    assert proc_res.status_code == 200
    job = proc_res.json()
    assert job["total_files"] == 3  # cheque.png deselected
    assert job["completed_files"] == 2
    assert job["failed_files"] == 1
    assert job["total_parsed_rows"] == 2  # 1 CDR + 1 Bank
    assert job["total_rejected_rows"] == 1  # 1 invalid CDR row
    assert job["status"] == "completed_with_warnings"

    # 5. Import report shows exact rejected row details & original bytes unchanged
    rep_res = client.get(
        f"/api/v1/cases/{case_id}/evidence/files/{files_by_name['suspect_cdr.csv']['id']}/report",
        headers={"Authorization": f"Bearer {io1_tok}"},
    )
    assert rep_res.status_code == 200
    rep = rep_res.json()
    assert rep["file"]["total_rows_read"] == 2
    assert rep["file"]["parsed_rows_count"] == 1
    assert rep["file"]["rejected_rows_count"] == 1
    assert rep["rejected_rows"][0]["reason_code"] == "INVALID_CALL_TIMESTAMP"
    assert cdr_path.read_bytes() == cdr_bytes

    # 6. Parsed records retain source traceability
    cdr_after = client.get(
        f"/api/v1/cases/{case_id}/evidence/records/cdr",
        headers={"Authorization": f"Bearer {io1_tok}"},
    )
    assert cdr_after.status_code == 200
    assert cdr_after.json()["total_count"] == 1
    cdr_row = cdr_after.json()["items"][0]
    assert cdr_row["source_row_number"] == 3
    assert cdr_row["raw_reference"] == "suspect_cdr.csv:row:3"
    assert cdr_row["source_sha256_hash"] == files_by_name["suspect_cdr.csv"]["sha256_hash"]

    # 7. Admin and other officers strictly blocked (403)
    for tok in (admin_tok, io2_tok):
        r1 = client.post(
            f"/api/v1/cases/{case_id}/evidence/scan",
            headers={"Authorization": f"Bearer {tok}"},
        )
        r2 = client.get(
            f"/api/v1/cases/{case_id}/evidence/records/cdr",
            headers={"Authorization": f"Bearer {tok}"},
        )
        r3 = client.post(
            f"/api/v1/cases/{case_id}/evidence/ocr",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "confirm_ocr": True,
                "file_ids": [files_by_name["cheque.png"]["id"]],
            },
        )
        assert r1.status_code == 403
        assert r2.status_code == 403
        assert r3.status_code == 403

    # 8. Optional OCR requires confirm_ocr=true and reports unavailability honestly when Tesseract is missing
    ocr_unconfirmed = client.post(
        f"/api/v1/cases/{case_id}/evidence/ocr",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={
            "confirm_ocr": False,
            "file_ids": [files_by_name["cheque.png"]["id"]],
        },
    )
    assert ocr_unconfirmed.status_code == 400

    monkeypatch.setattr("shutil.which", lambda _name: None)
    ocr_res = client.post(
        f"/api/v1/cases/{case_id}/evidence/ocr",
        headers={"Authorization": f"Bearer {io1_tok}"},
        json={
            "confirm_ocr": True,
            "file_ids": [files_by_name["cheque.png"]["id"]],
        },
    )
    assert ocr_res.status_code == 200
    assert ocr_res.json()["ocr_available"] is False


def test_resumable_processing_job_prevents_duplicates_and_handles_100k_cdr(
    tmp_path: Path, monkeypatch
) -> None:
    client, TestingSession, engine, io1, _, _ = _setup_users_and_client(tmp_path, monkeypatch)
    try:
        io1_tok = _login(client, "io1_m4", "IoOnePass#2026!")

        ev_dir = tmp_path / "scale_case"
        ev_dir.mkdir()

        # File A: 100,000-row CDR CSV to verify chunked performance & exact counts
        big_cdr = ev_dir / "cdr_100k.csv"
        lines = ["Calling Number,Called Number,Call Date Time,Duration,IMEI"]
        lines.extend(
            f"9876543210,91234{idx % 10000:05d},2026-12-01 12:00:00,30,356789012345678"
            for idx in range(100_000)
        )
        big_cdr.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # File B: small CDR CSV for resume checkpoint test
        small_cdr = ev_dir / "cdr_small.csv"
        small_cdr.write_text(
            "Calling Number,Called Number,Call Date Time,Duration\n9888877777,9111122222,2026-12-02 01:00:00,15\n",
            encoding="utf-8",
        )

        c_res = client.post(
            "/api/v1/cases",
            headers={"Authorization": f"Bearer {io1_tok}"},
            json={
                "crime_number": "CR-2026-SCALE",
                "incident_date": "2026-12-01",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "100k CDR Scale & Resume Test",
                "description": "Benchmarks 100k CDR parsing and resume safety.",
            },
        )
        case_id = c_res.json()["id"]
        client.post(
            f"/api/v1/cases/{case_id}/evidence-folder",
            headers={"Authorization": f"Bearer {io1_tok}"},
            json={"folder_path": str(ev_dir), "confirm_reassign": False},
        )
        scan_res = client.post(
            f"/api/v1/cases/{case_id}/evidence/scan",
            headers={"Authorization": f"Bearer {io1_tok}"},
        )
        assert scan_res.status_code == 200
        by_name = {f["original_filename"]: f for f in scan_res.json()["files"]}

        t0 = time.perf_counter()
        proc_big = client.post(
            f"/api/v1/cases/{case_id}/evidence/process",
            headers={"Authorization": f"Bearer {io1_tok}"},
            json={
                "confirm_processing": True,
                "file_ids": [by_name["cdr_100k.csv"]["id"]],
            },
        )
        elapsed = time.perf_counter() - t0
        print(f"\n[BENCHMARK] 100,000-row CDR CSV parse + SQLite insert: {elapsed:.2f}s")
        assert proc_big.status_code == 200
        assert proc_big.json()["total_parsed_rows"] == 100_000
        assert proc_big.json()["total_rejected_rows"] == 0
        assert elapsed < 60.0

        # Simulate an interrupted batch job where cdr_100k.csv already finished, and cdr_small.csv remains
        with TestingSession() as db:
            resumed_job = EvidenceProcessingJob(
                case_id=uuid.UUID(case_id),
                initiated_by_id=io1.id,
                job_type="parse",
                status=ProcessingJobStatus.INTERRUPTED.value,
                selected_file_ids_json=[
                    by_name["cdr_100k.csv"]["id"],
                    by_name["cdr_small.csv"]["id"],
                ],
                completed_file_ids_json=[by_name["cdr_100k.csv"]["id"]],
                total_files=2,
                completed_files=1,
                total_rows_read=100_000,
                total_parsed_rows=100_000,
            )
            db.add(resumed_job)
            db.commit()
            resumed_job_id = resumed_job.id

        resume_res = client.post(
            f"/api/v1/cases/{case_id}/evidence/jobs/{resumed_job_id}/resume",
            headers={"Authorization": f"Bearer {io1_tok}"},
        )
        assert resume_res.status_code == 200
        assert resume_res.json()["completed_files"] == 2
        assert resume_res.json()["total_parsed_rows"] == 100_001
        with TestingSession() as db:
            total_cdr_in_db = db.execute(
                select(func.count(CDRRecord.id)).where(CDRRecord.case_id == uuid.UUID(case_id))
            ).scalar_one()
            assert total_cdr_in_db == 100_001
    finally:
        engine.dispose()
