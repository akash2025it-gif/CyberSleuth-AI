"""Milestone 8 tests: Production Readiness, 100k Scale/Memory, Recovery, Offline Scan, & PostgreSQL 16 DDL."""

from __future__ import annotations

import hashlib
import io
import re
import time
import tracemalloc
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.local_llm import inspect_local_model_status
from app.core.config import Settings, get_settings
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import CDRRecord, EvidenceProcessingJob, ProcessingJobStatus, User
from app.parsers.document_parser import inspect_ocr_engine_status
from app.services.processing_service import recover_interrupted_jobs_on_startup


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_m8_env(tmp_path: Path, monkeypatch):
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
        session_secret_key="m8-production-readiness-secret-key-32c!",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "storage_cases",
        reports_output_root=tmp_path / "generated_reports",
        audit_export_root=tmp_path / "audit_exports",
        local_models_dir=tmp_path / "models",
    )
    (tmp_path / "models").mkdir(parents=True, exist_ok=True)

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.reports.document_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.audit_service.get_settings", lambda: test_settings)

    with TestingSession() as db:
        admin = User(
            username="admin_m8",
            full_name="Admin M8",
            role=UserRole.ADMINISTRATOR.value,
            password_hash=hash_password("AdminM8#2026!", rounds=10),
        )
        io1 = User(
            username="io1_m8",
            full_name="Inspector One M8",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoOneM8#2026!", rounds=10),
        )
        io2 = User(
            username="io2_m8",
            full_name="Inspector Two M8",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoTwoM8#2026!", rounds=10),
        )
        db.add_all([admin, io1, io2])
        db.commit()
        io1_id = io1.id

    client = TestClient(app)
    return (
        client,
        TestingSession,
        engine,
        test_settings,
        io1_id,
        _login(client, "admin_m8", "AdminM8#2026!"),
        _login(client, "io1_m8", "IoOneM8#2026!"),
        _login(client, "io2_m8", "IoTwoM8#2026!"),
    )


def test_m8_100k_cdr_benchmark_memory_and_startup_recovery(tmp_path: Path, monkeypatch) -> None:
    client, TestingSession, engine, _settings, io1_id, _admin_h, io1_h, _io2_h = _setup_m8_env(
        tmp_path, monkeypatch
    )
    try:
        ev_dir = tmp_path / "ev_m8_100k"
        ev_dir.mkdir(parents=True, exist_ok=True)
        big_cdr = ev_dir / "cdr_100k_m8.csv"
        rows = ["Calling Number,Called Number,Call Date Time,Duration,IMEI"]
        rows.extend(
            f"9876543210,91234{idx % 10000:05d},2026-12-01 12:00:00,45,356789012345678"
            for idx in range(100_000)
        )
        big_cdr.write_text("\n".join(rows) + "\n", encoding="utf-8")

        tail_cdr = ev_dir / "cdr_tail_m8.csv"
        tail_cdr.write_text(
            "Calling Number,Called Number,Call Date Time,Duration,IMEI\n"
            "9876543210,9988776655,2026-12-02 09:30:00,60,356789012345678\n",
            encoding="utf-8",
        )

        c_res = client.post(
            "/api/v1/cases",
            headers=io1_h,
            json={
                "crime_number": "FIR-2026-M8-SCALE",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "100k Scale & Recovery Case",
                "incident_date": date(2026, 12, 1).isoformat(),
                "description": "Synthetic 100k CDR benchmark and crash recovery verification.",
            },
        )
        assert c_res.status_code == 201, c_res.text
        cid = c_res.json()["id"]
        assert (
            client.post(
                f"/api/v1/cases/{cid}/evidence-folder",
                headers=io1_h,
                json={"folder_path": str(ev_dir)},
            ).status_code
            == 200
        )
        scan = client.post(f"/api/v1/cases/{cid}/evidence/scan", headers=io1_h)
        assert scan.status_code == 200
        by_name = {f["original_filename"]: f for f in scan.json()["files"]}

        tracemalloc.start()
        t0 = time.perf_counter()
        proc = client.post(
            f"/api/v1/cases/{cid}/evidence/process",
            headers=io1_h,
            json={
                "confirm_processing": True,
                "file_ids": [by_name["cdr_100k_m8.csv"]["id"]],
            },
        )
        elapsed = time.perf_counter() - t0
        _cur_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = peak_mem / (1024 * 1024)
        print(f"\n[M8_BENCHMARK] 100k CDR: elapsed={elapsed:.2f}s, peak_heap={peak_mb:.2f} MiB")

        assert proc.status_code == 200, proc.text
        assert proc.json()["total_parsed_rows"] == 100_000
        assert proc.json()["total_rejected_rows"] == 0
        assert elapsed < 60.0
        assert peak_mb < 512.0

        # Simulate crash leaving an orphaned RUNNING job with 1 completed file and 1 pending file
        with TestingSession() as db:
            stale_job = EvidenceProcessingJob(
                case_id=uuid.UUID(cid),
                initiated_by_id=io1_id,
                job_type="parse",
                status=ProcessingJobStatus.RUNNING.value,
                selected_file_ids_json=[
                    by_name["cdr_100k_m8.csv"]["id"],
                    by_name["cdr_tail_m8.csv"]["id"],
                ],
                completed_file_ids_json=[by_name["cdr_100k_m8.csv"]["id"]],
                total_files=2,
                completed_files=1,
                total_rows_read=100_000,
                total_parsed_rows=100_000,
            )
            db.add(stale_job)
            db.commit()
            stale_job_id = stale_job.id

            recovered_count = recover_interrupted_jobs_on_startup(db)
            assert recovered_count == 1
            refreshed = db.get(EvidenceProcessingJob, stale_job_id)
            assert refreshed is not None
            assert refreshed.status == ProcessingJobStatus.INTERRUPTED.value

        # Resuming completes cdr_tail_m8.csv without duplicating cdr_100k_m8.csv
        resumed = client.post(
            f"/api/v1/cases/{cid}/evidence/jobs/{stale_job_id}/resume",
            headers=io1_h,
        )
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["status"] == ProcessingJobStatus.COMPLETED.value
        assert resumed.json()["completed_files"] == 2
        assert resumed.json()["total_parsed_rows"] == 100_001

        with TestingSession() as db:
            total_cdr = db.execute(
                select(func.count(CDRRecord.id)).where(CDRRecord.case_id == uuid.UUID(cid))
            ).scalar_one()
            assert total_cdr == 100_001
    finally:
        engine.dispose()


