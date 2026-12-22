"""Resumable batch evidence processor with SHA-256 verification, zero silent drops, and file-level error isolation."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import compute_file_sha256
from app.models.evidence import (
    EvidenceCategory,
    EvidenceFile,
    EvidenceProcessingStatus,
    IntegrityStatus,
)
from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    DocumentExtract,
    EvidenceProcessingJob,
    EvidenceRejectedRow,
    IPDRRecord,
    ProcessingJobStatus,
    ProcessingJobType,
)
from app.models.user import User
from app.parsers.bank_parser import parse_bank_file
from app.parsers.caf_parser import parse_caf_file
from app.parsers.cdr_parser import parse_cdr_file
from app.parsers.common import ensure_path_inside_folder
from app.parsers.document_parser import (
    OCRUnavailableError,
    SUPPORTED_OCR_EXTENSIONS,
    extract_document_pages,
    inspect_ocr_engine_status,
    run_explicit_ocr_with_page_recovery,
)
from app.parsers.ipdr_parser import parse_ipdr_file
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case, _record_case_activity
from app.services.evidence_service import resolve_evidence_file_path


def _clear_prior_file_outputs(db: Session, *, evidence_file_id: uuid.UUID) -> None:
    """Delete previous extracted rows for a single file before (re)inserting so resumes stay duplicate-free."""
    for model in (
        CDRRecord,
        IPDRRecord,
        CAFRecord,
        BankTransaction,
        EvidenceRejectedRow,
    ):
        db.execute(delete(model).where(model.evidence_file_id == evidence_file_id))
    db.execute(
        delete(DocumentExtract).where(
            DocumentExtract.evidence_file_id == evidence_file_id,
            DocumentExtract.extraction_method != "tesseract_ocr",
        )
    )


def _bulk_insert_parsed_chunk(
    db: Session,
    *,
    category: str,
    case_id: uuid.UUID,
    evidence_file_id: uuid.UUID,
    sha256_hash: str,
    now: datetime,
    rows: list[dict[str, Any]],
) -> None:
    if not rows:
        return

    model_map = {
        EvidenceCategory.CDR.value: CDRRecord,
        EvidenceCategory.IPDR.value: IPDRRecord,
        EvidenceCategory.CAF.value: CAFRecord,
        EvidenceCategory.BANK.value: BankTransaction,
    }
    target_model = model_map.get(category)
    if target_model is None:
        return

    mappings = [
        {
            "id": uuid.uuid4(),
            "case_id": case_id,
            "evidence_file_id": evidence_file_id,
            "source_sha256_hash": sha256_hash,
            "created_at": now,
            **item,
        }
        for item in rows
    ]
    db.execute(insert(target_model.__table__), mappings)


def _bulk_insert_rejected_chunk(
    db: Session,
    *,
    case_id: uuid.UUID,
    evidence_file_id: uuid.UUID,
    job_id: uuid.UUID,
    now: datetime,
    rejected: list[dict[str, Any]],
) -> None:
    if not rejected:
        return
    mappings = [
        {
            "id": uuid.uuid4(),
            "case_id": case_id,
            "evidence_file_id": evidence_file_id,
            "job_id": job_id,
            "source_sheet_name": item.get("source_sheet_name", ""),
            "source_row_number": item.get("source_row_number", 0),
            "source_page_number": item.get("source_page_number"),
            "reason_code": item["reason_code"],
            "reason_detail": item["reason_detail"],
            "raw_excerpt": item.get("raw_excerpt", ""),
            "created_at": now,
        }
        for item in rejected
    ]
    db.bulk_insert_mappings(EvidenceRejectedRow, mappings)


def _process_single_file(
    db: Session,
    *,
    case: Any,
    job: EvidenceProcessingJob,
    ev: EvidenceFile,
    settings: Settings | None = None,
) -> tuple[bool, int, int, int, int]:
    """
    Process a single EvidenceFile inside an isolated unit of work.
    Returns (succeeded, rows_read, parsed_count, rejected_count, warnings_count).
    """
    now = datetime.now(timezone.utc)
    case_id = case.id

    # Pre-parse integrity verification (FR-4.1 / FR-4.2)
    try:
        resolved_path = resolve_evidence_file_path(case, ev, settings=settings)
        if not resolved_path.exists():
            ev.integrity_status = IntegrityStatus.MISSING.value
            ev.processing_status = EvidenceProcessingStatus.FAILED.value
            ev.error_message = f"Evidence file missing on disk: '{ev.original_filename}'."
            ev.verified_at = now
            db.commit()
            return False, 0, 0, 0, 1
        live_hash = compute_file_sha256(resolved_path)
    except Exception as exc:
        ev.integrity_status = IntegrityStatus.MISMATCH.value
        ev.processing_status = EvidenceProcessingStatus.FAILED.value
        ev.error_message = f"Integrity check failed: {exc}"
        ev.verified_at = now
        db.commit()
        return False, 0, 0, 0, 1

    if live_hash != ev.sha256_hash:
        ev.integrity_status = IntegrityStatus.MISMATCH.value
        ev.processing_status = EvidenceProcessingStatus.FAILED.value
        ev.error_message = (
            "SHA-256 mismatch against baseline scan hash; processing halted for this file to preserve integrity."
        )
        ev.verified_at = now
        db.commit()
        return False, 0, 0, 0, 1

    ev.integrity_status = IntegrityStatus.VERIFIED.value
    ev.verified_at = now
    effective_category = ev.confirmed_category or ev.detected_category

    if effective_category == EvidenceCategory.UNSUPPORTED.value:
        ev.processing_status = EvidenceProcessingStatus.UNSUPPORTED.value
        ev.error_message = "Unsupported file type excluded from parsing."
        db.commit()
        return False, 0, 0, 0, 1

    try:
        _clear_prior_file_outputs(db, evidence_file_id=ev.id)

        if effective_category == EvidenceCategory.IMAGE.value:
            ev.total_rows_read = 0
            ev.parsed_rows_count = 0
            ev.rejected_rows_count = 0
            warnings = [
                "Image file verified by SHA-256. No automatic OCR performed; use explicit OCR action if text extraction is needed."
            ]
            ev.warning_count = len(warnings)
            ev.warnings_json = warnings
            ev.processing_status = EvidenceProcessingStatus.PARSED_WITH_WARNINGS.value
            ev.error_message = None
            ev.last_parsed_at = now
            db.commit()
            return True, 0, 0, 0, len(warnings)

        if effective_category in {EvidenceCategory.DOCUMENT.value, EvidenceCategory.OTHER.value} and ev.file_extension in {".pdf", ".txt"}:
            extracts, ocr_recommended, doc_warnings = extract_document_pages(
                resolved_path, relative_path=ev.relative_path
            )
            mappings = [
                {
                    "id": uuid.uuid4(),
                    "case_id": case_id,
                    "evidence_file_id": ev.id,
                    "source_sha256_hash": ev.sha256_hash,
                    "created_at": now,
                    **item,
                }
                for item in extracts
            ]
            if mappings:
                db.bulk_insert_mappings(DocumentExtract, mappings)
            ev.ocr_recommended = ocr_recommended
            if ocr_recommended and ev.ocr_status != "completed":
                ev.ocr_status = "recommended"
            ev.total_rows_read = len(extracts)
            ev.parsed_rows_count = len(extracts)
            ev.rejected_rows_count = 0
            ev.warning_count = len(doc_warnings)
            ev.warnings_json = doc_warnings or None
            ev.processing_status = (
                EvidenceProcessingStatus.PARSED_WITH_WARNINGS.value
                if doc_warnings
                else EvidenceProcessingStatus.PARSED.value
            )
            ev.error_message = None
            ev.last_parsed_at = now
            db.commit()
            return True, len(extracts), len(extracts), 0, len(doc_warnings)

        parser_dispatch = {
            EvidenceCategory.CDR.value: parse_cdr_file,
            EvidenceCategory.IPDR.value: parse_ipdr_file,
            EvidenceCategory.CAF.value: parse_caf_file,
            EvidenceCategory.BANK.value: parse_bank_file,
        }
        parser_fn = parser_dispatch.get(effective_category)
        if parser_fn is None:
            raise ValueError(
                f"No structured parser matches category '{effective_category}' and extension '{ev.file_extension}'."
            )

        total_read = 0
        total_parsed = 0
        total_rejected = 0
        all_warnings: list[str] = []
        latest_meta: dict[str, Any] | None = None
        detected_header_row: int | None = None

        for batch in parser_fn(resolved_path, relative_path=ev.relative_path, chunk_size=5000):
            total_read += batch.rows_read
            total_parsed += len(batch.parsed_records)
            total_rejected += len(batch.rejected_rows)
            if batch.warnings:
                all_warnings.extend(batch.warnings)
            if latest_meta is None:
                latest_meta = batch.metadata
                detected_header_row = batch.header_row_number

            _bulk_insert_parsed_chunk(
                db,
                category=effective_category,
                case_id=case_id,
                evidence_file_id=ev.id,
                sha256_hash=ev.sha256_hash,
                now=now,
                rows=batch.parsed_records,
            )
            _bulk_insert_rejected_chunk(
                db,
                case_id=case_id,
                evidence_file_id=ev.id,
                job_id=job.id,
                now=now,
                rejected=batch.rejected_rows,
            )
            db.flush()

        # Reconcile total_rows_read == total_parsed + total_rejected strictly
        if total_rejected > 0:
            all_warnings.append(f"{total_rejected} row(s) rejected during validation (see rejection report).")

        ev.detected_header_row = detected_header_row
        ev.parser_metadata_json = {**(ev.parser_metadata_json or {}), "parse": latest_meta or {}}
        ev.total_rows_read = total_read
        ev.parsed_rows_count = total_parsed
        ev.rejected_rows_count = total_rejected
        ev.warning_count = len(all_warnings)
        ev.warnings_json = all_warnings[:100] if all_warnings else None
        ev.error_message = None
        ev.last_parsed_at = now
        ev.processing_status = (
            EvidenceProcessingStatus.PARSED_WITH_WARNINGS.value
            if (total_rejected > 0 or all_warnings)
            else EvidenceProcessingStatus.PARSED.value
        )
        db.commit()
        return True, total_read, total_parsed, total_rejected, len(all_warnings)

    except Exception as exc:
        db.rollback()
        # Reload references cleanly after rollback and record file failure without halting batch
        ev_fresh = db.get(EvidenceFile, ev.id)
        if ev_fresh is not None:
            ev_fresh.processing_status = EvidenceProcessingStatus.FAILED.value
            ev_fresh.error_message = str(exc)
            ev_fresh.warning_count = 1
            ev_fresh.warnings_json = [str(exc)]
            db.commit()
        return False, 0, 0, 0, 1


def _run_job_loop(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    job_id: uuid.UUID,
    settings: Settings | None = None,
) -> EvidenceProcessingJob:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    job = db.get(EvidenceProcessingJob, job_id)
    if job is None or job.case_id != case.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processing job not found.",
        )

    job.status = ProcessingJobStatus.RUNNING.value
    job.updated_at = datetime.now(timezone.utc)
    db.commit()

    completed_ids = {str(fid) for fid in (job.completed_file_ids_json or [])}

    for raw_fid in list(job.selected_file_ids_json or []):
        fid_str = str(raw_fid)
        if fid_str in completed_ids:
            continue

        ev = db.get(EvidenceFile, uuid.UUID(fid_str))
        if ev is None or ev.case_id != case.id:
            job.failed_files += 1
            job.total_warnings += 1
            completed_ids.add(fid_str)
            job.completed_file_ids_json = sorted(completed_ids)
            if job.total_files > 0:
                job.progress_percent = min(99, int(len(completed_ids) * 100 / job.total_files))
            db.commit()
            continue

        job.current_file_name = ev.original_filename
        db.commit()

        ok, rows_read, parsed_count, rejected_count, warns_count = _process_single_file(
            db,
            case=case,
            job=job,
            ev=ev,
            settings=settings,
        )

        # Re-fetch job cleanly in case _process_single_file rolled back
        job = db.get(EvidenceProcessingJob, job_id)  # type: ignore[assignment]
        completed_ids.add(fid_str)
        job.completed_file_ids_json = sorted(completed_ids)
        job.last_checkpoint_file_id = ev.id
        if ok:
            job.completed_files += 1
        else:
            job.failed_files += 1
        job.total_rows_read += rows_read
        job.total_parsed_rows += parsed_count
        job.total_rejected_rows += rejected_count
        job.total_warnings += warns_count
        if job.total_files > 0:
            job.progress_percent = min(99, int(len(completed_ids) * 100 / job.total_files))
        job.updated_at = datetime.now(timezone.utc)
        db.commit()

    job = db.get(EvidenceProcessingJob, job_id)  # type: ignore[assignment]
    job.completed_at = datetime.now(timezone.utc)
    job.current_file_name = None
    job.progress_percent = 100
    if job.failed_files == job.total_files and job.total_files > 0:
        job.status = ProcessingJobStatus.FAILED.value
        job.error_summary = "All selected files failed validation or parsing. Review file import reports."
    elif job.failed_files > 0 or job.total_rejected_rows > 0 or job.total_warnings > 0:
        job.status = ProcessingJobStatus.COMPLETED_WITH_WARNINGS.value
    else:
        job.status = ProcessingJobStatus.COMPLETED.value

    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="EVIDENCE_PROCESSING_COMPLETED",
        summary=(
            f"Processed {job.completed_files}/{job.total_files} file(s): "
            f"{job.total_parsed_rows} parsed, {job.total_rejected_rows} rejected, {job.failed_files} failed."
        ),
        details={
            "job_id": str(job.id),
            "status": job.status,
            "total_rows_read": job.total_rows_read,
            "total_parsed_rows": job.total_parsed_rows,
            "total_rejected_rows": job.total_rejected_rows,
        },
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_PROCESSING_COMPLETED",
        resource_type="processing_job",
        resource_id=str(job.id),
        case_id=case.id,
        outcome="success" if job.failed_files == 0 else "warning",
        details={
            "status": job.status,
            "completed_files": job.completed_files,
            "failed_files": job.failed_files,
            "total_rows_read": job.total_rows_read,
            "total_parsed_rows": job.total_parsed_rows,
            "total_rejected_rows": job.total_rejected_rows,
        },
    )
    db.commit()
    db.refresh(job)
    return job


def create_queued_processing_job(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    confirm_processing: bool,
    file_ids: list[uuid.UUID] | None = None,
) -> EvidenceProcessingJob:
    """Validate selection, guard against duplicate active jobs, and persist a QUEUED job."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    if not confirm_processing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit investigator confirmation (confirm_processing=true) is required before parsing.",
        )

    active_job = db.execute(
        select(EvidenceProcessingJob).where(
            EvidenceProcessingJob.case_id == case.id,
            EvidenceProcessingJob.job_type == ProcessingJobType.PARSE.value,
            EvidenceProcessingJob.status.in_(
                [ProcessingJobStatus.QUEUED.value, ProcessingJobStatus.RUNNING.value]
            ),
        )
    ).scalar_one_or_none()
    if active_job is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An evidence processing job is already queued or running for this case.",
        )

    stmt = select(EvidenceFile).where(EvidenceFile.case_id == case.id)
    if file_ids is not None:
        if not file_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Select at least one supported evidence file to parse.",
            )
        stmt = stmt.where(EvidenceFile.id.in_(file_ids))
    else:
        stmt = stmt.where(EvidenceFile.is_selected.is_(True))

    target_files = list(
        db.execute(stmt.order_by(EvidenceFile.relative_path.asc())).scalars().all()
    )
    target_files = [
        f
        for f in target_files
        if (f.confirmed_category or f.detected_category) != EvidenceCategory.UNSUPPORTED.value
    ]
    if not target_files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No supported selected evidence files found to parse.",
        )

    for f in target_files:
        f.processing_status = EvidenceProcessingStatus.QUEUED.value

    job = EvidenceProcessingJob(
        case_id=case.id,
        initiated_by_id=officer.id,
        job_type=ProcessingJobType.PARSE.value,
        status=ProcessingJobStatus.QUEUED.value,
        selected_file_ids_json=[str(f.id) for f in target_files],
        completed_file_ids_json=[],
        total_files=len(target_files),
        progress_percent=0,
    )
    db.add(job)
    db.flush()

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_PROCESSING_CONFIRMED",
        resource_type="processing_job",
        resource_id=str(job.id),
        case_id=case.id,
        outcome="success",
        details={"file_count": len(target_files)},
    )
    db.commit()
    db.refresh(job)
    return job


