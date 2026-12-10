"""Cross-case common-data identification service with verifiable source references (FR-2.4)."""

from __future__ import annotations

import ipaddress
import re
import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import Case
from app.models.case_memory import CaseIndicator, IndicatorType
from app.models.evidence import EvidenceFile
from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    IPDRRecord,
)
from app.models.user import User
from app.schemas.case import (
    CrossCaseMatchItem,
    CrossCaseMatchesResponse,
    CrossCaseSourceRefItem,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case, _record_case_activity

AMBIGUOUS_NAME_WARNING = (
    "Ambiguity warning: Name match alone is non-unique; corroborate with CAF, "
    "bank KYC, or verified ID records."
)
AMBIGUOUS_COUNTERPARTY_WARNING = (
    "Ambiguity warning: Counterparty/name match alone is non-unique; corroborate with "
    "account KYC or verified transfer reference."
)
AMBIGUOUS_MASKED_ID_WARNING = (
    "Ambiguity warning: Masked KYC identifier shares suffix/mask pattern only and is non-unique "
    "across subscribers; corroborate with full unmasked document or KYC verification."
)
AMBIGUOUS_NON_PUBLIC_IP_WARNING = (
    "Ambiguity warning: Non-globally-routable IP address (private, loopback, link-local, "
    "CGNAT 100.64.0.0/10, or reserved) is shared/non-unique; corroborate with NAT port bindings "
    "and public IP attribution."
)
_CGNAT_IPV4_NETWORK = ipaddress.ip_network("100.64.0.0/10")
_SOURCE_PRIORITY = {
    "cdr": 0,
    "caf": 1,
    "bank": 2,
    "ipdr": 3,
    "evidence_file": 4,
}
_GENERIC_TOKENS = frozenset(
    {
        "na",
        "n/a",
        "none",
        "null",
        "unknown",
        "self",
        "cash",
        "atm",
        "upi",
        "neft",
        "imps",
        "rtgs",
        "transfer",
        "payment",
        "-",
        "--",
    }
)


@dataclass(frozen=True)
class _CaseMatchToken:
    indicator_type: str
    normalized_value: str
    source_type: str
    source_reference: str
    evidence_filename: str | None
    dedupe_key: str
    ambiguity_warning: str | None = None


def _safe_norm_phone(raw_value: str | None) -> str | None:
    if not raw_value:
        return None
    cleaned = raw_value.strip()
    if not cleaned or cleaned.lower() in _GENERIC_TOKENS:
        return None
    # Do not extract phone digits out of alphanumeric customer/broadband IDs such as ACT10023456.
    if re.search(r"[A-Za-z]", cleaned):
        return None
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) < 7 or len(digits) > 15 or len(set(digits)) == 1:
        return None
    return digits


def _safe_norm_device_id(raw_value: str | None) -> str | None:
    if not raw_value:
        return None
    digits = re.sub(r"\D", "", raw_value.strip())
    if len(digits) < 14 or len(digits) > 16 or len(set(digits)) == 1:
        return None
    return digits


def _is_non_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_IPV4_NETWORK:
        return True
    return bool(
        not ip_obj.is_global
        or ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
    )


def _safe_norm_ip_with_warning(raw_value: str | None) -> tuple[str | None, str | None]:
    if not raw_value:
        return None, None
    cleaned = raw_value.strip()
    if not cleaned or cleaned.lower() in _GENERIC_TOKENS:
        return None, None
    try:
        ip_obj = ipaddress.ip_address(cleaned)
    except ValueError:
        return None, None
    if ip_obj.is_unspecified:
        return None, None
    warning = AMBIGUOUS_NON_PUBLIC_IP_WARNING if _is_non_public_ip(ip_obj) else None
    return str(ip_obj), warning


def _safe_norm_ip(raw_value: str | None) -> str | None:
    norm_ip, _ = _safe_norm_ip_with_warning(raw_value)
    return norm_ip