def test_m8_batch_failure_isolation_and_dependency_honesty(tmp_path: Path, monkeypatch) -> None:
    client, _SessionLocal, engine, settings, _io1_id, _admin_h, io1_h, _io2_h = _setup_m8_env(
        tmp_path, monkeypatch
    )
    try:
        ev_dir = tmp_path / "ev_m8_isolation"
        ev_dir.mkdir(parents=True, exist_ok=True)
        (ev_dir / "valid_cdr.csv").write_text(
            "Calling Number,Called Number,Call Date Time,Duration\n"
            "9876543210,9123456780,2026-12-01 10:00:00,30\n",
            encoding="utf-8",
        )
        # Corrupt XLSX payload (not a valid zip/xlsx)
        (ev_dir / "corrupt_cdr.xlsx").write_bytes(b"NOT_A_VALID_XLSX_BINARY")

        cid = client.post(
            "/api/v1/cases",
            headers=io1_h,
            json={
                "crime_number": "FIR-2026-M8-FAILISO",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "Batch Failure Isolation Case",
                "incident_date": date(2026, 12, 1).isoformat(),
                "description": "Verify corrupt file does not abort valid batch files.",
            },
        ).json()["id"]
        assert (
            client.post(
                f"/api/v1/cases/{cid}/evidence-folder",
                headers=io1_h,
                json={"folder_path": str(ev_dir)},
            ).status_code
            == 200
        )
        scan = client.post(f"/api/v1/cases/{cid}/evidence/scan", headers=io1_h)
        assert scan.status_code == 200
        by_name = {f["original_filename"]: f for f in scan.json()["files"]}

        proc = client.post(
            f"/api/v1/cases/{cid}/evidence/process",
            headers=io1_h,
            json={
                "confirm_processing": True,
                "file_ids": [by_name["corrupt_cdr.xlsx"]["id"], by_name["valid_cdr.csv"]["id"]],
            },
        )
        assert proc.status_code == 200, proc.text
        pdata = proc.json()
        assert pdata["failed_files"] == 1
        assert pdata["total_parsed_rows"] == 1

        # Verify honest local dependency status when GGUF / llama.cpp / Tesseract are missing
        llm_status = inspect_local_model_status(settings, include_discovered=True)
        assert llm_status.offline_only is True
        assert llm_status.model_file_present is False
        assert llm_status.llm_available is False

        tess_info = inspect_ocr_engine_status(settings.tesseract_cmd_path)
        if not tess_info["ocr_available"]:
            assert "tesseract" in tess_info["status_message"].lower() or "not found" in tess_info["status_message"].lower()
    finally:
        engine.dispose()