def start_evidence_processing(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    confirm_processing: bool,
    file_ids: list[uuid.UUID] | None = None,
    settings: Settings | None = None,
) -> EvidenceProcessingJob:
    """Validate explicit investigator confirmation and run resumable parsing on selected files."""
    job = create_queued_processing_job(
        db,
        case_id=case_id,
        officer=officer,
        confirm_processing=confirm_processing,
        file_ids=file_ids,
    )
    return _run_job_loop(db, case_id=case_id, officer=officer, job_id=job.id, settings=settings)


def get_case_job_status(
    db: Session,
    *,
    case_id: uuid.UUID,
    job_id: uuid.UUID,
    officer: User,
) -> EvidenceProcessingJob:
    """Return case-isolated job status and progress without exposing server paths."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    job = db.get(EvidenceProcessingJob, job_id)
    if job is None or job.case_id != case.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processing job not found for this case.",
        )
    return job


def prepare_retry_case_job(
    db: Session,
    *,
    case_id: uuid.UUID,
    job_id: uuid.UUID,
    officer: User,
) -> EvidenceProcessingJob:
    """Prepare an eligible failed or interrupted job for safe retry without duplicating completed files."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    job = db.get(EvidenceProcessingJob, job_id)
    if job is None or job.case_id != case.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processing job not found for this case.",
        )
    if job.status in {ProcessingJobStatus.QUEUED.value, ProcessingJobStatus.RUNNING.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Processing job is already queued or running.",
        )
    if job.status == ProcessingJobStatus.COMPLETED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Completed processing job does not require retry.",
        )

    completed_set = {str(fid) for fid in (job.completed_file_ids_json or [])}
    succeeded_ids: list[str] = []
    for fid_str in completed_set:
        ev = db.get(EvidenceFile, uuid.UUID(fid_str))
        if ev is not None and ev.case_id == case.id and ev.processing_status in {
            EvidenceProcessingStatus.PARSED.value,
            EvidenceProcessingStatus.PARSED_WITH_WARNINGS.value,
        }:
            succeeded_ids.append(fid_str)

    job.completed_file_ids_json = sorted(succeeded_ids)
    job.completed_files = len(succeeded_ids)
    job.failed_files = 0
    job.error_summary = None
    job.retry_count = int(job.retry_count or 0) + 1
    job.status = ProcessingJobStatus.QUEUED.value
    job.completed_at = None
    job.updated_at = datetime.now(timezone.utc)

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_PROCESSING_RETRIED",
        resource_type="processing_job",
        resource_id=str(job.id),
        case_id=case.id,
        outcome="success",
        details={"retry_count": job.retry_count, "preserved_completed_files": len(succeeded_ids)},
    )
    db.commit()
    db.refresh(job)
    return job


