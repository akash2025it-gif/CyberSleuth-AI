"""Read-only evidence folder inventory, category confirmation, and SHA-256 integrity verification."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import compute_file_sha256
from app.models.case import Case
from app.models.evidence import (
    EvidenceCategory,
    EvidenceFile,
    EvidenceProcessingStatus,
    IntegrityStatus,
)
from app.models.user import User
from app.parsers.common import classify_evidence_file, ensure_path_inside_folder
from app.services.audit_service import append_audit_log
from app.services.case_service import (
    _get_isolated_case,
    _paths_overlap,
    _record_case_activity,
    validate_evidence_folder_path,
)
from app.storage.evidence_storage import get_evidence_storage


def _is_temp_or_hidden_office_lock(filename: str) -> bool:
    return filename.startswith("~$") or filename in {"Thumbs.db", ".DS_Store", "desktop.ini"}


def scan_case_evidence_folder(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """
    Scan the case's assigned folder in strict read-only mode, hash every file with SHA-256,
    classify formats without parsing records, and report unsupported files/symlinks.
    """
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    if not case.evidence_folder_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No evidence folder is assigned to this case. Assign a folder manually first.",
        )

    active_settings = settings or get_settings()
    validation = validate_evidence_folder_path(
        case.evidence_folder_path,
        settings=active_settings,
        db=db,
        current_case_id=case.id,
    )
    if not validation.is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=validation.reason or "Assigned evidence folder is no longer valid.",
        )

    folder_root = Path(validation.normalized_path).resolve(strict=True)
    protected_dirs = [
        active_settings.reports_output_root,
        active_settings.case_workspaces_root,
        active_settings.audit_export_root,
        active_settings.local_models_dir,
    ]

    existing_rows = db.execute(
        select(EvidenceFile).where(EvidenceFile.case_id == case.id)
    ).scalars().all()
    existing_by_rel = {row.relative_path: row for row in existing_rows}

    seen_rel_paths: set[str] = set()
    warnings: list[str] = []
    scanned_count = 0
    supported_count = 0
    unsupported_count = 0
    integrity_mismatch_count = 0
    now = datetime.now(timezone.utc)

    for root, dirs, files in os.walk(folder_root, followlinks=False):
        root_path = Path(root)
        # Skip symlinked or protected subdirectories without modifying anything
        safe_dirs: list[str] = []
        for d in dirs:
            sub = root_path / d
            if sub.is_symlink():
                warnings.append(f"Skipped symbolic link directory '{d}'.")
                continue
            if any(_paths_overlap(sub, p) for p in protected_dirs):
                warnings.append(f"Excluded system output directory '{d}' from evidence scan.")
                continue
            safe_dirs.append(d)
        dirs[:] = safe_dirs

        for fname in sorted(files):
            if _is_temp_or_hidden_office_lock(fname):
                continue

            raw_file = root_path / fname
            if raw_file.is_symlink():
                warnings.append(f"Skipped symbolic link file '{raw_file.name}'.")
                continue

            try:
                resolved_file = ensure_path_inside_folder(raw_file, folder_root)
            except (ValueError, OSError) as exc:
                warnings.append(str(exc))
                continue

            rel_path = resolved_file.relative_to(folder_root).as_posix()
            seen_rel_paths.add(rel_path)
            scanned_count += 1

            stat = resolved_file.stat()
            sha256_hex = compute_file_sha256(resolved_file)

            try:
                detected_cat, ocr_recommended, scan_meta = classify_evidence_file(resolved_file)
            except Exception as exc:
                detected_cat = EvidenceCategory.OTHER.value
                ocr_recommended = False
                scan_meta = {"classification_warning": str(exc)}
                warnings.append(f"Could not inspect '{rel_path}': {exc}")

            is_unsupported = detected_cat == EvidenceCategory.UNSUPPORTED.value
            if is_unsupported:
                unsupported_count += 1
            else:
                supported_count += 1

            existing = existing_by_rel.get(rel_path)
            if existing is None:
                ev = EvidenceFile(
                    case_id=case.id,
                    relative_path=rel_path,
                    original_filename=resolved_file.name,
                    file_extension=resolved_file.suffix.lower() or "(none)",
                    file_size_bytes=stat.st_size,
                    sha256_hash=sha256_hex,
                    integrity_status=IntegrityStatus.VERIFIED.value,
                    detected_category=detected_cat,
                    confirmed_category=None,
                    processing_status=(
                        EvidenceProcessingStatus.UNSUPPORTED.value
                        if is_unsupported
                        else EvidenceProcessingStatus.INVENTORIED.value
                    ),
                    is_selected=not is_unsupported,
                    ocr_recommended=ocr_recommended,
                    ocr_status="recommended" if ocr_recommended else "not_needed",
                    parser_metadata_json={"scan": scan_meta},
                    discovered_at=now,
                    verified_at=now,
                )
                db.add(ev)
            else:
                # Re-scan never auto-parses and detects post-inventory modification via SHA-256 mismatch
                if existing.sha256_hash != sha256_hex:
                    existing.integrity_status = IntegrityStatus.MISMATCH.value
                    integrity_mismatch_count += 1
                    msg = (
                        f"SHA-256 mismatch detected on '{rel_path}': "
                        f"expected {existing.sha256_hash[:12]}..., observed {sha256_hex[:12]}...."
                    )
                    warnings.append(msg)
                    existing.warnings_json = [msg]
                else:
                    existing.integrity_status = IntegrityStatus.VERIFIED.value
                existing.file_size_bytes = stat.st_size
                existing.verified_at = now
                if existing.processing_status == EvidenceProcessingStatus.UNSUPPORTED.value and not is_unsupported:
                    existing.processing_status = EvidenceProcessingStatus.INVENTORIED.value
                existing.detected_category = detected_cat
                existing.ocr_recommended = ocr_recommended

    missing_count = 0
    for rel_path, row in existing_by_rel.items():
        if rel_path not in seen_rel_paths:
            row.integrity_status = IntegrityStatus.MISSING.value
            missing_count += 1
            warnings.append(f"Previously inventoried file missing from folder: '{rel_path}'.")

    case.updated_at = now
    summary_text = (
        f"Scanned evidence folder ({scanned_count} files: {supported_count} supported, "
        f"{unsupported_count} unsupported). Waiting for investigator confirmation before parsing."
    )
    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="EVIDENCE_FOLDER_SCANNED",
        summary=summary_text,
        details={
            "scanned_count": scanned_count,
            "supported_count": supported_count,
            "unsupported_count": unsupported_count,
            "integrity_mismatch_count": integrity_mismatch_count,
            "missing_count": missing_count,
        },
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_FOLDER_SCANNED",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success",
        details={
            "scanned_count": scanned_count,
            "supported_count": supported_count,
            "unsupported_count": unsupported_count,
            "integrity_mismatch_count": integrity_mismatch_count,
        },
    )
    db.commit()

    inventory = list_case_evidence_files(db, case_id=case.id, officer=officer)
    return {
        "case_id": case.id,
        "folder_path": str(folder_root),
        "scanned_count": scanned_count,
        "supported_count": supported_count,
        "unsupported_count": unsupported_count,
        "integrity_mismatch_count": integrity_mismatch_count,
        "missing_count": missing_count,
        "warnings": warnings,
        "files": inventory,
    }


def list_case_evidence_files(
    db: Session, *, case_id: uuid.UUID, officer: User
) -> list[EvidenceFile]:
    """List inventoried evidence files isolated to this case and assigned officer."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    rows = db.execute(
        select(EvidenceFile)
        .where(EvidenceFile.case_id == case.id)
        .order_by(EvidenceFile.relative_path.asc())
    ).scalars().all()
    return list(rows)


