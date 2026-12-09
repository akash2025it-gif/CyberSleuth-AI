"""Cross-case common-data identification service with verifiable source references (FR-2.4)."""

from __future__ import annotations

import ipaddress
import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import Case
from app.models.case_memory import CaseIndicator, IndicatorType
from app.models.evidence import EvidenceFile
from app.models.user import User
from app.schemas.case import CrossCaseMatchItem, CrossCaseMatchesResponse
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case, _record_case_activity


def normalize_indicator(
    indicator_type: IndicatorType, raw_value: str
) -> tuple[str, str | None]:
    """Normalize supported entity identifiers deterministically."""
    cleaned = raw_value.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Indicator value cannot be empty.",
        )

    if indicator_type == IndicatorType.PHONE:
        digits = re.sub(r"\D", "", cleaned)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        elif len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) < 7 or len(digits) > 15:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Phone number must contain between 7 and 15 digits.",
            )
        return digits, None

    if indicator_type == IndicatorType.IMEI:
        digits = re.sub(r"\D", "", cleaned)
        if len(digits) < 14 or len(digits) > 16:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="IMEI must contain 14 to 16 digits.",
            )
        return digits, None

    if indicator_type == IndicatorType.BANK_ACCOUNT:
        acct = re.sub(r"[\s\-]+", "", cleaned).upper()
        if len(acct) < 6:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Bank account identifier must be at least 6 characters.",
            )
        return acct, None

    if indicator_type == IndicatorType.IP_ADDRESS:
        try:
            ip_obj = ipaddress.ip_address(cleaned)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid IPv4 or IPv6 address.",
            ) from exc
        return str(ip_obj), None

    if indicator_type == IndicatorType.NAME:
        normalized = re.sub(r"\s+", " ", cleaned).strip().lower()
        if len(normalized) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Name indicator must be at least 2 characters.",
            )
        return (
            normalized,
            "Ambiguity warning: Name match alone is non-unique; corroborate with CAF, bank KYC, or verified ID records.",
        )

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="Unsupported indicator type.",
    )


