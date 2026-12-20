"""Stage 2 tests: Browser streaming evidence uploads, private storage, SHA-256 & async job worker."""

from __future__ import annotations

import hashlib
import io
import time
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rate_limit import login_rate_limiter
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import CDRRecord, EvidenceFile, EvidenceProcessingJob, ProcessingJobStatus, User
from app.services.job_worker import evidence_job_worker
from app.services.processing_service import recover_interrupted_jobs_on_startup
from app.storage.evidence_storage import LocalPrivateEvidenceStorage, S3CompatibleEvidenceStorage


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_stage2_env(tmp_path: Path, monkeypatch, *, max_upload_bytes: int = 2 * 1024 * 1024):
    login_rate_limiter.clear_all()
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
        deployment_mode="desktop",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="stage2-upload-worker-test-secret-key-32c!",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "private_workspaces",
        reports_output_root=tmp_path / "generated_reports",
        audit_export_root=tmp_path / "audit_exports",
        local_models_dir=tmp_path / "models",
        max_evidence_upload_bytes=max_upload_bytes,
    )
    (tmp_path / "models").mkdir(parents=True, exist_ok=True)

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.processing_service.get_settings", lambda: test_settings)

    with TestingSession() as db:
        admin = User(
            username="admin_s2",
            full_name="Admin S2",
            role=UserRole.ADMINISTRATOR.value,
            password_hash=hash_password("AdminS2#2026!", rounds=10),
        )
        io1 = User(
            username="io1_s2",
            full_name="Inspector One S2",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoOneS2#2026!", rounds=10),
        )
        io2 = User(
            username="io2_s2",
            full_name="Inspector Two S2",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoTwoS2#2026!", rounds=10),
        )
        db.add_all([admin, io1, io2])
        db.commit()

    client = TestClient(app)
    return (
        client,
        TestingSession,
        engine,
        test_settings,
        _login(client, "admin_s2", "AdminS2#2026!"),
        _login(client, "io1_s2", "IoOneS2#2026!"),
        _login(client, "io2_s2", "IoTwoS2#2026!"),
    )


