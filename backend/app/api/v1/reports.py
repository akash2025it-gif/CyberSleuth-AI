"""Case report, letter, and plain-text email draft endpoints (IO-only, FR-12)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.db.session import get_db
from app.models.user import User, UserSession
from app.reports.document_service import (
    generate_case_document,
    list_case_documents,
    preview_case_document,
    resolve_case_document_download,
)
from app.schemas.reports import (
    GeneratedDocumentItem,
    ReportGenerateRequest,
    ReportPreviewRequest,
    ReportPreviewResponse,
)

router = APIRouter(prefix="/cases/{case_id}/reports", tags=["reports"])


@router.post("/preview", response_model=ReportPreviewResponse)
def preview_document(
    case_id: uuid.UUID,
    payload: ReportPreviewRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.DOCUMENT_GENERATION)
    ),
    db: Session = Depends(get_db),
) -> ReportPreviewResponse:
    officer, _ = auth_ctx
    return preview_case_document(db, case_id=case_id, officer=officer, req=payload)


@router.post(
    "/generate",
    response_model=GeneratedDocumentItem,
    status_code=status.HTTP_201_CREATED,
)
def generate_document(
    case_id: uuid.UUID,
    payload: ReportGenerateRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.DOCUMENT_GENERATION)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GeneratedDocumentItem:
    officer, _ = auth_ctx
    doc = generate_case_document(
        db,
        case_id=case_id,
        officer=officer,
        req=payload,
        settings=settings,
    )
    return GeneratedDocumentItem.model_validate(doc)


@router.get("", response_model=list[GeneratedDocumentItem])
def get_case_documents(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.DOCUMENT_GENERATION)
    ),
    db: Session = Depends(get_db),
) -> list[GeneratedDocumentItem]:
    officer, _ = auth_ctx
    rows = list_case_documents(db, case_id=case_id, officer=officer)
    return [GeneratedDocumentItem.model_validate(r) for r in rows]


@router.get("/{doc_id}/download")
def download_case_document(
    case_id: uuid.UUID,
    doc_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.DOCUMENT_GENERATION)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    officer, _ = auth_ctx
    doc, target = resolve_case_document_download(
        db, case_id=case_id, doc_id=doc_id, officer=officer, settings=settings
    )
    media_map = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "txt": "text/plain; charset=utf-8",
    }
    return FileResponse(
        path=str(target),
        media_type=media_map.get(doc.output_format, "application/octet-stream"),
        filename=target.name,
    )
