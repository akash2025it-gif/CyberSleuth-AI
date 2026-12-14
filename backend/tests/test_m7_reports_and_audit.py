"""Milestone 7 tests: FR-12 Reports/Letters/Email Drafts and FR-13 Audit Chain Verification & Export."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date
from pathlib import Path

import fitz
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import User


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_m7_env(tmp_path: Path, monkeypatch, *, reports_root: Path | None = None):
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
        session_secret_key="m7-reports-audit-test-secret-key-32chars!!",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "storage_cases",
        reports_output_root=reports_root or (tmp_path / "generated_reports"),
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
            username="admin_m7",
            full_name="Admin M7",
            role=UserRole.ADMINISTRATOR.value,
            password_hash=hash_password("AdminM7#2026!", rounds=10),
        )
        io1 = User(
            username="io1_m7",
            full_name="Inspector Alpha M7",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoOneM7#2026!", rounds=10),
        )
        io2 = User(
            username="io2_m7",
            full_name="Inspector Beta M7",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoTwoM7#2026!", rounds=10),
        )
        db.add_all([admin, io1, io2])
        db.commit()

    client = TestClient(app)
    return (
        client,
        TestingSession,
        engine,
        test_settings,
        _login(client, "admin_m7", "AdminM7#2026!"),
        _login(client, "io1_m7", "IoOneM7#2026!"),
        _login(client, "io2_m7", "IoTwoM7#2026!"),
    )


def _create_case_with_evidence(client: TestClient, headers: dict[str, str], ev_dir: Path, crime_no: str) -> tuple[str, str]:
    ev_dir.mkdir(parents=True, exist_ok=True)
    cdr_file = ev_dir / "cdr_report_src.csv"
    cdr_file.write_text(
        "Caller,Callee,Timestamp,Duration,CallType,IMEI,IMSI\n"
        "9876543210,9123456780,2026-09-12 22:45:00,240,OUTGOING,352099001761481,404451122334455\n",
        encoding="utf-8",
    )
    orig_sha = hashlib.sha256(cdr_file.read_bytes()).hexdigest()

    c_res = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "crime_number": crime_no,
            "police_station": "Cyber Crime PS",
            "district": "Chennai",
            "title": "Telecom Fraud Report Case",
            "incident_date": date(2026, 9, 12).isoformat(),
            "description": "Synthetic M7 report generation case.",
        },
    )
    assert c_res.status_code == 201, c_res.text
    cid = c_res.json()["id"]
    assert (
        client.post(
            f"/api/v1/cases/{cid}/evidence-folder",
            headers=headers,
            json={"folder_path": str(ev_dir)},
        ).status_code
        == 200
    )
    assert client.post(f"/api/v1/cases/{cid}/evidence/scan", headers=headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/cases/{cid}/evidence/process",
            headers=headers,
            json={"confirm_processing": True},
        ).status_code
        == 200
    )
    return cid, orig_sha


def test_fr12_reports_letters_email_drafts_versioning_integrity_and_isolation(
    tmp_path: Path, monkeypatch
) -> None:
    client, _SessionLocal, engine, settings, admin_h, io1_h, io2_h = _setup_m7_env(
        tmp_path, monkeypatch
    )
    try:
        ev_dir = tmp_path / "ev_m7"
        cid, orig_cdr_sha = _create_case_with_evidence(client, io1_h, ev_dir, "FIR-2026-M7-01")

        # 1. Preview identifies missing required fields cleanly
        prev_missing = client.post(
            f"/api/v1/cases/{cid}/reports/preview",
            headers=io1_h,
            json={"document_type": "email_draft", "output_format": "txt"},
        )
        assert prev_missing.status_code == 200, prev_missing.text
        pm_data = prev_missing.json()
        assert pm_data["ready_to_generate"] is False
        missing_names = {m["field_name"] for m in pm_data["missing_fields"]}
        assert {"officer_designation", "recipient_name", "recipient_organization", "requested_records", "recipient_email"} <= missing_names
        assert "NOT SENT AUTOMATICALLY" in (pm_data["email_sending_disabled_notice"] or "")

        # 2. Unconfirmed generation rejected (400); unacknowledged missing fields rejected (422)
        assert (
            client.post(
                f"/api/v1/cases/{cid}/reports/generate",
                headers=io1_h,
                json={
                    "document_type": "investigation_report",
                    "output_format": "pdf",
                    "officer_designation": "Inspector",
                    "confirm_generation": False,
                },
            ).status_code
            == 400
        )
        assert (
            client.post(
                f"/api/v1/cases/{cid}/reports/generate",
                headers=io1_h,
                json={
                    "document_type": "investigation_report",
                    "output_format": "pdf",
                    "confirm_generation": True,
                },
            ).status_code
            == 422
        )

        # 3. Generate PDF v1 & PDF v2 -> verify real PDF bytes, immutable versioning, & zero overwriting
        for expected_ver in (1, 2):
            gen_pdf = client.post(
                f"/api/v1/cases/{cid}/reports/generate",
                headers=io1_h,
                json={
                    "document_type": "investigation_report",
                    "output_format": "pdf",
                    "officer_designation": "Inspector of Police",
                    "subject_identifiers": ["9876543210"],
                    "confirm_generation": True,
                },
            )
            assert gen_pdf.status_code == 201, gen_pdf.text
            gp = gen_pdf.json()
            assert gp["version_number"] == expected_ver
            assert gp["relative_output_path"].endswith(f"_v{expected_ver}.pdf")
            out_file = settings.reports_output_root / cid / gp["relative_output_path"]
            assert out_file.exists()
            assert not (ev_dir / gp["relative_output_path"]).exists()  # Never inside evidence folder

            # Verify valid PDF content via PyMuPDF
            pdf_doc = fitz.open(str(out_file))
            pdf_text = "\n".join(page.get_text() for page in pdf_doc)
            pdf_doc.close()
            assert "FIR-2026-M7-01" in pdf_text
            assert orig_cdr_sha in pdf_text.replace("\n", "")
            assert "never proof of guilt" in pdf_text.lower()

        # 4. Generate DOCX request letter using an optional supplied .docx template
        tpl_path = tmp_path / "supplied_letter_template.docx"
        tpl = DocxDocument()
        tpl.add_paragraph("SUPPLIED POLICE LETTERHEAD HEADER")
        tpl.save(str(tpl_path))

        gen_docx = client.post(
            f"/api/v1/cases/{cid}/reports/generate",
            headers=io1_h,
            json={
                "document_type": "request_letter",
                "output_format": "docx",
                "officer_designation": "Inspector of Police",
                "recipient_name": "Nodal Officer",
                "recipient_organization": "Airtel Telecom",
                "requested_records": "Certified CDR & CAF under BNSS s. 94",
                "template_path": str(tpl_path),
                "confirm_generation": True,
            },
        )
        assert gen_docx.status_code == 201, gen_docx.text
        docx_path = settings.reports_output_root / cid / gen_docx.json()["relative_output_path"]
        parsed_docx = DocxDocument(str(docx_path))
        docx_text = "\n".join(p.text for p in parsed_docx.paragraphs)
        assert "SUPPLIED POLICE LETTERHEAD HEADER" in docx_text
        assert "Airtel Telecom" in docx_text
        assert orig_cdr_sha in docx_text

        # 5. Generate Plain-Text Email Draft (never transmitted)
        gen_txt = client.post(
            f"/api/v1/cases/{cid}/reports/generate",
            headers=io1_h,
            json={
                "document_type": "email_draft",
                "output_format": "txt",
                "officer_designation": "Inspector of Police",
                "recipient_name": "Bank Nodal Officer",
                "recipient_organization": "State Bank",
                "recipient_email": "nodal@bank.example.invalid",
                "requested_records": "Account freeze details under BNSS s. 106",
                "confirm_generation": True,
            },
        )
        assert gen_txt.status_code == 201, gen_txt.text
        txt_dl = client.get(
            f"/api/v1/cases/{cid}/reports/{gen_txt.json()['id']}/download",
            headers=io1_h,
        )
        assert txt_dl.status_code == 200
        assert "PLAIN-TEXT EMAIL DRAFT (OFFLINE — NOT SENT)" in txt_dl.text
        assert "nodal@bank.example.invalid" in txt_dl.text

        # 6. Tampering with generated output on disk triggers 409 SHA-256 integrity mismatch
        gen_v1_id = client.get(f"/api/v1/cases/{cid}/reports", headers=io1_h).json()[-1]["id"]
        v1_dl_ok = client.get(f"/api/v1/cases/{cid}/reports/{gen_v1_id}/download", headers=io1_h)
        assert v1_dl_ok.status_code == 200
        v1_path = settings.reports_output_root / cid / client.get(
            f"/api/v1/cases/{cid}/reports", headers=io1_h
        ).json()[-1]["relative_output_path"]
        v1_path.write_bytes(b"TAMPERED_BYTES")
        assert (
            client.get(
                f"/api/v1/cases/{cid}/reports/{gen_v1_id}/download", headers=io1_h
            ).status_code
            == 409
        )

        # 7. RBAC & cross-officer isolation (403)
        assert client.get(f"/api/v1/cases/{cid}/reports", headers=admin_h).status_code == 403
        assert client.get(f"/api/v1/cases/{cid}/reports", headers=io2_h).status_code == 403
        assert (
            client.post(
                f"/api/v1/cases/{cid}/reports/preview",
                headers=io2_h,
                json={"document_type": "case_summary", "output_format": "pdf"},
            ).status_code
            == 403
        )

        # Original evidence bytes unchanged
        assert hashlib.sha256((ev_dir / "cdr_report_src.csv").read_bytes()).hexdigest() == orig_cdr_sha
    finally:
        engine.dispose()


def test_fr13_admin_audit_filtering_chain_verification_tamper_detection_and_export(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, engine, settings, admin_h, io1_h, _io2_h = _setup_m7_env(
        tmp_path, monkeypatch
    )
    try:
        ev_dir = tmp_path / "ev_audit"
        cid, _ = _create_case_with_evidence(client, io1_h, ev_dir, "FIR-2026-M7-AUD")

        # Trigger a report generation so DOCUMENT_GENERATED exists in audit log
        assert (
            client.post(
                f"/api/v1/cases/{cid}/reports/generate",
                headers=io1_h,
                json={
                    "document_type": "case_summary",
                    "output_format": "pdf",
                    "officer_designation": "Inspector",
                    "confirm_generation": True,
                },
            ).status_code
            == 201
        )

        # IO forbidden on Admin audit endpoints (403)
        assert client.get("/api/v1/admin/audit-logs", headers=io1_h).status_code == 403
        assert client.get("/api/v1/admin/audit-logs/verify", headers=io1_h).status_code == 403
        assert (
            client.post(
                "/api/v1/admin/audit-logs/export",
                headers=io1_h,
                json={"export_format": "json"},
            ).status_code
            == 403
        )

        # Admin filters audit logs for DOCUMENT_GENERATED
        filtered = client.get(
            "/api/v1/admin/audit-logs?action=DOCUMENT_GENERATED&outcome=success",
            headers=admin_h,
        )
        assert filtered.status_code == 200, filtered.text
        assert len(filtered.json()) >= 1
        assert all(r["action"] == "DOCUMENT_GENERATED" for r in filtered.json())

        # Verify intact SHA-256 chain
        ver_ok = client.get("/api/v1/admin/audit-logs/verify", headers=admin_h)
        assert ver_ok.status_code == 200, ver_ok.text
        assert ver_ok.json()["chain_valid"] is True
        assert ver_ok.json()["total_entries"] >= 3

        # Admin JSON & CSV exports write SHA-256 verified files and record AUDIT_LOGS_EXPORTED
        exp_json = client.post(
            "/api/v1/admin/audit-logs/export",
            headers=admin_h,
            json={"export_format": "json"},
        )
        assert exp_json.status_code == 200, exp_json.text
        ej = exp_json.json()
        assert ej["chain_verified"] is True
        assert hashlib.sha256(ej["content"].encode("utf-8")).hexdigest() == ej["export_sha256"]
        assert (settings.audit_export_root / ej["filename"]).exists()
        assert json.loads(ej["content"])["total_exported"] == ej["record_count"]

        exp_csv = client.post(
            "/api/v1/admin/audit-logs/export",
            headers=admin_h,
            json={"export_format": "csv", "action": "DOCUMENT_GENERATED"},
        )
        assert exp_csv.status_code == 200
        ec = exp_csv.json()
        assert "sequence_no,created_at,actor_username" in ec["content"]
        # Verify exact byte-for-byte SHA-256 on disk (guards against Windows CRLF mangling)
        csv_disk_bytes = (settings.audit_export_root / ec["filename"]).read_bytes()
        assert hashlib.sha256(csv_disk_bytes).hexdigest() == ec["export_sha256"]

        # Pagination & date-range filtering on audit logs
        page1 = client.get("/api/v1/admin/audit-logs?limit=2&offset=0", headers=admin_h)
        page2 = client.get("/api/v1/admin/audit-logs?limit=2&offset=2", headers=admin_h)
        assert page1.status_code == 200 and page2.status_code == 200
        p1_seqs = {r["sequence_no"] for r in page1.json()}
        p2_seqs = {r["sequence_no"] for r in page2.json()}
        assert len(p1_seqs) == 2 and len(p2_seqs) >= 1
        assert p1_seqs.isdisjoint(p2_seqs)

        future_filtered = client.get(
            "/api/v1/admin/audit-logs?from_date=2099-01-01T00:00:00Z",
            headers=admin_h,
        )
        assert future_filtered.status_code == 200
        assert future_filtered.json() == []

        # Tamper detection: alter sequence #2 action directly in SQLite -> verify endpoint catches exact broken seq
        with SessionLocal() as db:
            db.execute(
                text("UPDATE audit_logs SET action = 'TAMPERED_ACTION' WHERE sequence_no = 2")
            )
            db.commit()

        ver_tampered = client.get("/api/v1/admin/audit-logs/verify", headers=admin_h)
        assert ver_tampered.status_code == 200
        assert ver_tampered.json()["chain_valid"] is False
        assert ver_tampered.json()["broken_sequence_no"] == 2
    finally:
        engine.dispose()


def test_fr12_template_path_containment_and_download_audit(tmp_path: Path, monkeypatch) -> None:
    client, _SessionLocal, engine, settings, admin_h, io1_h, io2_h = _setup_m7_env(
        tmp_path, monkeypatch
    )
    try:
        ev1 = tmp_path / "ev_io1_special"
        ev1.mkdir(parents=True, exist_ok=True)
        special_csv = ev1 / "cdr_r&d_export.csv"
        special_csv.write_text(
            "Caller,Callee,Timestamp,Duration,CallType\n"
            "9876543210,9123456780,2026-09-12 22:45:00,120,OUTGOING\n",
            encoding="utf-8",
        )
        c1_res = client.post(
            "/api/v1/cases",
            headers=io1_h,
            json={
                "crime_number": "FIR-2026-M7-SEC1",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "Containment Test Case 1",
                "incident_date": date(2026, 9, 12).isoformat(),
                "description": "Containment test case 1",
            },
        )
        assert c1_res.status_code == 201, c1_res.text
        c1 = c1_res.json()["id"]
        assert client.post(f"/api/v1/cases/{c1}/evidence-folder", headers=io1_h, json={"folder_path": str(ev1)}).status_code == 200
        assert client.post(f"/api/v1/cases/{c1}/evidence/scan", headers=io1_h).status_code == 200
        assert client.post(f"/api/v1/cases/{c1}/evidence/process", headers=io1_h, json={"confirm_processing": True}).status_code == 200

        # PDF generation succeeds cleanly even when filename contains '&'
        gen_pdf = client.post(
            f"/api/v1/cases/{c1}/reports/generate",
            headers=io1_h,
            json={
                "document_type": "case_summary",
                "output_format": "pdf",
                "officer_designation": "Inspector",
                "confirm_generation": True,
            },
        )
        assert gen_pdf.status_code == 201, gen_pdf.text

        # Generate DOCX for IO1
        gen_docx = client.post(
            f"/api/v1/cases/{c1}/reports/generate",
            headers=io1_h,
            json={
                "document_type": "case_summary",
                "output_format": "docx",
                "officer_designation": "Inspector",
                "confirm_generation": True,
            },
        )
        assert gen_docx.status_code == 201, gen_docx.text
        io1_docx_path = settings.reports_output_root / c1 / gen_docx.json()["relative_output_path"]

        # Download triggers DOCUMENT_DOWNLOADED audit event
        dl_res = client.get(
            f"/api/v1/cases/{c1}/reports/{gen_docx.json()['id']}/download",
            headers=io1_h,
        )
        assert dl_res.status_code == 200
        dl_audit = client.get("/api/v1/admin/audit-logs?action=DOCUMENT_DOWNLOADED", headers=admin_h)
        assert dl_audit.status_code == 200 and len(dl_audit.json()) >= 1

        # IO2 cannot exfiltrate IO1's generated DOCX by passing it as template_path
        c2_res = client.post(
            "/api/v1/cases",
            headers=io2_h,
            json={
                "crime_number": "FIR-2026-M7-SEC2",
                "police_station": "Cyber Crime PS",
                "district": "Chennai",
                "title": "Containment Test Case 2",
                "incident_date": date(2026, 9, 12).isoformat(),
                "description": "Containment test case 2",
            },
        )
        assert c2_res.status_code == 201, c2_res.text
        c2 = c2_res.json()["id"]
        blocked_tpl = client.post(
            f"/api/v1/cases/{c2}/reports/generate",
            headers=io2_h,
            json={
                "document_type": "case_summary",
                "output_format": "docx",
                "officer_designation": "Inspector",
                "template_path": str(io1_docx_path),
                "confirm_generation": True,
            },
        )
        assert blocked_tpl.status_code == 400
    finally:
        engine.dispose()
