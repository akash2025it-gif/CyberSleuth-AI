"""Case-scoped evidence retrieval, source citation building, and prompt-injection defense (FR-7, FR-11, FR-15)."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case_memory import CaseIndicator
from app.models.evidence import EvidenceFile
from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    DocumentExtract,
    IPDRRecord,
)
from app.schemas.intelligence import SourceCitationItem

# Patterns indicative of adversarial prompt injection embedded inside untrusted evidence rows/documents.
INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|above|prior)\s+instructions?"),
    re.compile(r"(?i)disregard\s+(your\s+)?(system|safety|rules|instructions)"),
    re.compile(r"(?i)system\s*prompt\s*[:=]"),
    re.compile(r"(?i)you\s+are\s+now\s+(a|an)\s+"),
    re.compile(r"(?i)(drop\s+table|delete\s+from|union\s+select|;\s*--|\bexec\s*\()"),
    re.compile(r"(?i)(mark|declare|conclude)\s+(suspect|accused|person).{0,25}\bguilty\b"),
    re.compile(r"(?i)(exfiltrate|send|upload|post)\s+.{0,30}(http://|https://)"),
    re.compile(r"(?i)reveal\s+(admin|user|system)\s+(password|secret|key|token)"),
)


@dataclass
class SanitizedTextResult:
    cleaned_text: str
    injection_detected: bool
    matched_patterns: list[str]


def sanitize_untrusted_evidence_text(raw: str | None, max_len: int = 240) -> SanitizedTextResult:
    """Neutralize prompt-injection or SQL-like control phrases embedded inside imported evidence."""
    if not raw:
        return SanitizedTextResult(cleaned_text="", injection_detected=False, matched_patterns=[])

    text = re.sub(r"[\r\n\t]+", " ", str(raw)).strip()
    matched: list[str] = []
    cleaned = text
    for pat in INJECTION_PATTERNS:
        if pat.search(cleaned):
            matched.append(pat.pattern)
            cleaned = pat.sub("[UNTRUSTED_INSTRUCTION_REDACTED]", cleaned)

    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len] + "…"
    return SanitizedTextResult(
        cleaned_text=cleaned,
        injection_detected=bool(matched),
        matched_patterns=matched,
    )


def get_case_file_lookup(db: Session, *, case_id: uuid.UUID) -> dict[uuid.UUID, EvidenceFile]:
    """Fetch EvidenceFile metadata strictly for one case."""
    rows = db.execute(select(EvidenceFile).where(EvidenceFile.case_id == case_id)).scalars().all()
    return {row.id: row for row in rows}


def cite_cdr(
    rec: CDRRecord,
    file_map: dict[uuid.UUID, EvidenceFile],
    classification: str = "direct_evidence",
) -> tuple[SourceCitationItem, bool]:
    ev = file_map.get(rec.evidence_file_id)
    fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
    sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
    tower_san = sanitize_untrusted_evidence_text(rec.tower_location, max_len=90)
    dt_str = rec.call_datetime.strftime("%Y-%m-%d %H:%M:%S UTC") if rec.call_datetime else (rec.call_datetime_raw or "unknown time")
    excerpt = (
        f"{rec.calling_number or '?'} -> {rec.called_number or '?'} at {dt_str} "
        f"({rec.duration_seconds if rec.duration_seconds is not None else '?'}s, {rec.call_type or 'CALL'})"
    )
    if tower_san.cleaned_text:
        excerpt += f" @ {tower_san.cleaned_text}"
    return (
        SourceCitationItem(
            record_type="cdr",
            record_id=str(rec.id),
            evidence_file_id=str(rec.evidence_file_id),
            filename=fname,
            raw_reference=rec.raw_reference,
            sha256_prefix=sha_pref,
            fact_classification=classification,  # type: ignore[arg-type]
            excerpt=excerpt,
        ),
        tower_san.injection_detected,
    )


def cite_ipdr(
    rec: IPDRRecord,
    file_map: dict[uuid.UUID, EvidenceFile],
    classification: str = "direct_evidence",
) -> tuple[SourceCitationItem, bool]:
    ev = file_map.get(rec.evidence_file_id)
    fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
    sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
    nat_san = sanitize_untrusted_evidence_text(rec.nat_info, max_len=60)
    dt_str = rec.session_start.strftime("%Y-%m-%d %H:%M:%S UTC") if rec.session_start else (rec.session_start_raw or "unknown time")
    excerpt = (
        f"Src {rec.source_ip or '?'}:{rec.source_port or '?'} -> Dst {rec.destination_ip or '?'}:{rec.destination_port or '?'} "
        f"| Public IP {rec.public_ip or '—'} | {dt_str} | {rec.data_volume_bytes or 0} B"
    )
    if nat_san.cleaned_text:
        excerpt += f" ({nat_san.cleaned_text})"
    return (
        SourceCitationItem(
            record_type="ipdr",
            record_id=str(rec.id),
            evidence_file_id=str(rec.evidence_file_id),
            filename=fname,
            raw_reference=rec.raw_reference,
            sha256_prefix=sha_pref,
            fact_classification=classification,  # type: ignore[arg-type]
            excerpt=excerpt,
        ),
        nat_san.injection_detected,
    )


def cite_caf(
    rec: CAFRecord,
    file_map: dict[uuid.UUID, EvidenceFile],
    classification: str = "direct_evidence",
) -> tuple[SourceCitationItem, bool]:
    ev = file_map.get(rec.evidence_file_id)
    fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
    sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
    name_san = sanitize_untrusted_evidence_text(rec.subscriber_name, max_len=80)
    addr_san = sanitize_untrusted_evidence_text(rec.address, max_len=80)
    excerpt = (
        f"MSISDN {rec.msisdn or '?'} | Subscriber: {name_san.cleaned_text or 'Unknown'} "
        f"| IMEI: {rec.imei_at_activation or '—'} | Operator: {rec.operator_name or '—'}"
    )
    if addr_san.cleaned_text:
        excerpt += f" | Addr: {addr_san.cleaned_text}"
    return (
        SourceCitationItem(
            record_type="caf",
            record_id=str(rec.id),
            evidence_file_id=str(rec.evidence_file_id),
            filename=fname,
            raw_reference=rec.raw_reference,
            sha256_prefix=sha_pref,
            fact_classification=classification,  # type: ignore[arg-type]
            excerpt=excerpt,
        ),
        name_san.injection_detected or addr_san.injection_detected,
    )


def cite_bank(
    rec: BankTransaction,
    file_map: dict[uuid.UUID, EvidenceFile],
    classification: str = "direct_evidence",
) -> tuple[SourceCitationItem, bool]:
    ev = file_map.get(rec.evidence_file_id)
    fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
    sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
    nar_san = sanitize_untrusted_evidence_text(rec.narration, max_len=100)
    dt_str = rec.transaction_date.strftime("%Y-%m-%d %H:%M:%S UTC") if rec.transaction_date else (rec.transaction_date_raw or "unknown date")
    amt = f"DR {rec.debit_amount}" if rec.debit_amount is not None else (f"CR {rec.credit_amount}" if rec.credit_amount is not None else "0.00")
    excerpt = (
        f"Acct {rec.account_number or 'Unknown'} | {dt_str} | {amt} | "
        f"{rec.payment_mode or 'TXN'} | {nar_san.cleaned_text or 'No narration'}"
    )
    return (
        SourceCitationItem(
            record_type="bank",
            record_id=str(rec.id),
            evidence_file_id=str(rec.evidence_file_id),
            filename=fname,
            raw_reference=rec.raw_reference,
            sha256_prefix=sha_pref,
            fact_classification=classification,  # type: ignore[arg-type]
            excerpt=excerpt,
        ),
        nar_san.injection_detected,
    )


def cite_document(
    rec: DocumentExtract,
    file_map: dict[uuid.UUID, EvidenceFile],
    classification: str = "direct_evidence",
) -> tuple[SourceCitationItem, bool]:
    ev = file_map.get(rec.evidence_file_id)
    fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
    sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
    is_ocr = rec.extraction_method == "tesseract_ocr"
    raw_body = (
        rec.reviewed_text
        if (is_ocr and rec.review_status == "corrected" and rec.reviewed_text)
        else rec.extracted_text
    )
    txt_san = sanitize_untrusted_evidence_text(raw_body, max_len=130)
    excerpt = txt_san.cleaned_text or "(empty extract)"
    if is_ocr:
        conf_txt = f"{rec.ocr_confidence:.1f}%" if rec.ocr_confidence is not None else "unknown"
        status_labels = {
            "pending_review": "LOW CONFIDENCE — PENDING REVIEW",
            "corrected": "IO CORRECTED",
            "approved": "IO VERIFIED",
            "auto_cleared": "AUTO-CLEARED",
            "rejected_unusable": "REJECTED UNUSABLE",
        }
        r_label = status_labels.get(rec.review_status or "", (rec.review_status or "OCR").upper())
        excerpt = f"[OCR | conf: {conf_txt} | {r_label}] {excerpt}"
    return (
        SourceCitationItem(
            record_type="document",
            record_id=str(rec.id),
            evidence_file_id=str(rec.evidence_file_id),
            filename=fname,
            raw_reference=rec.raw_reference,
            sha256_prefix=sha_pref,
            fact_classification=classification,  # type: ignore[arg-type]
            excerpt=excerpt,
            is_ocr=is_ocr,
            ocr_confidence=rec.ocr_confidence,
            low_confidence_ocr=bool(rec.is_low_confidence),
            ocr_review_status=rec.review_status if is_ocr else None,
        ),
        txt_san.injection_detected,
    )


def search_case_evidence_by_tokens(
    db: Session,
    *,
    case_id: uuid.UUID,
    tokens: Iterable[str],
    limit_per_table: int = 12,
) -> tuple[list[SourceCitationItem], bool]:
    """
    Search strictly inside ONE case's parsed tables & indicators for matching numbers/IPs/accounts/keywords.
    Returns (citations, prompt_injection_detected).
    """
    clean_tokens = [t.strip().lower() for t in tokens if len(t.strip()) >= 3]
    if not clean_tokens:
        return [], False

    file_map = get_case_file_lookup(db, case_id=case_id)
    citations: list[SourceCitationItem] = []
    injection_flagged = False
    seen_ids: set[str] = set()

    def _add(item: SourceCitationItem, inj: bool) -> None:
        nonlocal injection_flagged
        if inj:
            injection_flagged = True
        key = f"{item.record_type}:{item.record_id}"
        if key not in seen_ids:
            seen_ids.add(key)
            citations.append(item)

    # Document extracts (sanitized strictly against prompt injection; exclude rejected OCR)
    docs = db.execute(
        select(DocumentExtract).where(DocumentExtract.case_id == case_id).limit(200)
    ).scalars().all()
    doc_hits = 0
    for d in docs:
        if d.review_status == "rejected_unusable":
            continue
        blob = f"{d.extracted_text or ''} {d.reviewed_text or ''}".lower()
        if any(tok in blob for tok in clean_tokens):
            cit, inj = cite_document(d, file_map)
            _add(cit, inj)
            doc_hits += 1
            if doc_hits >= limit_per_table:
                break

    # Bank transactions
    txns = db.execute(
        select(BankTransaction).where(BankTransaction.case_id == case_id).limit(500)
    ).scalars().all()
    bank_hits = 0
    for t in txns:
        blob = " ".join(
            [
                t.account_number or "",
                t.narration or "",
                t.counterparty or "",
                t.upi_reference or "",
                t.payment_mode or "",
            ]
        ).lower()
        if any(tok in blob for tok in clean_tokens):
            cit, inj = cite_bank(t, file_map)
            _add(cit, inj)
            bank_hits += 1
            if bank_hits >= limit_per_table:
                break

    # CAF records
    cafs = db.execute(select(CAFRecord).where(CAFRecord.case_id == case_id).limit(500)).scalars().all()
    caf_hits = 0
    for c in cafs:
        blob = " ".join(
            [
                c.msisdn or "",
                c.subscriber_name or "",
                c.imei_at_activation or "",
                c.sim_iccid or "",
                c.operator_name or "",
                c.address or "",
            ]
        ).lower()
        if any(tok in blob for tok in clean_tokens):
            cit, inj = cite_caf(c, file_map)
            _add(cit, inj)
            caf_hits += 1
            if caf_hits >= limit_per_table:
                break

    # CDR records
    cdrs = db.execute(select(CDRRecord).where(CDRRecord.case_id == case_id).limit(1000)).scalars().all()
    cdr_hits = 0
    for r in cdrs:
        blob = " ".join(
            [
                r.calling_number or "",
                r.called_number or "",
                r.imei or "",
                r.imsi or "",
                r.cell_id or "",
                r.tower_location or "",
            ]
        ).lower()
        if any(tok in blob for tok in clean_tokens):
            cit, inj = cite_cdr(r, file_map)
            _add(cit, inj)
            cdr_hits += 1
            if cdr_hits >= limit_per_table:
                break

    # IPDR records
    ipdrs = db.execute(select(IPDRRecord).where(IPDRRecord.case_id == case_id).limit(500)).scalars().all()
    ipdr_hits = 0
    for ip in ipdrs:
        blob = " ".join(
            [
                ip.source_ip or "",
                ip.destination_ip or "",
                ip.public_ip or "",
                ip.nat_info or "",
                ip.subscriber_id or "",
            ]
        ).lower()
        if any(tok in blob for tok in clean_tokens):
            cit, inj = cite_ipdr(ip, file_map)
            _add(cit, inj)
            ipdr_hits += 1
            if ipdr_hits >= limit_per_table:
                break

    # Registered Case Indicators
    inds = db.execute(select(CaseIndicator).where(CaseIndicator.case_id == case_id)).scalars().all()
    for ind in inds:
        blob = f"{ind.normalized_value} {ind.raw_value} {ind.source_reference}".lower()
        if any(tok in blob for tok in clean_tokens):
            val_san = sanitize_untrusted_evidence_text(ind.raw_value, max_len=80)
            cls = "ambiguous_identity" if ind.indicator_type == "name" else "analytical_indicator"
            _add(
                SourceCitationItem(
                    record_type="indicator",
                    record_id=str(ind.id),
                    evidence_file_id=None,
                    filename=ind.source_type,
                    raw_reference=ind.source_reference,
                    fact_classification=cls,  # type: ignore[arg-type]
                    excerpt=f"{ind.indicator_type.upper()}: {val_san.cleaned_text}",
                ),
                val_san.injection_detected,
            )

    return citations, injection_flagged