def update_evidence_file_selection(
    db: Session,
    *,
    case_id: uuid.UUID,
    file_id: uuid.UUID,
    officer: User,
    confirmed_category: str | None = None,
    is_selected: bool | None = None,
) -> EvidenceFile:
    """Allow the Investigating Officer to confirm/correct category and subset selection before parsing."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    ev = db.get(EvidenceFile, file_id)
    if ev is None or ev.case_id != case.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence file not found in this case.",
        )

    if ev.processing_status == EvidenceProcessingStatus.UNSUPPORTED.value:
        if confirmed_category is not None and confirmed_category != EvidenceCategory.UNSUPPORTED.value:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Unsupported binary/archive file types cannot be converted into structured evidence.",
            )
        if is_selected:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Unsupported files cannot be selected for parsing.",
            )

    if confirmed_category is not None:
        ev.confirmed_category = confirmed_category
        if ev.processing_status in {
            EvidenceProcessingStatus.INVENTORIED.value,
            EvidenceProcessingStatus.SKIPPED.value,
        }:
            ev.processing_status = EvidenceProcessingStatus.CONFIRMED.value

    if is_selected is not None:
        ev.is_selected = is_selected
        if not is_selected and ev.processing_status in {
            EvidenceProcessingStatus.INVENTORIED.value,
            EvidenceProcessingStatus.CONFIRMED.value,
        }:
            ev.processing_status = EvidenceProcessingStatus.SKIPPED.value
        elif is_selected and ev.processing_status == EvidenceProcessingStatus.SKIPPED.value:
            ev.processing_status = (
                EvidenceProcessingStatus.CONFIRMED.value
                if ev.confirmed_category
                else EvidenceProcessingStatus.INVENTORIED.value
            )

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_SELECTION_UPDATED",
        resource_type="evidence_file",
        resource_id=str(ev.id),
        case_id=case.id,
        outcome="success",
        details={
            "relative_path": ev.relative_path,
            "confirmed_category": ev.confirmed_category,
            "is_selected": ev.is_selected,
        },
    )
    db.commit()
    db.refresh(ev)
    return ev


def resolve_evidence_file_path(
    case: Case,
    ev: EvidenceFile,
    settings: Settings | None = None,
) -> Path:
    """Resolve an evidence file path safely for either local_folder or private web_upload storage."""
    cfg = settings or get_settings()
    if ev.intake_source == "web_upload":
        if not ev.storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Uploaded evidence storage key is missing.",
            )
        storage = get_evidence_storage(cfg)
        return storage.resolve_local_path(case_id=case.id, storage_key=ev.storage_key)

    if not case.evidence_folder_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No evidence folder assigned to this case.",
        )
    folder_root = Path(case.evidence_folder_path).resolve(strict=True)
    return ensure_path_inside_folder(folder_root / ev.relative_path, folder_root)


def upload_case_evidence_files(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    files: list[UploadFile],
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Stream-upload browser evidence files into private per-case storage with SHA-256 verification."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one evidence file must be provided.",
        )

    cfg = settings or get_settings()
    storage = get_evidence_storage(cfg)
    existing_hashes = {
        row.sha256_hash
        for row in db.execute(
            select(EvidenceFile).where(EvidenceFile.case_id == case.id)
        )
        .scalars()
        .all()
    }

    uploaded_files: list[EvidenceFile] = []
    skipped_duplicates: list[dict[str, Any]] = []
    rejected_files: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for upload in files:
        raw_name = upload.filename or ""
        try:
            stored = storage.save_stream(
                case_id=case.id,
                original_filename=raw_name,
                stream=upload.file,
                max_bytes=cfg.max_evidence_upload_bytes,
            )
        except HTTPException as exc:
            rejected_files.append(
                {
                    "filename": Path(raw_name.replace("\\", "/")).name or "(unnamed)",
                    "reason": str(exc.detail),
                    "sha256_hash": None,
                }
            )
            continue
        finally:
            try:
                upload.file.close()
            except Exception:
                pass

        if stored.sha256_hash in existing_hashes:
            storage.delete_object(case_id=case.id, storage_key=stored.storage_key)
            skipped_duplicates.append(
                {
                    "filename": stored.sanitized_filename,
                    "reason": "Duplicate evidence file (identical SHA-256 already exists in this case).",
                    "sha256_hash": stored.sha256_hash,
                }
            )
            continue

        resolved_path = storage.resolve_local_path(
            case_id=case.id, storage_key=stored.storage_key
        )
        detected_cat, ocr_rec, _scan_meta = classify_evidence_file(resolved_path)
        ev_status = (
            EvidenceProcessingStatus.UNSUPPORTED.value
            if detected_cat == EvidenceCategory.UNSUPPORTED.value
            else EvidenceProcessingStatus.INVENTORIED.value
        )
        ev = EvidenceFile(
            case_id=case.id,
            relative_path=f"uploads/{stored.storage_key}",
            original_filename=stored.sanitized_filename,
            file_extension=stored.file_extension,
            file_size_bytes=stored.file_size_bytes,
            sha256_hash=stored.sha256_hash,
            integrity_status=IntegrityStatus.VERIFIED.value,
            detected_category=detected_cat,
            confirmed_category=None,
            processing_status=ev_status,
            is_selected=detected_cat != EvidenceCategory.UNSUPPORTED.value,
            ocr_recommended=ocr_rec,
            discovered_at=now,
            verified_at=now,
            intake_source="web_upload",
            storage_backend=stored.storage_backend,
            storage_key=stored.storage_key,
            uploaded_by_id=officer.id,
            uploaded_at=now,
        )
        db.add(ev)
        existing_hashes.add(stored.sha256_hash)
        uploaded_files.append(ev)

    if uploaded_files:
        db.flush()
        _record_case_activity(
            db,
            case=case,
            actor=officer,
            action_type="EVIDENCE_FILES_UPLOADED",
            summary=f"Uploaded {len(uploaded_files)} evidence file(s) to private case storage ({len(skipped_duplicates)} duplicate(s), {len(rejected_files)} rejected).",
            details={
                "uploaded_count": len(uploaded_files),
                "skipped_duplicates": len(skipped_duplicates),
                "rejected_count": len(rejected_files),
            },
        )
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="EVIDENCE_FILE_UPLOADED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="success",
            details={
                "uploaded_file_ids": [str(ev.id) for ev in uploaded_files],
                "sha256_hashes": [ev.sha256_hash for ev in uploaded_files],
                "skipped_duplicates": len(skipped_duplicates),
                "rejected_count": len(rejected_files),
            },
        )
        db.commit()
        for ev in uploaded_files:
            db.refresh(ev)
    elif skipped_duplicates or rejected_files:
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="EVIDENCE_FILE_UPLOAD_REJECTED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="failure",
            details={
                "skipped_duplicates": len(skipped_duplicates),
                "rejected_count": len(rejected_files),
            },
        )
        db.commit()

    return {
        "case_id": case.id,
        "uploaded_files": uploaded_files,
        "skipped_duplicates": skipped_duplicates,
        "rejected_files": rejected_files,
    }


def verify_case_evidence_integrity(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Recompute SHA-256 over raw original files on disk and verify zero tampering occurred."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    files = list_case_evidence_files(db, case_id=case.id, officer=officer)
    if not files and not case.evidence_folder_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No evidence folder or uploaded evidence files exist in this case.",
        )

    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    verified = 0
    mismatched = 0
    missing = 0
    results: list[dict[str, Any]] = []

    for ev in files:
        try:
            resolved = resolve_evidence_file_path(case, ev, settings=cfg)
        except Exception as exc:
            ev.integrity_status = IntegrityStatus.MISMATCH.value
            ev.verified_at = now
            mismatched += 1
            results.append(
                {
                    "file_id": str(ev.id),
                    "relative_path": ev.relative_path,
                    "expected_sha256": ev.sha256_hash,
                    "observed_sha256": None,
                    "integrity_status": IntegrityStatus.MISMATCH.value,
                    "detail": str(exc),
                }
            )
            continue

        if not resolved.exists():
            ev.integrity_status = IntegrityStatus.MISSING.value
            ev.verified_at = now
            missing += 1
            results.append(
                {
                    "file_id": str(ev.id),
                    "relative_path": ev.relative_path,
                    "expected_sha256": ev.sha256_hash,
                    "observed_sha256": None,
                    "integrity_status": IntegrityStatus.MISSING.value,
                }
            )
            continue

        observed = compute_file_sha256(resolved)

        if observed == ev.sha256_hash:
            ev.integrity_status = IntegrityStatus.VERIFIED.value
            verified += 1
        else:
            ev.integrity_status = IntegrityStatus.MISMATCH.value
            mismatched += 1

        ev.verified_at = now
        results.append(
            {
                "file_id": str(ev.id),
                "relative_path": ev.relative_path,
                "expected_sha256": ev.sha256_hash,
                "observed_sha256": observed,
                "integrity_status": ev.integrity_status,
            }
        )

    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="EVIDENCE_INTEGRITY_VERIFIED",
        summary=f"SHA-256 verification completed ({verified} verified, {mismatched} mismatch, {missing} missing).",
        details={"verified": verified, "mismatch": mismatched, "missing": missing},
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="EVIDENCE_INTEGRITY_VERIFIED",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success" if mismatched == 0 and missing == 0 else "warning",
        details={"verified": verified, "mismatch": mismatched, "missing": missing},
    )
    db.commit()

    return {
        "case_id": case.id,
        "verified_at": now,
        "total_files": len(files),
        "verified_count": verified,
        "mismatch_count": mismatched,
        "missing_count": missing,
        "results": results,
    }
