"""Milestone 4 Stage 3 tests: read-only scanner, format classification, subset selection, and SHA-256 verification."""

from __future__ import annotations

import hashlib
import os
from datetime import date
from pathlib import Path

import fitz
import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.models import CDRRecord, Case, CaseStatus, EvidenceCategory, EvidenceProcessingStatus, IntegrityStatus, User
from app.services.case_service import assign_evidence_folder
from app.services.evidence_service import (
    scan_case_evidence_folder,
    update_evidence_file_selection,
    verify_case_evidence_integrity,
)


def _create_sample_pdf(path: Path, text: str) -> None:
    doc = fitz.open()
    page = doc.new_page()
    if text:
        page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()


def test_scanner_inventories_without_auto_parsing_and_verifies_sha256(
    db_session, tmp_path: Path
) -> None:
    officer = User(
        username="io_scanner",
        full_name="Inspector Scanner",
        role=UserRole.INVESTIGATING_OFFICER.value,
        password_hash=hash_password("Scanner#2026!", rounds=10),
    )
    other_officer = User(
        username="io_other",
        full_name="Inspector Other",
        role=UserRole.INVESTIGATING_OFFICER.value,
        password_hash=hash_password("Scanner#2026!", rounds=10),
    )
    db_session.add_all([officer, other_officer])
    db_session.flush()

    ev_dir = tmp_path / "case_101_evidence"
    ev_dir.mkdir()
    cdr_file = ev_dir / "airtel_cdr.csv"
    cdr_bytes = b"Operator: Airtel\nCalling Number,Called Number,Call Date,Duration,IMEI\n9876543210,9123456789,2026-12-01 10:15:00,45,356789012345678\n"
    cdr_file.write_bytes(cdr_bytes)

    ipdr_file = ev_dir / "isp_ipdr.csv"
    ipdr_file.write_text("Source IP,Destination IP,Source Port,Destination Port,Public IP\n10.0.0.5,203.0.113.9,40000,443,198.51.100.1\n", encoding="utf-8")

    bank_pdf = ev_dir / "hdfc_bank_statement.pdf"
    _create_sample_pdf(bank_pdf, "HDFC BANK Statement of Account IFSC HDFC0001234 Narration Debit Credit Closing Balance")

    scanned_pdf = ev_dir / "scanned_kyc.pdf"
    _create_sample_pdf(scanned_pdf, "")

    img_file = ev_dir / "receipt.png"
    img_file.write_bytes(b"\x89PNG\r\n\x1a\nfakeimagebytes")

    exe_file = ev_dir / "payload.exe"
    exe_file.write_bytes(b"MZ_UNSUPPORTED")

    # Record original timestamps/bytes to prove zero mutation
    orig_mtime = cdr_file.stat().st_mtime_ns
    orig_sha = hashlib.sha256(cdr_bytes).hexdigest()

    case = Case(
        crime_number="CR-2026-SCAN-01",
        incident_date=date(2026, 12, 2),
        police_station="Cyber PS",
        district="Chennai",
        title="Scanner Integrity Test",
        description="Tests M4 read-only scan and SHA-256 verification.",
        status=CaseStatus.OPEN.value,
        assigned_officer_id=officer.id,
        created_by_id=officer.id,
    )
    db_session.add(case)
    db_session.commit()

    settings = Settings(
        _env_file=None,
        case_workspaces_root=tmp_path / "storage_cases",
        reports_output_root=tmp_path / "generated_reports",
        audit_export_root=tmp_path / "audit_exports",
        local_models_dir=tmp_path / "models",
    )
    assign_evidence_folder(
        db_session,
        case_id=case.id,
        officer=officer,
        folder_path=str(ev_dir),
        settings=settings,
    )

    scan_res = scan_case_evidence_folder(
        db_session,
        case_id=case.id,
        officer=officer,
        settings=settings,
    )
    assert scan_res["scanned_count"] == 6
    assert scan_res["supported_count"] == 5
    assert scan_res["unsupported_count"] == 1
    assert scan_res["integrity_mismatch_count"] == 0

    by_name = {f.original_filename: f for f in scan_res["files"]}
    assert by_name["airtel_cdr.csv"].detected_category == EvidenceCategory.CDR.value
    assert by_name["airtel_cdr.csv"].sha256_hash == orig_sha
    assert by_name["airtel_cdr.csv"].processing_status == EvidenceProcessingStatus.INVENTORIED.value
    assert by_name["isp_ipdr.csv"].detected_category == EvidenceCategory.IPDR.value
    assert by_name["hdfc_bank_statement.pdf"].detected_category == EvidenceCategory.BANK.value
    assert by_name["hdfc_bank_statement.pdf"].ocr_recommended is False
    assert by_name["scanned_kyc.pdf"].ocr_recommended is True
    assert by_name["receipt.png"].detected_category == EvidenceCategory.IMAGE.value
    assert by_name["receipt.png"].ocr_recommended is True
    assert by_name["payload.exe"].processing_status == EvidenceProcessingStatus.UNSUPPORTED.value
    assert by_name["payload.exe"].is_selected is False

    # Never auto-parse during scanning and never modify original files
    cdr_count = db_session.execute(select(func.count(CDRRecord.id))).scalar_one()
    assert cdr_count == 0
    assert cdr_file.read_bytes() == cdr_bytes
    assert cdr_file.stat().st_mtime_ns == orig_mtime

    # Category correction & subset selection before parsing
    updated = update_evidence_file_selection(
        db_session,
        case_id=case.id,
        file_id=by_name["scanned_kyc.pdf"].id,
        officer=officer,
        confirmed_category=EvidenceCategory.CAF.value,
        is_selected=True,
    )
    assert updated.confirmed_category == EvidenceCategory.CAF.value
    assert updated.processing_status == EvidenceProcessingStatus.CONFIRMED.value

    # Integrity verification passes before tampering, catches tampering after disk edit
    verify_ok = verify_case_evidence_integrity(db_session, case_id=case.id, officer=officer)
    assert verify_ok["verified_count"] == 6
    assert verify_ok["mismatch_count"] == 0

    cdr_file.write_bytes(cdr_bytes + b"\ntampered")
    verify_tampered = verify_case_evidence_integrity(db_session, case_id=case.id, officer=officer)
    assert verify_tampered["mismatch_count"] == 1
    mismatch_row = next(r for r in verify_tampered["results"] if r["relative_path"] == "airtel_cdr.csv")
    assert mismatch_row["integrity_status"] == IntegrityStatus.MISMATCH.value

    # Cross-officer isolation enforced
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        scan_case_evidence_folder(db_session, case_id=case.id, officer=other_officer, settings=settings)
    assert exc.value.status_code == 403
