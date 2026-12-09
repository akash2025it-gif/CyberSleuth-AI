"""Milestone 4 Stage 1–2 tests: dependencies, ORM metadata, provenance constraints, and Alembic 0003."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.rbac import UserRole
from app.core.security import hash_password
from app.models import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    Case,
    CaseStatus,
    DocumentExtract,
    EvidenceCategory,
    EvidenceFile,
    EvidenceProcessingJob,
    EvidenceProcessingStatus,
    EvidenceRejectedRow,
    IPDRRecord,
    IntegrityStatus,
    ProcessingJobStatus,
    ProcessingJobType,
    User,
)


def test_m4_parser_dependencies_importable() -> None:
    import fitz  # PyMuPDF
    import openpyxl
    import pandas
    import PIL
    import pytesseract
    import xlrd

    assert pandas.__version__
    assert openpyxl.__version__
    assert xlrd.__version__
    assert fitz.VersionBind
    assert PIL.__version__
    assert pytesseract is not None


def test_m4_orm_provenance_and_duplicate_prevention(db_session) -> None:
    officer = User(
        username="io_m4_models",
        full_name="Inspector Model Test",
        role=UserRole.INVESTIGATING_OFFICER.value,
        password_hash=hash_password("ModelTest#2026", rounds=10),
    )
    db_session.add(officer)
    db_session.flush()

    case = Case(
        crime_number="CR-2026-M4-MOD",
        incident_date=date(2026, 12, 1),
        police_station="Cyber Crime PS",
        district="Chennai",
        title="M4 Schema Verification",
        description="Tests M4 models and provenance constraints.",
        status=CaseStatus.OPEN.value,
        assigned_officer_id=officer.id,
        created_by_id=officer.id,
    )
    db_session.add(case)
    db_session.flush()

    ev = EvidenceFile(
        case_id=case.id,
        relative_path="cdr/airtel_sample.csv",
        original_filename="airtel_sample.csv",
        file_extension=".csv",
        file_size_bytes=512,
        sha256_hash="a" * 64,
        integrity_status=IntegrityStatus.VERIFIED.value,
        detected_category=EvidenceCategory.CDR.value,
        processing_status=EvidenceProcessingStatus.INVENTORIED.value,
        is_selected=True,
    )
    db_session.add(ev)
    db_session.flush()

    job = EvidenceProcessingJob(
        case_id=case.id,
        initiated_by_id=officer.id,
        job_type=ProcessingJobType.PARSE.value,
        status=ProcessingJobStatus.RUNNING.value,
        selected_file_ids_json=[str(ev.id)],
        completed_file_ids_json=[],
        total_files=1,
    )
    db_session.add(job)
    db_session.flush()

    cdr = CDRRecord(
        case_id=case.id,
        evidence_file_id=ev.id,
        source_row_number=6,
        source_sheet_name="",
        source_sha256_hash=ev.sha256_hash,
        calling_number="9876543210",
        called_number="9123456789",
        call_datetime=datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc),
        duration_seconds=95,
        call_type="CALL-OUT",
        raw_reference="cdr/airtel_sample.csv:row:6",
    )
    ipdr = IPDRRecord(
        case_id=case.id,
        evidence_file_id=ev.id,
        source_row_number=2,
        source_sheet_name="",
        source_sha256_hash=ev.sha256_hash,
        source_ip="10.24.1.5",
        destination_ip="203.0.113.10",
        source_port=51234,
        destination_port=443,
        raw_reference="ipdr.csv:row:2",
    )
    caf = CAFRecord(
        case_id=case.id,
        evidence_file_id=ev.id,
        source_row_number=3,
        source_page_number=0,
        source_sheet_name="",
        source_sha256_hash=ev.sha256_hash,
        msisdn="9876543210",
        subscriber_name="Synthetic Subscriber",
        raw_reference="caf.xlsx:Sheet1:row:3",
    )
    bank = BankTransaction(
        case_id=case.id,
        evidence_file_id=ev.id,
        source_row_number=10,
        source_page_number=0,
        source_sheet_name="Statement",
        source_sha256_hash=ev.sha256_hash,
        narration="UPI/DR/123456/TEST",
        debit_amount=Decimal("25000.00"),
        balance_amount=Decimal("10400.50"),
        raw_reference="bank.xlsx:Statement:row:10",
    )
    doc = DocumentExtract(
        case_id=case.id,
        evidence_file_id=ev.id,
        source_page_number=1,
        source_sha256_hash=ev.sha256_hash,
        extraction_method="pymupdf_text",
        extracted_text="Sample bank header text.",
        raw_reference="bank.pdf:page:1",
    )
    rej = EvidenceRejectedRow(
        case_id=case.id,
        evidence_file_id=ev.id,
        job_id=job.id,
        source_row_number=7,
        reason_code="INVALID_TIMESTAMP",
        reason_detail="Unparseable call timestamp value 'N/A'.",
        raw_excerpt="9876543210,9123456789,N/A",
    )
    db_session.add_all([cdr, ipdr, caf, bank, doc, rej])
    db_session.commit()

    # Duplicate row provenance for same file + sheet + row must be rejected to prevent resume duplicates
    dup_cdr = CDRRecord(
        case_id=case.id,
        evidence_file_id=ev.id,
        source_row_number=6,
        source_sheet_name="",
        source_sha256_hash=ev.sha256_hash,
        calling_number="9876543210",
        called_number="9123456789",
        raw_reference="cdr/airtel_sample.csv:row:6",
    )
    db_session.add(dup_cdr)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