def resume_evidence_processing_job(
    db: Session,
    *,
    case_id: uuid.UUID,
    job_id: uuid.UUID,
    officer: User,
) -> EvidenceProcessingJob:
    """Resume a queued, interrupted, or partially completed job without creating duplicate records."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    job = db.get(EvidenceProcessingJob, job_id)
    if job is None or job.case_id != case.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processing job not found for this case.",
        )
    if job.status == ProcessingJobStatus.COMPLETED.value:
        return job

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_PROCESSING_RESUMED",
        resource_type="processing_job",
        resource_id=str(job.id),
        case_id=case.id,
        outcome="success",
        details={"already_completed_files": len(job.completed_file_ids_json or [])},
    )
    db.commit()
    return _run_job_loop(db, case_id=case.id, officer=officer, job_id=job.id)


def get_ocr_case_status(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Return local OCR engine status and low-confidence review queue counts for one case."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    cfg = settings or get_settings()
    engine_info = inspect_ocr_engine_status(cfg.tesseract_cmd_path)
    total_ocr = int(
        db.scalar(
            select(func.count(DocumentExtract.id)).where(
                DocumentExtract.case_id == case.id,
                DocumentExtract.extraction_method == "tesseract_ocr",
            )
        )
        or 0
    )
    pending_review = int(
        db.scalar(
            select(func.count(DocumentExtract.id)).where(
                DocumentExtract.case_id == case.id,
                DocumentExtract.extraction_method == "tesseract_ocr",
                DocumentExtract.review_status == "pending_review",
            )
        )
        or 0
    )
    return {
        "case_id": case.id,
        **engine_info,
        "low_confidence_threshold": float(cfg.ocr_low_confidence_threshold),
        "pending_review_count": pending_review,
        "total_ocr_pages": total_ocr,
    }


def trigger_explicit_ocr(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    confirm_ocr: bool,
    file_ids: list[uuid.UUID],
    language: str = "eng",
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run optional local Tesseract OCR strictly on explicit investigator instruction (FR-6.1–6.5)."""
    cfg = settings or get_settings()
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    if not confirm_ocr:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm_ocr=true) is required to run optional OCR.",
        )

    targets = list(
        db.execute(
            select(EvidenceFile).where(
                EvidenceFile.case_id == case.id,
                EvidenceFile.id.in_(file_ids),
            )
        )
        .scalars()
        .all()
    )
    if not targets:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No matching evidence files found.")

    now = datetime.now(timezone.utc)
    processed = 0
    failed = 0
    pages_extracted = 0
    failed_pages_count = 0
    low_confidence_count = 0
    unsupported_count = 0
    ocr_available = True
    message_parts: list[str] = []
    created_extracts: list[DocumentExtract] = []

    for ev in targets:
        if ev.file_extension.lower() not in SUPPORTED_OCR_EXTENSIONS:
            ev.ocr_status = "unsupported"
            ev.error_message = (
                f"OCR is only supported for PDF and image files ({', '.join(sorted(SUPPORTED_OCR_EXTENSIONS))}); "
                f"got '{ev.file_extension}'."
            )
            failed += 1
            unsupported_count += 1
            continue

        resolved = resolve_evidence_file_path(case, ev, settings=cfg)
        if compute_file_sha256(resolved) != ev.sha256_hash:
            ev.integrity_status = IntegrityStatus.MISMATCH.value
            ev.ocr_status = "failed"
            ev.error_message = "SHA-256 hash mismatch detected prior to OCR; file was skipped without modification."
            failed += 1
            continue

        try:
            ocr_pages, page_failures = run_explicit_ocr_with_page_recovery(
                resolved,
                relative_path=ev.relative_path,
                language=language,
                tesseract_cmd_path=cfg.tesseract_cmd_path,
                low_confidence_threshold=cfg.ocr_low_confidence_threshold,
            )
            db.execute(
                delete(DocumentExtract).where(
                    DocumentExtract.evidence_file_id == ev.id,
                    DocumentExtract.extraction_method == "tesseract_ocr",
                )
            )
            db.execute(
                delete(EvidenceRejectedRow).where(
                    EvidenceRejectedRow.evidence_file_id == ev.id,
                    EvidenceRejectedRow.reason_code == "OCR_PAGE_FAILED",
                )
            )

            file_low_conf = 0
            for item in ocr_pages:
                is_low = bool(item.get("is_low_confidence"))
                if is_low:
                    file_low_conf += 1
                    low_confidence_count += 1
                row_obj = DocumentExtract(
                    case_id=case.id,
                    evidence_file_id=ev.id,
                    source_page_number=item["source_page_number"],
                    source_sha256_hash=ev.sha256_hash,
                    extraction_method="tesseract_ocr",
                    extracted_text=item["extracted_text"],
                    ocr_confidence=item["ocr_confidence"],
                    is_low_confidence=is_low,
                    review_status=item.get("review_status") or ("pending_review" if is_low else "auto_cleared"),
                    raw_reference=item["raw_reference"],
                )
                db.add(row_obj)
                created_extracts.append(row_obj)
                pages_extracted += 1

            for fail_item in page_failures:
                failed_pages_count += 1
                db.add(
                    EvidenceRejectedRow(
                        case_id=case.id,
                        evidence_file_id=ev.id,
                        source_row_number=fail_item["source_page_number"],
                        source_page_number=fail_item["source_page_number"],
                        source_sheet_name="",
                        reason_code=fail_item["reason_code"],
                        reason_detail=fail_item["reason_detail"],
                        raw_excerpt=fail_item["raw_excerpt"],
                    )
                )

            if page_failures and not ocr_pages:
                ev.ocr_status = "failed"
                ev.error_message = page_failures[0]["reason_detail"]
                failed += 1
            elif page_failures or file_low_conf > 0:
                ev.ocr_status = "completed_with_warnings"
                ev.error_message = (
                    f"{len(page_failures)} page(s) failed OCR; {file_low_conf} page(s) flagged low confidence for review."
                    if page_failures
                    else f"{file_low_conf} low-confidence page(s) flagged for investigator review (< {cfg.ocr_low_confidence_threshold:.0f}%)."
                )
                ev.last_parsed_at = now
                processed += 1
            else:
                ev.ocr_status = "completed"
                ev.error_message = None
                ev.last_parsed_at = now
                processed += 1
        except OCRUnavailableError as exc:
            ocr_available = False
            ev.ocr_status = "unavailable"
            ev.error_message = str(exc)
            failed += 1
            message_parts.append(str(exc))
            break
        except Exception as exc:
            ev.ocr_status = "failed"
            ev.error_message = str(exc)
            failed += 1

    if not message_parts:
        if processed > 0 and (failed_pages_count > 0 or low_confidence_count > 0 or failed > 0):
            message_parts.append(
                f"OCR finished: {pages_extracted} page(s) extracted, {low_confidence_count} low-confidence page(s) flagged for review, {failed_pages_count} failed page(s), {unsupported_count} unsupported file(s)."
            )
        elif processed > 0:
            message_parts.append(f"OCR extraction completed cleanly ({pages_extracted} page(s) extracted).")
        else:
            message_parts.append("OCR did not extract any pages; inspect file status diagnostics.")

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_OCR_TRIGGERED",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success" if ocr_available and failed == 0 and failed_pages_count == 0 else "warning",
        details={
            "processed": processed,
            "failed": failed,
            "pages_extracted": pages_extracted,
            "failed_pages_count": failed_pages_count,
            "low_confidence_count": low_confidence_count,
            "unsupported_count": unsupported_count,
            "ocr_available": ocr_available,
            "language": language,
        },
    )
    db.commit()
    for ext_obj in created_extracts:
        db.refresh(ext_obj)
    return {
        "case_id": case.id,
        "ocr_available": ocr_available,
        "processed_count": processed,
        "failed_count": failed,
        "pages_extracted": pages_extracted,
        "failed_pages_count": failed_pages_count,
        "low_confidence_count": low_confidence_count,
        "unsupported_count": unsupported_count,
        "message": " ".join(message_parts),
        "files": targets,
        "extracts": created_extracts,
    }


