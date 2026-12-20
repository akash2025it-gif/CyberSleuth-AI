"""Evidence intake, SHA-256 verification, batch parsing, and optional OCR endpoints (IO-only)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import require_permission
from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.db.session import get_db
from app.models.user import User, UserSession
from app.schemas.evidence import (
    BankTransactionItem,
    CAFRecordItem,
    CDRRecordItem,
    DocumentExtractItem,
    EvidenceFileItem,
    EvidenceFileSelectionUpdate,
    EvidenceUploadResponse,
    FileImportReportResponse,
    FolderScanResponse,
    IPDRRecordItem,
    IntegrityVerificationResponse,
    OcrResultResponse,
    OcrReviewRequest,
    OcrStatusResponse,
    OcrTriggerRequest,
    ParsedRecordsPageResponse,
    ProcessEvidenceRequest,
    ProcessingJobResponse,
    RejectedRowItem,
    UploadSkippedItem,
)
from app.services.evidence_service import (
    list_case_evidence_files,
    scan_case_evidence_folder,
    update_evidence_file_selection,
    upload_case_evidence_files,
    verify_case_evidence_integrity,
)
from app.services.job_worker import evidence_job_worker
from app.services.processing_service import (
    create_queued_processing_job,
    get_case_job_status,
    get_file_import_report,
    get_ocr_case_status,
    list_case_jobs,
    prepare_retry_case_job,
    query_parsed_records,
    resume_evidence_processing_job,
    review_ocr_extract,
    start_evidence_processing,
    trigger_explicit_ocr,
)

router = APIRouter(prefix="/cases/{case_id}/evidence", tags=["evidence"])


@router.post("/upload", response_model=EvidenceUploadResponse, status_code=status.HTTP_201_CREATED)
def upload_evidence_files(
    case_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvidenceUploadResponse:
    """Stream-upload browser evidence files into private per-case storage with SHA-256 verification."""
    officer, _ = auth_ctx
    result = upload_case_evidence_files(
        db,
        case_id=case_id,
        officer=officer,
        files=files,
        settings=settings,
    )
    return EvidenceUploadResponse(
        case_id=result["case_id"],
        uploaded_files=[EvidenceFileItem.model_validate(f) for f in result["uploaded_files"]],
        skipped_duplicates=[UploadSkippedItem(**d) for d in result["skipped_duplicates"]],
        rejected_files=[UploadSkippedItem(**r) for r in result["rejected_files"]],
    )


@router.post("/scan", response_model=FolderScanResponse)
def scan_folder(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> FolderScanResponse:
    officer, _ = auth_ctx
    result = scan_case_evidence_folder(db, case_id=case_id, officer=officer)
    return FolderScanResponse(
        case_id=result["case_id"],
        folder_path=result["folder_path"],
        scanned_count=result["scanned_count"],
        supported_count=result["supported_count"],
        unsupported_count=result["unsupported_count"],
        integrity_mismatch_count=result["integrity_mismatch_count"],
        missing_count=result["missing_count"],
        warnings=result["warnings"],
        files=[EvidenceFileItem.model_validate(f) for f in result["files"]],
    )


@router.get("/files", response_model=list[EvidenceFileItem])
def list_files(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> list[EvidenceFileItem]:
    officer, _ = auth_ctx
    rows = list_case_evidence_files(db, case_id=case_id, officer=officer)
    return [EvidenceFileItem.model_validate(r) for r in rows]


@router.patch("/files/{file_id}", response_model=EvidenceFileItem)
def update_file_selection(
    case_id: uuid.UUID,
    file_id: uuid.UUID,
    payload: EvidenceFileSelectionUpdate,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> EvidenceFileItem:
    officer, _ = auth_ctx
    updated = update_evidence_file_selection(
        db,
        case_id=case_id,
        file_id=file_id,
        officer=officer,
        confirmed_category=(
            payload.confirmed_category.value if payload.confirmed_category else None
        ),
        is_selected=payload.is_selected,
    )
    return EvidenceFileItem.model_validate(updated)


@router.post("/verify-integrity", response_model=IntegrityVerificationResponse)
def verify_integrity(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> IntegrityVerificationResponse:
    officer, _ = auth_ctx
    res = verify_case_evidence_integrity(db, case_id=case_id, officer=officer)
    return IntegrityVerificationResponse(**res)


@router.post("/process", response_model=ProcessingJobResponse)
def process_selected_evidence(
    case_id: uuid.UUID,
    payload: ProcessEvidenceRequest,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProcessingJobResponse:
    officer, _ = auth_ctx
    if payload.async_mode:
        job = create_queued_processing_job(
            db,
            case_id=case_id,
            officer=officer,
            confirm_processing=payload.confirm_processing,
            file_ids=payload.file_ids,
        )
        session_factory = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
        evidence_job_worker.submit_job(
            case_id=case_id,
            officer_id=officer.id,
            job_id=job.id,
            session_factory=session_factory,
            settings=settings,
        )
        return ProcessingJobResponse.model_validate(job)

    job = start_evidence_processing(
        db,
        case_id=case_id,
        officer=officer,
        confirm_processing=payload.confirm_processing,
        file_ids=payload.file_ids,
        settings=settings,
    )
    return ProcessingJobResponse.model_validate(job)


@router.get("/jobs", response_model=list[ProcessingJobResponse])
def list_jobs(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> list[ProcessingJobResponse]:
    officer, _ = auth_ctx
    jobs = list_case_jobs(db, case_id=case_id, officer=officer)
    return [ProcessingJobResponse.model_validate(j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=ProcessingJobResponse)
def get_job_status(
    case_id: uuid.UUID,
    job_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> ProcessingJobResponse:
    officer, _ = auth_ctx
    job = get_case_job_status(db, case_id=case_id, job_id=job_id, officer=officer)
    return ProcessingJobResponse.model_validate(job)


@router.post("/jobs/{job_id}/retry", response_model=ProcessingJobResponse)
def retry_job(
    case_id: uuid.UUID,
    job_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProcessingJobResponse:
    officer, _ = auth_ctx
    job = prepare_retry_case_job(db, case_id=case_id, job_id=job_id, officer=officer)
    session_factory = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
    evidence_job_worker.submit_job(
        case_id=case_id,
        officer_id=officer.id,
        job_id=job.id,
        session_factory=session_factory,
        settings=settings,
    )
    return ProcessingJobResponse.model_validate(job)


@router.post("/jobs/{job_id}/resume", response_model=ProcessingJobResponse)
def resume_job(
    case_id: uuid.UUID,
    job_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> ProcessingJobResponse:
    officer, _ = auth_ctx
    job = resume_evidence_processing_job(db, case_id=case_id, job_id=job_id, officer=officer)
    return ProcessingJobResponse.model_validate(job)


@router.get("/files/{file_id}/report", response_model=FileImportReportResponse)
def get_import_report(
    case_id: uuid.UUID,
    file_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> FileImportReportResponse:
    officer, _ = auth_ctx
    ev, rejected = get_file_import_report(db, case_id=case_id, file_id=file_id, officer=officer)
    return FileImportReportResponse(
        file=EvidenceFileItem.model_validate(ev),
        rejected_rows=[RejectedRowItem.model_validate(r) for r in rejected],
    )


@router.get("/records/{record_type}", response_model=ParsedRecordsPageResponse)
def get_parsed_records(
    case_id: uuid.UUID,
    record_type: str,
    evidence_file_id: uuid.UUID | None = None,
    low_confidence_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OPERATIONS)),
    db: Session = Depends(get_db),
) -> ParsedRecordsPageResponse:
    officer, _ = auth_ctx
    total, rows = query_parsed_records(
        db,
        case_id=case_id,
        officer=officer,
        record_type=record_type,
        evidence_file_id=evidence_file_id,
        low_confidence_only=low_confidence_only,
        page=page,
        page_size=page_size,
    )
    schema_map = {
        "cdr": CDRRecordItem,
        "ipdr": IPDRRecordItem,
        "caf": CAFRecordItem,
        "bank": BankTransactionItem,
        "documents": DocumentExtractItem,
    }
    schema_cls = schema_map[record_type]
    items = [schema_cls.model_validate(r).model_dump(mode="json") for r in rows]
    return ParsedRecordsPageResponse(
        record_type=record_type,  # type: ignore[arg-type]
        total_count=total,
        page=page,
        page_size=page_size,
        items=items,
    )


@router.get("/ocr-status", response_model=OcrStatusResponse)
def get_optional_ocr_status(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OCR)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OcrStatusResponse:
    officer, _ = auth_ctx
    res = get_ocr_case_status(db, case_id=case_id, officer=officer, settings=settings)
    return OcrStatusResponse(**res)


@router.post("/ocr", response_model=OcrResultResponse)
def run_optional_ocr(
    case_id: uuid.UUID,
    payload: OcrTriggerRequest,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OCR)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OcrResultResponse:
    officer, _ = auth_ctx
    res = trigger_explicit_ocr(
        db,
        case_id=case_id,
        officer=officer,
        confirm_ocr=payload.confirm_ocr,
        file_ids=payload.file_ids,
        language=payload.language,
        settings=settings,
    )
    return OcrResultResponse(
        case_id=res["case_id"],
        ocr_available=res["ocr_available"],
        processed_count=res["processed_count"],
        failed_count=res["failed_count"],
        pages_extracted=res["pages_extracted"],
        failed_pages_count=res["failed_pages_count"],
        low_confidence_count=res["low_confidence_count"],
        unsupported_count=res["unsupported_count"],
        message=res["message"],
        files=[EvidenceFileItem.model_validate(f) for f in res["files"]],
        extracts=[DocumentExtractItem.model_validate(e) for e in res["extracts"]],
    )


@router.patch("/ocr/extracts/{extract_id}/review", response_model=DocumentExtractItem)
def review_case_ocr_extract(
    case_id: uuid.UUID,
    extract_id: uuid.UUID,
    payload: OcrReviewRequest,
    auth_ctx: tuple[User, UserSession] = Depends(require_permission(Permission.EVIDENCE_OCR)),
    db: Session = Depends(get_db),
) -> DocumentExtractItem:
    officer, _ = auth_ctx
    extract = review_ocr_extract(
        db,
        case_id=case_id,
        extract_id=extract_id,
        officer=officer,
        decision=payload.decision,
        reviewed_text=payload.reviewed_text,
        review_notes=payload.review_notes,
    )
    return DocumentExtractItem.model_validate(extract)