def _create_case(client: TestClient, headers: dict[str, str], crime_no: str) -> str:
    res = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "crime_number": crime_no,
            "police_station": "Cyber Crime PS",
            "district": "Chennai",
            "title": f"Stage 2 Upload Case {crime_no}",
            "incident_date": date(2026, 12, 5).isoformat(),
            "description": "Browser upload & background worker test case.",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_stage2_upload_validation_isolation_duplicates_and_integrity(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, engine, settings, admin_h, io1_h, io2_h = _setup_stage2_env(
        tmp_path, monkeypatch, max_upload_bytes=2048
    )
    try:
        cid = _create_case(client, io1_h, "FIR-2026-S2-UPL1")
        cdr_bytes = (
            b"Calling Number,Called Number,Call Date Time,Duration,IMEI\n"
            b"9876543210,9123456780,2026-12-05 14:15:00,90,352099001761481\n"
        )
        expected_sha = hashlib.sha256(cdr_bytes).hexdigest()

        # 1. Unauthenticated upload (fresh client without cookies) -> 401; Admin -> 403; cross-officer -> 403
        anon_client = TestClient(client.app)
        assert (
            anon_client.post(
                f"/api/v1/cases/{cid}/evidence/upload",
                files=[("files", ("cdr.csv", io.BytesIO(cdr_bytes), "text/csv"))],
            ).status_code
            == 401
        )
        assert (
            client.post(
                f"/api/v1/cases/{cid}/evidence/upload",
                headers=admin_h,
                files=[("files", ("cdr.csv", io.BytesIO(cdr_bytes), "text/csv"))],
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/cases/{cid}/evidence/upload",
                headers=io2_h,
                files=[("files", ("cdr.csv", io.BytesIO(cdr_bytes), "text/csv"))],
            ).status_code
            == 403
        )

        # 2. Valid upload + path traversal + executable + spoofed PDF magic + oversized rejected cleanly
        oversized = b"A,B\n" + (b"1,2\n" * 600)
        up_res = client.post(
            f"/api/v1/cases/{cid}/evidence/upload",
            headers=io1_h,
            files=[
                ("files", ("cdr_browser.csv", io.BytesIO(cdr_bytes), "text/csv")),
                ("files", ("../../evil.csv", io.BytesIO(cdr_bytes), "text/csv")),
                ("files", ("malware.exe", io.BytesIO(b"MZ_FAKE_EXE"), "application/octet-stream")),
                ("files", ("spoofed.pdf", io.BytesIO(b"MZ_NOT_A_PDF"), "application/pdf")),
                ("files", ("too_big.csv", io.BytesIO(oversized), "text/csv")),
            ],
        )
        assert up_res.status_code == 201, up_res.text
        body = up_res.json()
        assert len(body["uploaded_files"]) == 1
        assert len(body["rejected_files"]) == 4

        uf = body["uploaded_files"][0]
        assert uf["original_filename"] == "cdr_browser.csv"
        assert uf["sha256_hash"] == expected_sha
        assert uf["intake_source"] == "web_upload"
        assert uf["storage_backend"] == "private_local"
        assert "storage_key" not in uf
        assert str(settings.case_workspaces_root) not in str(uf)

        # Verify no .tmp_* leftover files remain in private case evidence dir
        ev_dir = settings.case_workspaces_root / cid / "evidence"
        assert list(ev_dir.glob(".tmp_*")) == []

        # 3. Duplicate upload with identical SHA-256 -> skipped_duplicates, no extra DB row
        dup_res = client.post(
            f"/api/v1/cases/{cid}/evidence/upload",
            headers=io1_h,
            files=[("files", ("cdr_copy.csv", io.BytesIO(cdr_bytes), "text/csv"))],
        )
        assert dup_res.status_code == 201
        assert len(dup_res.json()["uploaded_files"]) == 0
        assert len(dup_res.json()["skipped_duplicates"]) == 1

        # 4. Integrity verification works for web_upload without case.evidence_folder_path
        ver_res = client.post(f"/api/v1/cases/{cid}/evidence/verify-integrity", headers=io1_h)
        assert ver_res.status_code == 200, ver_res.text
        assert ver_res.json()["verified_count"] == 1
        assert ver_res.json()["mismatch_count"] == 0

        # 5. Incomplete stream cleanup check on storage abstraction directly
        storage = LocalPrivateEvidenceStorage(settings.case_workspaces_root)

        class _BrokenStream:
            def read(self, _n: int = -1) -> bytes:
                raise OSError("Simulated network drop")

        try:
            storage.save_stream(
                case_id=uuid.UUID(cid),
                original_filename="broken.csv",
                stream=_BrokenStream(),  # type: ignore[arg-type]
                max_bytes=2048,
            )
            raise AssertionError("Expected OSError")
        except OSError:
            pass
        assert list(ev_dir.glob(".tmp_*")) == []
    finally:
        engine.dispose()


def test_stage2_async_background_worker_progress_retry_and_recovery(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, engine, settings, _admin_h, io1_h, io2_h = _setup_stage2_env(
        tmp_path, monkeypatch
    )
    try:
        cid = _create_case(client, io1_h, "FIR-2026-S2-JOB1")
        cdr_bytes = (
            b"Calling Number,Called Number,Call Date Time,Duration,IMEI\n"
            b"9876543210,9123456780,2026-12-05 15:00:00,120,352099001761481\n"
            b"9876543210,9988776655,2026-12-05 16:00:00,45,352099001761481\n"
        )
        up = client.post(
            f"/api/v1/cases/{cid}/evidence/upload",
            headers=io1_h,
            files=[("files", ("cdr_async.csv", io.BytesIO(cdr_bytes), "text/csv"))],
        )
        assert up.status_code == 201
        fid = up.json()["uploaded_files"][0]["id"]

        # Enqueue async processing job
        proc = client.post(
            f"/api/v1/cases/{cid}/evidence/process",
            headers=io1_h,
            json={"confirm_processing": True, "file_ids": [fid], "async_mode": True},
        )
        assert proc.status_code == 200, proc.text
        job_id = proc.json()["id"]

        fut = evidence_job_worker.get_future(uuid.UUID(job_id))
        if fut is not None:
            fut.result(timeout=15)

        # Poll job status endpoint & enforce cross-officer isolation (403)
        assert client.get(f"/api/v1/cases/{cid}/evidence/jobs/{job_id}", headers=io2_h).status_code == 403
        st = client.get(f"/api/v1/cases/{cid}/evidence/jobs/{job_id}", headers=io1_h)
        assert st.status_code == 200, st.text
        sdata = st.json()
        assert sdata["status"] == ProcessingJobStatus.COMPLETED.value
        assert sdata["progress_percent"] == 100
        assert sdata["total_parsed_rows"] == 2

        with SessionLocal() as db:
            assert (
                db.execute(
                    select(func.count(CDRRecord.id)).where(CDRRecord.case_id == uuid.UUID(cid))
                ).scalar_one()
                == 2
            )
            # Simulate failed job state and verify retry succeeds without duplicating rows
            job_row = db.get(EvidenceProcessingJob, uuid.UUID(job_id))
            assert job_row is not None
            job_row.status = ProcessingJobStatus.FAILED.value
            job_row.error_summary = "Simulated transient worker failure"
            db.commit()

        retry_res = client.post(
            f"/api/v1/cases/{cid}/evidence/jobs/{job_id}/retry",
            headers=io1_h,
        )
        assert retry_res.status_code == 200, retry_res.text
        assert retry_res.json()["retry_count"] == 1
        fut2 = evidence_job_worker.get_future(uuid.UUID(job_id))
        if fut2 is not None:
            fut2.result(timeout=15)

        st2 = client.get(f"/api/v1/cases/{cid}/evidence/jobs/{job_id}", headers=io1_h).json()
        for _ in range(40):
            if st2["status"] not in {
                ProcessingJobStatus.QUEUED.value,
                ProcessingJobStatus.RUNNING.value,
            }:
                break
            time.sleep(0.05)
            st2 = client.get(f"/api/v1/cases/{cid}/evidence/jobs/{job_id}", headers=io1_h).json()
        assert st2["status"] == ProcessingJobStatus.COMPLETED.value
        with SessionLocal() as db:
            # Completed file was preserved, so zero duplicate CDR records were inserted
            assert (
                db.execute(
                    select(func.count(CDRRecord.id)).where(CDRRecord.case_id == uuid.UUID(cid))
                ).scalar_one()
                == 2
            )
            # Simulate orphaned RUNNING job -> startup recovery marks INTERRUPTED
            job_row = db.get(EvidenceProcessingJob, uuid.UUID(job_id))
            assert job_row is not None
            job_row.status = ProcessingJobStatus.RUNNING.value
            db.commit()
            assert recover_interrupted_jobs_on_startup(db) == 1
            db.refresh(job_row)
            assert job_row.status == ProcessingJobStatus.INTERRUPTED.value
    finally:
        evidence_job_worker.shutdown(wait=True)
        engine.dispose()


def test_stage2_alembic_0007_postgresql_ddl() -> None:
    repo_root = Path(__file__).resolve().parents[2]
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
    ddl = sql_buf.getvalue()
    assert "ADD COLUMN intake_source" in ddl
    assert "ADD COLUMN progress_percent" in ddl
    assert "ix_evidence_processing_jobs_case_status" in ddl


def test_stage4_s3_compatible_storage_streaming_sse_and_cache(tmp_path: Path) -> None:
    objects: dict[tuple[str, str], dict] = {}

    class _FakeBody:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def read(self) -> bytes:
            return self._data

    class _FakeS3Client:
        def put_object(self, **kwargs):
            body = kwargs["Body"].read()
            objects[(kwargs["Bucket"], kwargs["Key"])] = {
                "body": body,
                "sse": kwargs.get("ServerSideEncryption"),
                "kms": kwargs.get("SSEKMSKeyId"),
            }

        def get_object(self, *, Bucket: str, Key: str):
            return {"Body": _FakeBody(objects[(Bucket, Key)]["body"])}

        def delete_object(self, *, Bucket: str, Key: str):
            objects.pop((Bucket, Key), None)

    storage = S3CompatibleEvidenceStorage(
        bucket_name="cs-private-evidence",
        region="ap-south-1",
        access_key_id="AKIAFAKE",
        secret_access_key="SECRETFAKE",
        kms_key_id="arn:aws:kms:ap-south-1:123456789012:key/demo",
        local_cache_root=tmp_path / "s3_cache",
        client=_FakeS3Client(),
    )
    cid = uuid.uuid4()
    payload = b"Caller,Callee,Timestamp,Duration\n9876543210,9123456780,2026-12-15 10:00:00,42\n"
    stored = storage.save_stream(
        case_id=cid,
        original_filename="s3_cdr.csv",
        stream=io.BytesIO(payload),
        max_bytes=4096,
    )
    assert stored.storage_backend == "s3_compatible"
    assert stored.sha256_hash == hashlib.sha256(payload).hexdigest()
    obj_key = f"cases/{cid}/evidence/{stored.storage_key}"
    assert objects[("cs-private-evidence", obj_key)]["sse"] == "aws:kms"

    cached = storage.resolve_local_path(case_id=cid, storage_key=stored.storage_key)
    assert cached.read_bytes() == payload
    storage.delete_object(case_id=cid, storage_key=stored.storage_key)
    assert ("cs-private-evidence", obj_key) not in objects
