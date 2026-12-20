"""Signature synthetic UPI fraud investigation scenario backed by real storage, parsers, and DB records."""

from __future__ import annotations

import io
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.case import Case, CaseActivity, CaseStatus
from app.models.case_memory import CaseIndicator
from app.models.evidence import (
    EvidenceCategory,
    EvidenceFile,
    EvidenceProcessingStatus,
    IntegrityStatus,
)
from app.models.evidence_records import (
    EvidenceProcessingJob,
    ProcessingJobStatus,
    ProcessingJobType,
)
from app.models.user import User
from app.services.audit_service import append_audit_log
from app.services.processing_service import _run_job_loop
from app.storage.evidence_storage import get_evidence_storage

SAMPLE_CRIME_NUMBER = "FIR-UPI-2026-DEMO"

_SAMPLE_EVIDENCE_FILES: list[tuple[str, str, str]] = [
    (
        "synthetic_victim_cdr.csv",
        EvidenceCategory.CDR.value,
        (
            "calling_number,called_number,call_date,call_time,duration_seconds,call_type,imei,imsi,tower_id\n"
            "919884455667,919840011223,2026-12-01,22:41:10,245,INCOMING,358910094512340,404451100223344,CHN-TWR-114\n"
            "919840011223,919884455667,2026-12-01,22:46:00,118,OUTGOING,358910094512340,404451100223344,CHN-TWR-114\n"
            "919884455667,919790099881,2026-12-01,22:55:20,92,OUTGOING,358910094512340,404451100223355,CHN-TWR-209\n"
        ),
    ),
    (
        "synthetic_suspect_ipdr.csv",
        EvidenceCategory.IPDR.value,
        (
            "subscriber_id,ip_address,port,session_start,session_end,bytes_transferred,destination_ip\n"
            "ACT9884455667,103.21.124.88,443,2026-12-01 22:40:00,2026-12-01 22:58:00,184320,172.67.188.45\n"
            "ACT9790099881,103.21.124.88,8443,2026-12-01 22:53:00,2026-12-01 23:04:00,96400,104.21.44.12\n"
        ),
    ),
    (
        "synthetic_caf_subscribers.csv",
        EvidenceCategory.CAF.value,
        (
            "phone_number,subscriber_name,father_spouse_name,address,id_proof_type,id_proof_number,activation_date,provider\n"
            "919840011223,Ramesh K (Victim Demo),Krishnan V,14 Anna Nagar Chennai,PAN,ABCDE1234F,2021-04-12,Airtel\n"
            "919884455667,Dinesh M (Suspect Demo),Murugan S,88 T Nagar Chennai,Aadhaar,XXXX-XXXX-4412,2025-09-18,Jio\n"
            "919790099881,Karthik R (Mule Demo),Rajan P,21 Velachery Chennai,Aadhaar,XXXX-XXXX-7789,2026-01-10,Jio\n"
        ),
    ),
    (
        "synthetic_upi_bank_statement.csv",
        EvidenceCategory.BANK.value,
        (
            "account_number,transaction_date,narration,debit_amount,credit_amount,balance,utr_number,counterparty_account\n"
            "HDFC00044112233,2026-12-01 22:48:15,UPI/DR/48500/MERCHANT-KYC-DEMO,48500.00,,11500.00,UTR633500112233,SBIN00091827364\n"
            "SBIN00091827364,2026-12-01 22:48:20,UPI/CR/48500/FROM-HDFC00044112233,,48500.00,48650.00,UTR633500112233,HDFC00044112233\n"
            "SBIN00091827364,2026-12-01 22:57:05,IMPS/DR/48000/MULE-HOP-DEMO,48000.00,,650.00,IMPS88210099441,ICIC00077221100\n"
        ),
    ),
]