def register_case_indicator(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    indicator_type: IndicatorType,
    raw_value: str,
    source_type: str,
    source_reference: str,
) -> CaseIndicator:
    """Register a verifiable entity indicator sourced from case intake or records."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    normalized, confidence_note = normalize_indicator(indicator_type, raw_value)
    clean_src_ref = source_reference.strip()
    clean_src_type = source_type.strip().lower()

    if not clean_src_ref:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Source reference is required so every indicator remains verifiable.",
        )

    existing = db.execute(
        select(CaseIndicator).where(
            CaseIndicator.case_id == case.id,
            CaseIndicator.indicator_type == indicator_type.value,
            CaseIndicator.normalized_value == normalized,
            CaseIndicator.source_reference == clean_src_ref,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    indicator = CaseIndicator(
        case_id=case.id,
        indicator_type=indicator_type.value,
        normalized_value=normalized,
        raw_value=raw_value.strip(),
        source_type=clean_src_type,
        source_reference=clean_src_ref,
        confidence_note=confidence_note,
        created_by_id=officer.id,
    )
    db.add(indicator)
    db.flush()

    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="CASE_INDICATOR_REGISTERED",
        summary=f"Registered {indicator_type.value} indicator from {clean_src_ref}.",
        details={
            "indicator_type": indicator_type.value,
            "source_type": clean_src_type,
            "source_reference": clean_src_ref,
        },
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="CASE_INDICATOR_REGISTERED",
        resource_type="case_indicator",
        resource_id=str(indicator.id),
        case_id=case.id,
        outcome="success",
        details={"indicator_type": indicator_type.value, "source_reference": clean_src_ref},
    )
    db.commit()
    db.refresh(indicator)
    return indicator


def list_case_indicators(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
) -> list[CaseIndicator]:
    """List verified indicators belonging strictly to one case."""
    _get_isolated_case(db, case_id=case_id, officer=officer)
    return list(
        db.execute(
            select(CaseIndicator)
            .where(CaseIndicator.case_id == case_id)
            .order_by(CaseIndicator.created_at.desc())
        )
        .scalars()
        .all()
    )


def identify_cross_case_common_data(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
) -> CrossCaseMatchesResponse:
    """Identify verifiable common indicators & file hashes across officer's authorized cases."""
    current_case = _get_isolated_case(db, case_id=case_id, officer=officer)
    matches: list[CrossCaseMatchItem] = []

    current_indicators = (
        db.execute(select(CaseIndicator).where(CaseIndicator.case_id == current_case.id))
        .scalars()
        .all()
    )

    if current_indicators:
        # Query only cases assigned to the authenticated officer (never leak other officers' cases).
        other_rows = db.execute(
            select(CaseIndicator, Case)
            .join(Case, Case.id == CaseIndicator.case_id)
            .where(
                Case.assigned_officer_id == officer.id,
                Case.id != current_case.id,
            )
        ).all()

        by_key: dict[tuple[str, str], list[tuple[CaseIndicator, Case]]] = {}
        for other_ind, other_case in other_rows:
            by_key.setdefault(
                (other_ind.indicator_type, other_ind.normalized_value), []
            ).append((other_ind, other_case))

        for cur in current_indicators:
            for other_ind, other_case in by_key.get(
                (cur.indicator_type, cur.normalized_value), []
            ):
                matches.append(
                    CrossCaseMatchItem(
                        indicator_type=cur.indicator_type,
                        normalized_value=cur.normalized_value,
                        current_case_source_type=cur.source_type,
                        current_case_source_reference=cur.source_reference,
                        matched_case_id=other_case.id,
                        matched_crime_number=other_case.crime_number,
                        matched_case_title=other_case.title,
                        matched_source_type=other_ind.source_type,
                        matched_source_reference=other_ind.source_reference,
                        ambiguity_warning=cur.confidence_note or other_ind.confidence_note,
                    )
                )

    # Also correlate verified evidence file SHA-256 hashes across officer's own cases.
    cur_files = (
        db.execute(select(EvidenceFile).where(EvidenceFile.case_id == current_case.id))
        .scalars()
        .all()
    )
    if cur_files:
        other_files = db.execute(
            select(EvidenceFile, Case)
            .join(Case, Case.id == EvidenceFile.case_id)
            .where(
                Case.assigned_officer_id == officer.id,
                Case.id != current_case.id,
            )
        ).all()
        files_by_hash: dict[str, list[tuple[EvidenceFile, Case]]] = {}
        for ef, other_case in other_files:
            files_by_hash.setdefault(ef.sha256_hash, []).append((ef, other_case))

        for cf in cur_files:
            for ef, other_case in files_by_hash.get(cf.sha256_hash, []):
                matches.append(
                    CrossCaseMatchItem(
                        indicator_type="evidence_sha256",
                        normalized_value=cf.sha256_hash,
                        current_case_source_type="evidence_file",
                        current_case_source_reference=cf.original_filename,
                        matched_case_id=other_case.id,
                        matched_crime_number=other_case.crime_number,
                        matched_case_title=other_case.title,
                        matched_source_type="evidence_file",
                        matched_source_reference=ef.original_filename,
                        ambiguity_warning=None,
                    )
                )

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="CROSS_CASE_IDENTIFICATION_QUERIED",
        resource_type="case",
        resource_id=str(current_case.id),
        case_id=current_case.id,
        outcome="success",
        details={"match_count": len(matches)},
    )
    db.commit()

    return CrossCaseMatchesResponse(
        case_id=current_case.id,
        crime_number=current_case.crime_number,
        parsed_evidence_available=False,
        coverage_note=(
            "Evaluates registered case indicators (phone, IMEI, bank account, name, IP) "
            "and evidence file SHA-256 hashes across your authorized cases. "
            "Automated CDR/IPDR/CAF/Bank record matching activates in Milestones 4–5 after evidence parsing."
        ),
        matches=matches,
    )