def _is_masked_kyc_identifier(raw_value: str | None, normalized_upper: str) -> bool:
    if raw_value and ("*" in raw_value or "#" in raw_value):
        return True
    return bool(re.search(r"X{3,}", normalized_upper))


def _safe_norm_upper_id(raw_value: str | None, *, min_len: int = 5) -> str | None:
    if not raw_value:
        return None
    cleaned = raw_value.strip()
    if not cleaned or cleaned.lower() in _GENERIC_TOKENS:
        return None
    token = re.sub(r"[\s\-]+", "", cleaned).upper()
    if len(token) < min_len or token.lower() in _GENERIC_TOKENS:
        return None
    return token


def _safe_norm_name(raw_value: str | None) -> str | None:
    if not raw_value:
        return None
    normalized = re.sub(r"\s+", " ", raw_value).strip().lower()
    if len(normalized) < 2 or normalized in _GENERIC_TOKENS:
        return None
    return normalized


def _extract_case_tokens(
    db: Session,
    *,
    case_id: uuid.UUID,
) -> tuple[list[_CaseMatchToken], bool]:
    """Collect manual indicators, file hashes, and parsed CDR/IPDR/CAF/Bank identifiers for one case."""
    tokens: list[_CaseMatchToken] = []
    seen_case_buckets: set[tuple[str, str, str, str | None]] = set()

    def _add_parsed(
        *,
        indicator_type: str,
        normalized_value: str | None,
        source_type: str,
        source_reference: str,
        evidence_file_id: uuid.UUID,
        evidence_filename: str | None,
        ambiguity_warning: str | None = None,
    ) -> None:
        if not normalized_value:
            return
        bucket = f"{source_type}:{evidence_file_id}:{indicator_type}:{normalized_value}"
        sig = (indicator_type, normalized_value, source_type, str(evidence_file_id))
        if sig in seen_case_buckets:
            return
        seen_case_buckets.add(sig)
        tokens.append(
            _CaseMatchToken(
                indicator_type=indicator_type,
                normalized_value=normalized_value,
                source_type=source_type,
                source_reference=source_reference,
                evidence_filename=evidence_filename,
                dedupe_key=bucket,
                ambiguity_warning=ambiguity_warning,
            )
        )

    indicators = (
        db.execute(select(CaseIndicator).where(CaseIndicator.case_id == case_id))
        .scalars()
        .all()
    )
    for ind in indicators:
        tokens.append(
            _CaseMatchToken(
                indicator_type=ind.indicator_type,
                normalized_value=ind.normalized_value,
                source_type=ind.source_type,
                source_reference=ind.source_reference,
                evidence_filename=None,
                dedupe_key=f"indicator:{ind.id}",
                ambiguity_warning=ind.confidence_note,
            )
        )

    files = (
        db.execute(select(EvidenceFile).where(EvidenceFile.case_id == case_id))
        .scalars()
        .all()
    )
    file_name_map = {ef.id: ef.original_filename for ef in files}
    for ef in files:
        tokens.append(
            _CaseMatchToken(
                indicator_type="evidence_sha256",
                normalized_value=ef.sha256_hash,
                source_type="evidence_file",
                source_reference=ef.original_filename,
                evidence_filename=ef.original_filename,
                dedupe_key=f"file:{ef.id}",
                ambiguity_warning=None,
            )
        )

    has_parsed = False

    cdrs = (
        db.execute(
            select(CDRRecord)
            .where(CDRRecord.case_id == case_id)
            .order_by(CDRRecord.source_row_number.asc(), CDRRecord.id.asc())
        )
        .scalars()
        .all()
    )
    if cdrs:
        has_parsed = True
    for rec in cdrs:
        fname = file_name_map.get(rec.evidence_file_id, rec.raw_reference.split(":")[0])
        _add_parsed(
            indicator_type="phone",
            normalized_value=_safe_norm_phone(rec.calling_number),
            source_type="cdr",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )
        _add_parsed(
            indicator_type="phone",
            normalized_value=_safe_norm_phone(rec.called_number),
            source_type="cdr",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )
        _add_parsed(
            indicator_type="imei",
            normalized_value=_safe_norm_device_id(rec.imei),
            source_type="cdr",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )
        _add_parsed(
            indicator_type="imsi",
            normalized_value=_safe_norm_device_id(rec.imsi),
            source_type="cdr",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )

    ipdrs = (
        db.execute(
            select(IPDRRecord)
            .where(IPDRRecord.case_id == case_id)
            .order_by(IPDRRecord.source_row_number.asc(), IPDRRecord.id.asc())
        )
        .scalars()
        .all()
    )
    if ipdrs:
        has_parsed = True
    for rec in ipdrs:
        fname = file_name_map.get(rec.evidence_file_id, rec.raw_reference.split(":")[0])
        for ip_val in (rec.source_ip, rec.destination_ip, rec.public_ip):
            norm_ip, ip_warning = _safe_norm_ip_with_warning(ip_val)
            _add_parsed(
                indicator_type="ip_address",
                normalized_value=norm_ip,
                source_type="ipdr",
                source_reference=rec.raw_reference,
                evidence_file_id=rec.evidence_file_id,
                evidence_filename=fname,
                ambiguity_warning=ip_warning,
            )
        sub_phone = _safe_norm_phone(rec.subscriber_id)
        if sub_phone:
            _add_parsed(
                indicator_type="phone",
                normalized_value=sub_phone,
                source_type="ipdr",
                source_reference=rec.raw_reference,
                evidence_file_id=rec.evidence_file_id,
                evidence_filename=fname,
            )
        else:
            _add_parsed(
                indicator_type="subscriber_id",
                normalized_value=_safe_norm_upper_id(rec.subscriber_id, min_len=4),
                source_type="ipdr",
                source_reference=rec.raw_reference,
                evidence_file_id=rec.evidence_file_id,
                evidence_filename=fname,
            )

    cafs = (
        db.execute(
            select(CAFRecord)
            .where(CAFRecord.case_id == case_id)
            .order_by(CAFRecord.source_row_number.asc(), CAFRecord.id.asc())
        )
        .scalars()
        .all()
    )
    if cafs:
        has_parsed = True
    for rec in cafs:
        fname = file_name_map.get(rec.evidence_file_id, rec.raw_reference.split(":")[0])
        _add_parsed(
            indicator_type="phone",
            normalized_value=_safe_norm_phone(rec.msisdn),
            source_type="caf",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )
        _add_parsed(
            indicator_type="imei",
            normalized_value=_safe_norm_device_id(rec.imei_at_activation),
            source_type="caf",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )
        _add_parsed(
            indicator_type="sim_iccid",
            normalized_value=_safe_norm_upper_id(rec.sim_iccid, min_len=10),
            source_type="caf",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )
        norm_identity_id = _safe_norm_upper_id(rec.identity_number, min_len=5)
        id_warning = (
            AMBIGUOUS_MASKED_ID_WARNING
            if norm_identity_id and _is_masked_kyc_identifier(rec.identity_number, norm_identity_id)
            else None
        )
        _add_parsed(
            indicator_type="identity_document",
            normalized_value=norm_identity_id,
            source_type="caf",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
            ambiguity_warning=id_warning,
        )
        _add_parsed(
            indicator_type="name",
            normalized_value=_safe_norm_name(rec.subscriber_name),
            source_type="caf",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
            ambiguity_warning=AMBIGUOUS_NAME_WARNING,
        )

    banks = (
        db.execute(
            select(BankTransaction)
            .where(BankTransaction.case_id == case_id)
            .order_by(BankTransaction.source_row_number.asc(), BankTransaction.id.asc())
        )
        .scalars()
        .all()
    )
    if banks:
        has_parsed = True
    for rec in banks:
        fname = file_name_map.get(rec.evidence_file_id, rec.raw_reference.split(":")[0])
        _add_parsed(
            indicator_type="bank_account",
            normalized_value=_safe_norm_upper_id(rec.account_number, min_len=6),
            source_type="bank",
            source_reference=rec.raw_reference,
            evidence_file_id=rec.evidence_file_id,
            evidence_filename=fname,
        )
        if rec.upi_reference:
            upi_clean = rec.upi_reference.strip()
            if upi_clean and upi_clean.lower() not in _GENERIC_TOKENS and len(upi_clean) >= 5:
                upi_norm = upi_clean.lower() if "@" in upi_clean else _safe_norm_upper_id(upi_clean, min_len=5)
                _add_parsed(
                    indicator_type="upi_reference",
                    normalized_value=upi_norm,
                    source_type="bank",
                    source_reference=rec.raw_reference,
                    evidence_file_id=rec.evidence_file_id,
                    evidence_filename=fname,
                )
        if rec.counterparty:
            cp = rec.counterparty.strip()
            if cp and cp.lower() not in _GENERIC_TOKENS:
                if "@" in cp and len(cp) >= 5 and " " not in cp:
                    _add_parsed(
                        indicator_type="upi_reference",
                        normalized_value=cp.lower(),
                        source_type="bank",
                        source_reference=rec.raw_reference,
                        evidence_file_id=rec.evidence_file_id,
                        evidence_filename=fname,
                    )
                elif re.fullmatch(r"[A-Za-z0-9\-]{8,24}", cp) and sum(c.isdigit() for c in cp) >= 6:
                    _add_parsed(
                        indicator_type="bank_account",
                        normalized_value=_safe_norm_upper_id(cp, min_len=6),
                        source_type="bank",
                        source_reference=rec.raw_reference,
                        evidence_file_id=rec.evidence_file_id,
                        evidence_filename=fname,
                    )
                else:
                    _add_parsed(
                        indicator_type="name",
                        normalized_value=_safe_norm_name(cp),
                        source_type="bank",
                        source_reference=rec.raw_reference,
                        evidence_file_id=rec.evidence_file_id,
                        evidence_filename=fname,
                        ambiguity_warning=AMBIGUOUS_COUNTERPARTY_WARNING,
                    )

    return tokens, has_parsed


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
        return (
            str(ip_obj),
            AMBIGUOUS_NON_PUBLIC_IP_WARNING if _is_non_public_ip(ip_obj) else None,
        )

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