def create_or_get_sample_upi_fraud_case(
    db: Session,
    *,
    officer: User,
    settings: Settings,
) -> Case:
    """Create (or return existing) isolated synthetic UPI fraud investigation case for the officer."""
    existing = db.execute(
        select(Case).where(
            Case.assigned_officer_id == officer.id,
            Case.crime_number.like(f"{SAMPLE_CRIME_NUMBER}%"),
        )
    ).scalars().first()
    if existing is not None:
        return existing

    # cases.crime_number is globally unique; give additional officers/judges a unique per-officer suffix.
    base_taken = db.execute(
        select(Case.id).where(Case.crime_number == SAMPLE_CRIME_NUMBER)
    ).scalar_one_or_none()
    crime_number = (
        SAMPLE_CRIME_NUMBER
        if base_taken is None
        else f"{SAMPLE_CRIME_NUMBER}-{officer.id.hex[:6].upper()}"
    )

    case = Case(
        crime_number=crime_number,
        incident_date=date(2026, 12, 1),
        police_station="Cyber Crime PS",
        district="Chennai",
        title="Synthetic UPI Account-Takeover & Mule-Transfer Investigation",
        description=(
            "SYNTHETIC TRAINING SCENARIO: Victim Ramesh K reported an unauthorized Rs. 48,500 UPI debit "
            "immediately following a social-engineering call at 22:41 IST on 2026-12-01, followed by rapid "
            "IMPS mule-account layering."
        ),
        status=CaseStatus.IN_PROGRESS.value,
        assigned_officer_id=officer.id,
        created_by_id=officer.id,
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    storage = get_evidence_storage(settings)
    now = datetime.now(timezone.utc)
    evidence_ids: list[str] = []

    stored_items = []
    for filename, category, csv_text in _SAMPLE_EVIDENCE_FILES:
        raw_bytes = csv_text.encode("utf-8")
        stored = storage.save_stream(
            case_id=case.id,
            original_filename=filename,
            stream=io.BytesIO(raw_bytes),
            max_bytes=settings.max_evidence_upload_bytes,
        )
        stored_items.append((filename, category, stored))

    for filename, category, stored in stored_items:
        ev = EvidenceFile(
            case_id=case.id,
            relative_path=f"uploads/{stored.storage_key}",
            original_filename=filename,
            file_extension=stored.file_extension,
            file_size_bytes=stored.file_size_bytes,
            sha256_hash=stored.sha256_hash,
            integrity_status=IntegrityStatus.VERIFIED.value,
            detected_category=category,
            confirmed_category=category,
            processing_status=EvidenceProcessingStatus.INVENTORIED.value,
            is_selected=True,
            intake_source="web_upload",
            storage_backend=stored.storage_backend,
            storage_key=stored.storage_key,
            uploaded_by_id=officer.id,
            uploaded_at=now,
        )
        db.add(ev)
        db.flush()
        evidence_ids.append(str(ev.id))

    db.add(
        CaseIndicator(
            case_id=case.id,
            indicator_type="phone",
            normalized_value="919884455667",
            raw_value="+91-9884455667",
            source_type="complaint_intake",
            source_reference="FIR-UPI-2026-DEMO:complaint_statement",
            confidence_note="Caller number reported by complainant (synthetic demo).",
            created_by_id=officer.id,
        )
    )
    db.add(
        CaseIndicator(
            case_id=case.id,
            indicator_type="bank_account",
            normalized_value="SBIN00091827364",
            raw_value="SBIN00091827364",
            source_type="complaint_intake",
            source_reference="FIR-UPI-2026-DEMO:upi_dispute_slip",
            confidence_note="Beneficiary mule account cited in UTR633500112233.",
            created_by_id=officer.id,
        )
    )

    job = EvidenceProcessingJob(
        case_id=case.id,
        initiated_by_id=officer.id,
        job_type=ProcessingJobType.PARSE.value,
        status=ProcessingJobStatus.QUEUED.value,
        total_files=len(evidence_ids),
        completed_files=0,
        failed_files=0,
        selected_file_ids_json=evidence_ids,
        completed_file_ids_json=[],
    )
    db.add(job)
    db.flush()

    db.add(
        CaseActivity(
            case_id=case.id,
            actor_id=officer.id,
            action_type="SAMPLE_SCENARIO_LOADED",
            summary="Loaded synthetic UPI fraud scenario with 4 evidence files (CDR, IPDR, CAF, Bank).",
        )
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="SAMPLE_SCENARIO_LOADED",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        details={
            "crime_number": case.crime_number,
            "evidence_files_count": len(evidence_ids),
            "synthetic_demo": True,
        },
    )
    db.commit()

    _run_job_loop(
        db,
        case_id=case.id,
        officer=officer,
        job_id=job.id,
        settings=settings,
    )
    db.refresh(case)
    return case