def test_m8_offline_no_cloud_sdks_and_postgresql16_ddl_with_audit_triggers() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    backend_app = repo_root / "backend" / "app"
    frontend_src = repo_root / "frontend" / "src"

    forbidden_cloud_patterns = [
        re.compile(r"\bimport\s+(openai|anthropic|cohere|groq|mistralai)\b"),
        re.compile(r"\bfrom\s+(openai|anthropic|cohere|groq|google\.generativeai)\b"),
        re.compile(r"bedrock-runtime", re.IGNORECASE),
        re.compile(r"https://api\.(openai|anthropic|cohere|groq|mistral)\.com", re.IGNORECASE),
        re.compile(r"generativelanguage\.googleapis\.com", re.IGNORECASE),
    ]
    for root in (backend_app, frontend_src):
        for file_path in root.rglob("*"):
            if file_path.suffix not in {".py", ".ts", ".tsx"}:
                continue
            text_content = file_path.read_text(encoding="utf-8")
            for pat in forbidden_cloud_patterns:
                assert not pat.search(text_content), f"Forbidden cloud AI reference in {file_path}"

    # Verify full Alembic migration chain 0001 -> 0006 generates PostgreSQL 16 DDL including audit triggers
    alembic_ini = repo_root / "backend" / "alembic.ini"
    cfg = Config(
        str(alembic_ini),
        cmd_opts=SimpleNamespace(
            x=["database_url=postgresql+psycopg://postgres:postgres@127.0.0.1:5432/cybersleuth_ai"]
        ),
    )
    cfg.set_main_option("script_location", str(repo_root / "backend" / "alembic"))
    sql_buf = io.StringIO()
    cfg.output_buffer = sql_buf
    command.upgrade(cfg, "head", sql=True)
    ddl_sql = sql_buf.getvalue()
    assert "CREATE TABLE audit_logs" in ddl_sql
    assert "CREATE TRIGGER trg_audit_logs_append_only" in ddl_sql
    assert "CREATE TABLE generated_documents" in ddl_sql


def test_m8_final_security_regression_rbac_integrity_and_isolation(tmp_path: Path, monkeypatch) -> None:
    client, SessionLocal, engine, settings, _io1_id, admin_h, io1_h, io2_h = _setup_m8_env(
        tmp_path, monkeypatch
    )
    try:
        ev1 = tmp_path / "ev_sec_1"
        ev1.mkdir(parents=True, exist_ok=True)
        cdr_file = ev1 / "cdr_sec.csv"
        cdr_file.write_text(
            "Calling Number,Called Number,Call Date Time,Duration\n"
            "9876543210,9123456780,2026-12-01 10:00:00,30\n",
            encoding="utf-8",
        )
        orig_sha = hashlib.sha256(cdr_file.read_bytes()).hexdigest()

        cid1 = client.post(
            "/api/v1/cases",
            headers=io1_h,
            json={
                "crime_number": "FIR-2026-M8-SEC1",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "Final Security Regression Case",
                "incident_date": date(2026, 12, 1).isoformat(),
                "description": "Security & integrity regression verification.",
            },
        ).json()["id"]
        assert client.post(f"/api/v1/cases/{cid1}/evidence-folder", headers=io1_h, json={"folder_path": str(ev1)}).status_code == 200
        scan = client.post(f"/api/v1/cases/{cid1}/evidence/scan", headers=io1_h)
        assert scan.status_code == 200
        fid = scan.json()["files"][0]["id"]

        # Tamper with evidence file after scan -> processing rejects with mismatch
        cdr_file.write_text("TAMPERED,FILE\n", encoding="utf-8")
        proc_tampered = client.post(
            f"/api/v1/cases/{cid1}/evidence/process",
            headers=io1_h,
            json={"confirm_processing": True, "file_ids": [fid]},
        )
        assert proc_tampered.status_code == 200
        assert proc_tampered.json()["failed_files"] == 1

        # Restore file & re-scan -> generate report -> verify RBAC & isolation
        cdr_file.write_text(
            "Calling Number,Called Number,Call Date Time,Duration\n"
            "9876543210,9123456780,2026-12-01 10:00:00,30\n",
            encoding="utf-8",
        )
        assert hashlib.sha256(cdr_file.read_bytes()).hexdigest() == orig_sha
        assert client.post(f"/api/v1/cases/{cid1}/evidence/scan", headers=io1_h).status_code == 200
        assert client.post(f"/api/v1/cases/{cid1}/evidence/process", headers=io1_h, json={"confirm_processing": True}).status_code == 200

        doc_res = client.post(
            f"/api/v1/cases/{cid1}/reports/generate",
            headers=io1_h,
            json={
                "document_type": "case_summary",
                "output_format": "pdf",
                "officer_designation": "Inspector",
                "confirm_generation": True,
            },
        )
        assert doc_res.status_code == 201
        doc_id = doc_res.json()["id"]

        # RBAC & cross-officer isolation
        assert client.get(f"/api/v1/cases/{cid1}", headers=io2_h).status_code == 403
        assert client.get(f"/api/v1/cases/{cid1}", headers=admin_h).status_code == 403
        assert client.get(f"/api/v1/cases/{cid1}/reports/{doc_id}/download", headers=io2_h).status_code == 403
        assert client.get("/api/v1/admin/audit-logs/verify", headers=io1_h).status_code == 403

        # Verify intact audit chain
        ver = client.get("/api/v1/admin/audit-logs/verify", headers=admin_h)
        assert ver.status_code == 200 and ver.json()["chain_valid"] is True

        # Tamper with audit row -> chain verification fails
        with SessionLocal() as db:
            db.execute(text("UPDATE audit_logs SET outcome = 'tampered' WHERE sequence_no = 1"))
            db.commit()
        ver_bad = client.get("/api/v1/admin/audit-logs/verify", headers=admin_h)
        assert ver_bad.status_code == 200 and ver_bad.json()["chain_valid"] is False
        assert ver_bad.json()["broken_sequence_no"] == 1
    finally:
        engine.dispose()