def _source_sort_key(tok: _CaseMatchToken) -> tuple[int, str, str]:
    return (
        _SOURCE_PRIORITY.get(tok.source_type, 5),
        tok.evidence_filename or "",
        tok.source_reference,
    )


def _dedupe_source_tokens(tokens: list[_CaseMatchToken]) -> list[_CaseMatchToken]:
    unique: list[_CaseMatchToken] = []
    seen: set[tuple[str, str, str | None]] = set()
    for tok in sorted(tokens, key=_source_sort_key):
        key = (tok.source_type, tok.source_reference, tok.evidence_filename)
        if key in seen:
            continue
        seen.add(key)
        unique.append(tok)
    return unique


def identify_cross_case_common_data(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
) -> CrossCaseMatchesResponse:
    """Identify verifiable common data across an officer's authorized cases (FR-2.4)."""
    current_case = _get_isolated_case(db, case_id=case_id, officer=officer)
    matches: list[CrossCaseMatchItem] = []

    current_tokens, current_has_parsed = _extract_case_tokens(db, case_id=current_case.id)
    any_parsed_available = current_has_parsed

    current_groups: dict[tuple[str, str], list[_CaseMatchToken]] = {}
    for tok in current_tokens:
        current_groups.setdefault((tok.indicator_type, tok.normalized_value), []).append(tok)

    other_cases = (
        db.execute(
            select(Case)
            .where(
                Case.assigned_officer_id == officer.id,
                Case.id != current_case.id,
            )
            .order_by(Case.created_at.desc())
        )
        .scalars()
        .all()
    )

    other_groups: dict[tuple[str, str, uuid.UUID], tuple[Case, list[_CaseMatchToken]]] = {}
    for other_case in other_cases:
        other_tokens, other_has_parsed = _extract_case_tokens(db, case_id=other_case.id)
        if other_has_parsed:
            any_parsed_available = True
        for otok in other_tokens:
            gkey = (otok.indicator_type, otok.normalized_value, other_case.id)
            if gkey not in other_groups:
                other_groups[gkey] = (other_case, [])
            other_groups[gkey][1].append(otok)

    # Group by (indicator_type, normalized_value, matched_case_id) so N x M cross-file combinations
    # collapse into one structured match per entity-pair-case while retaining all source provenances.
    for (ind_type, norm_val), cur_list in current_groups.items():
        cur_unique = _dedupe_source_tokens(cur_list)
        primary_cur = cur_unique[0]

        matching_targets = [
            (other_case, _dedupe_source_tokens(other_list))
            for (otype, oval, _ocid), (other_case, other_list) in other_groups.items()
            if otype == ind_type and oval == norm_val
        ]
        matching_targets.sort(key=lambda item: item[0].crime_number)

        for other_case, other_unique in matching_targets:
            primary_other = other_unique[0]
            warnings = [
                w
                for w in (
                    *(t.ambiguity_warning for t in cur_unique),
                    *(t.ambiguity_warning for t in other_unique),
                )
                if w
            ]
            ambiguity = warnings[0] if warnings else None
            if ind_type == "name" and not ambiguity:
                ambiguity = AMBIGUOUS_NAME_WARNING

            matches.append(
                CrossCaseMatchItem(
                    indicator_type=ind_type,
                    normalized_value=norm_val,
                    current_case_source_type=primary_cur.source_type,
                    current_case_source_reference=primary_cur.source_reference,
                    current_evidence_filename=primary_cur.evidence_filename,
                    matched_case_id=other_case.id,
                    matched_crime_number=other_case.crime_number,
                    matched_case_title=other_case.title,
                    matched_source_type=primary_other.source_type,
                    matched_source_reference=primary_other.source_reference,
                    matched_evidence_filename=primary_other.evidence_filename,
                    current_case_sources=[
                        CrossCaseSourceRefItem(
                            source_type=t.source_type,
                            source_reference=t.source_reference,
                            evidence_filename=t.evidence_filename,
                        )
                        for t in cur_unique
                    ],
                    matched_case_sources=[
                        CrossCaseSourceRefItem(
                            source_type=t.source_type,
                            source_reference=t.source_reference,
                            evidence_filename=t.evidence_filename,
                        )
                        for t in other_unique
                    ],
                    ambiguity_warning=ambiguity,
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
        details={
            "match_count": len(matches),
            "parsed_evidence_available": any_parsed_available,
        },
    )
    db.commit()

    coverage_note = (
        "Evaluates parsed CDR, IPDR, CAF, and bank transaction records alongside registered case "
        "indicators and SHA-256 evidence hashes across your authorized cases. "
        "Matches are grouped per entity-and-case to prevent cross-file fan-out while retaining every source file reference. "
        "Name-only, masked KYC, and non-public/CGNAT IP matches carry explicit ambiguity warnings."
        if any_parsed_available
        else (
            "Evaluates registered case indicators (phone, IMEI, bank account, name, IP) "
            "and evidence file SHA-256 hashes across your authorized cases. "
            "No parsed CDR, IPDR, CAF, or bank records are present in your accessible cases yet."
        )
    )

    return CrossCaseMatchesResponse(
        case_id=current_case.id,
        crime_number=current_case.crime_number,
        parsed_evidence_available=any_parsed_available,
        coverage_note=coverage_note,
        matches=matches,
    )