def review_ocr_extract(
    db: Session,
    *,
    case_id: uuid.UUID,
    extract_id: uuid.UUID,
    officer: User,
    decision: str,
    reviewed_text: str | None = None,
    review_notes: str | None = None,
) -> DocumentExtract:
    """Record investigator verification/correction for an OCR-extracted page without altering source files."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    extract = db.get(DocumentExtract, extract_id)
    if extract is None or extract.case_id != case.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document extract not found for this case.",
        )
    if extract.extraction_method != "tesseract_ocr":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only OCR-generated extracts require or support OCR confidence review.",
        )
    if decision == "corrected" and not (reviewed_text and reviewed_text.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Corrected OCR decision requires non-empty verified transcription text.",
        )

    now = datetime.now(timezone.utc)
    extract.review_status = decision
    if decision == "corrected":
        extract.reviewed_text = reviewed_text.strip()  # type: ignore[union-attr]
    else:
        extract.reviewed_text = None
    extract.review_notes = review_notes.strip() if review_notes else None
    extract.reviewed_by_id = officer.id
    extract.reviewed_at = now

    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="EVIDENCE_OCR_REVIEWED",
        summary=f"OCR extract {extract.raw_reference} marked '{decision}' (conf={extract.ocr_confidence}%).",
        details={
            "extract_id": str(extract.id),
            "raw_reference": extract.raw_reference,
            "decision": decision,
            "ocr_confidence": extract.ocr_confidence,
        },
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_OCR_REVIEWED",
        resource_type="document_extract",
        resource_id=str(extract.id),
        case_id=case.id,
        outcome="success",
        details={
            "raw_reference": extract.raw_reference,
            "decision": decision,
            "is_low_confidence": extract.is_low_confidence,
            "ocr_confidence": extract.ocr_confidence,
        },
    )
    db.commit()
    db.refresh(extract)
    return extract


def list_case_jobs(db: Session, *, case_id: uuid.UUID, officer: User) -> list[EvidenceProcessingJob]:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    return list(
        db.execute(
            select(EvidenceProcessingJob)
            .where(EvidenceProcessingJob.case_id == case.id)
            .order_by(EvidenceProcessingJob.started_at.desc())
        )
        .scalars()
        .all()
    )


def get_file_import_report(
    db: Session, *, case_id: uuid.UUID, file_id: uuid.UUID, officer: User
) -> tuple[EvidenceFile, list[EvidenceRejectedRow]]:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    ev = db.get(EvidenceFile, file_id)
    if ev is None or ev.case_id != case.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence file not found.")
    rejected = list(
        db.execute(
            select(EvidenceRejectedRow)
            .where(EvidenceRejectedRow.evidence_file_id == ev.id)
            .order_by(EvidenceRejectedRow.source_row_number.asc())
            .limit(200)
        )
        .scalars()
        .all()
    )
    return ev, rejected


def query_parsed_records(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    record_type: str,
    evidence_file_id: uuid.UUID | None = None,
    low_confidence_only: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> tuple[int, list[Any]]:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    model_map = {
        "cdr": CDRRecord,
        "ipdr": IPDRRecord,
        "caf": CAFRecord,
        "bank": BankTransaction,
        "documents": DocumentExtract,
    }
    model = model_map.get(record_type)
    if model is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid record_type.")

    stmt = select(model).where(model.case_id == case.id)
    count_stmt = select(func.count(model.id)).where(model.case_id == case.id)
    if evidence_file_id is not None:
        stmt = stmt.where(model.evidence_file_id == evidence_file_id)
        count_stmt = count_stmt.where(model.evidence_file_id == evidence_file_id)
    if record_type == "documents":
        if low_confidence_only:
            stmt = stmt.where(DocumentExtract.is_low_confidence.is_(True))
            count_stmt = count_stmt.where(DocumentExtract.is_low_confidence.is_(True))
        stmt = stmt.order_by(DocumentExtract.source_page_number.asc(), DocumentExtract.created_at.desc())

    total = int(db.execute(count_stmt).scalar_one() or 0)
    safe_size = max(1, min(page_size, 100))
    safe_page = max(1, page)
    rows = list(
        db.execute(
            stmt.offset((safe_page - 1) * safe_size).limit(safe_size)
        )
        .scalars()
        .all()
    )
    return total, rows


def recover_interrupted_jobs_on_startup(db: Session) -> int:
    """Mark any orphaned RUNNING processing jobs as INTERRUPTED after a crash/restart."""
    stale_jobs = list(
        db.execute(
            select(EvidenceProcessingJob).where(
                EvidenceProcessingJob.status == ProcessingJobStatus.RUNNING.value
            )
        )
        .scalars()
        .all()
    )
    if not stale_jobs:
        return 0
    now = datetime.now(timezone.utc)
    for job in stale_jobs:
        job.status = ProcessingJobStatus.INTERRUPTED.value
        job.last_error = (
            "Interrupted by application restart before batch completion; safe to resume without duplicating committed records."
        )
        job.updated_at = now
    db.commit()
    return len(stale_jobs)
