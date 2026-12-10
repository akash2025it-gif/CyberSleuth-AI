"""Unified chronological evidence timeline across CDR calls, IPDR sessions, and bank transactions (FR-8)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.retrieval import get_case_file_lookup, sanitize_untrusted_evidence_text
from app.models.evidence_records import BankTransaction, CDRRecord, IPDRRecord
from app.models.user import User
from app.schemas.intelligence import (
    EvidenceTimelineResponse,
    TimelineEventItem,
    TimelineEvidenceType,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case

SUPPORTED_TIMELINE_TYPES: tuple[TimelineEvidenceType, ...] = ("cdr", "ipdr", "bank")


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_timeline_source_filters(source_types: str | None) -> list[TimelineEvidenceType]:
    """Validate and preserve canonical order of requested evidence types."""
    if source_types is None or not source_types.strip():
        return list(SUPPORTED_TIMELINE_TYPES)

    requested = [tok.strip().lower() for tok in source_types.split(",") if tok.strip()]
    if not requested:
        return list(SUPPORTED_TIMELINE_TYPES)

    invalid = [tok for tok in requested if tok not in SUPPORTED_TIMELINE_TYPES]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Unsupported timeline evidence type(s): {', '.join(invalid)}. "
                "Supported types are: cdr, ipdr, bank."
            ),
        )

    return [t for t in SUPPORTED_TIMELINE_TYPES if t in set(requested)]


def build_unified_evidence_timeline(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    source_types: str | None = None,
    include_undated: bool = True,
    start_date: date | None = None,
    end_date: date | None = None,
    sort_order: Literal["asc", "desc"] = "asc",
    limit: int = 250,
    offset: int = 0,
    record_audit: bool = True,
) -> EvidenceTimelineResponse:
    """Assemble strictly case-isolated chronological events across CDR, IPDR, and bank records."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    active_filters = parse_timeline_source_filters(source_types)
    file_map = get_case_file_lookup(db, case_id=case.id)

    dated_events: list[TimelineEventItem] = []
    undated_events: list[TimelineEventItem] = []

    def _classify_and_append(item: TimelineEventItem) -> None:
        if item.event_timestamp is not None:
            ev_date = item.event_timestamp.date()
            if start_date and ev_date < start_date:
                return
            if end_date and ev_date > end_date:
                return
            dated_events.append(item)
        else:
            undated_events.append(item)

    if "cdr" in active_filters:
        cdrs = (
            db.execute(select(CDRRecord).where(CDRRecord.case_id == case.id))
            .scalars()
            .all()
        )
        for rec in cdrs:
            ev = file_map.get(rec.evidence_file_id)
            fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
            sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
            ts = _ensure_utc(rec.call_datetime)
            tower_san = sanitize_untrusted_evidence_text(rec.tower_location, max_len=90)
            dur = f"{rec.duration_seconds}s" if rec.duration_seconds is not None else "unknown duration"
            call_kind = rec.call_type or "CALL"
            title = f"{call_kind}: {rec.calling_number or '?'} -> {rec.called_number or '?'}"
            summary_parts = [f"Duration {dur}"]
            if rec.imei:
                summary_parts.append(f"IMEI {rec.imei}")
            if rec.imsi:
                summary_parts.append(f"IMSI {rec.imsi}")
            if tower_san.cleaned_text:
                summary_parts.append(f"Tower: {tower_san.cleaned_text}")

            details: dict[str, Any] = {
                "calling_number": rec.calling_number,
                "called_number": rec.called_number,
                "call_type": rec.call_type,
                "duration_seconds": rec.duration_seconds,
                "imei": rec.imei,
                "imsi": rec.imsi,
                "cell_id": rec.cell_id,
                "tower_location": tower_san.cleaned_text or None,
            }
            _classify_and_append(
                TimelineEventItem(
                    event_id=f"cdr:{rec.id}",
                    evidence_type="cdr",
                    case_id=case.id,
                    crime_number=case.crime_number,
                    evidence_file_id=rec.evidence_file_id,
                    filename=fname,
                    raw_reference=rec.raw_reference,
                    sha256_prefix=sha_pref,
                    event_timestamp=ts,
                    timestamp_raw=rec.call_datetime_raw,
                    timestamp_status="valid" if ts is not None else "missing_or_unparsed",
                    title=title,
                    summary=" | ".join(summary_parts),
                    primary_identifier=rec.calling_number,
                    secondary_identifier=rec.called_number,
                    details=details,
                )
            )

    if "ipdr" in active_filters:
        ipdrs = (
            db.execute(select(IPDRRecord).where(IPDRRecord.case_id == case.id))
            .scalars()
            .all()
        )
        for rec in ipdrs:
            ev = file_map.get(rec.evidence_file_id)
            fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
            sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
            ts = _ensure_utc(rec.session_start)
            nat_san = sanitize_untrusted_evidence_text(rec.nat_info, max_len=80)
            src_endpoint = f"{rec.source_ip or '?'}:{rec.source_port}" if rec.source_port else (rec.source_ip or "?")
            dst_endpoint = f"{rec.destination_ip or '?'}:{rec.destination_port}" if rec.destination_port else (rec.destination_ip or "?")
            title = f"IP Session ({rec.protocol or 'IP'}): {src_endpoint} -> {dst_endpoint}"
            summary_parts = []
            if rec.public_ip:
                summary_parts.append(f"Public IP {rec.public_ip}")
            if rec.subscriber_id:
                summary_parts.append(f"Subscriber {rec.subscriber_id}")
            if rec.data_volume_bytes is not None:
                summary_parts.append(f"Volume {rec.data_volume_bytes} B")
            if nat_san.cleaned_text:
                summary_parts.append(f"NAT: {nat_san.cleaned_text}")
            if not summary_parts:
                summary_parts.append("IPDR session record")

            _classify_and_append(
                TimelineEventItem(
                    event_id=f"ipdr:{rec.id}",
                    evidence_type="ipdr",
                    case_id=case.id,
                    crime_number=case.crime_number,
                    evidence_file_id=rec.evidence_file_id,
                    filename=fname,
                    raw_reference=rec.raw_reference,
                    sha256_prefix=sha_pref,
                    event_timestamp=ts,
                    timestamp_raw=rec.session_start_raw,
                    timestamp_status="valid" if ts is not None else "missing_or_unparsed",
                    title=title,
                    summary=" | ".join(summary_parts),
                    primary_identifier=rec.source_ip,
                    secondary_identifier=rec.public_ip or rec.destination_ip,
                    details={
                        "source_ip": rec.source_ip,
                        "destination_ip": rec.destination_ip,
                        "source_port": rec.source_port,
                        "destination_port": rec.destination_port,
                        "public_ip": rec.public_ip,
                        "protocol": rec.protocol,
                        "data_volume_bytes": rec.data_volume_bytes,
                        "subscriber_id": rec.subscriber_id,
                    },
                )
            )

    if "bank" in active_filters:
        banks = (
            db.execute(select(BankTransaction).where(BankTransaction.case_id == case.id))
            .scalars()
            .all()
        )
        for rec in banks:
            ev = file_map.get(rec.evidence_file_id)
            fname = ev.original_filename if ev else rec.raw_reference.split(":")[0]
            sha_pref = ev.sha256_hash[:12] if ev else rec.source_sha256_hash[:12]
            ts = _ensure_utc(rec.transaction_date)
            nar_san = sanitize_untrusted_evidence_text(rec.narration, max_len=110)
            cp_san = sanitize_untrusted_evidence_text(rec.counterparty, max_len=80)
            amt_label = (
                f"DR INR {rec.debit_amount}"
                if rec.debit_amount is not None
                else (
                    f"CR INR {rec.credit_amount}"
                    if rec.credit_amount is not None
                    else "Amount unavailable"
                )
            )
            title = f"Bank {rec.payment_mode or 'TXN'}: {amt_label} ({rec.account_number or 'Unknown Acct'})"
            summary_parts = []
            if cp_san.cleaned_text:
                summary_parts.append(f"Counterparty: {cp_san.cleaned_text}")
            if rec.upi_reference:
                summary_parts.append(f"UPI/Ref: {rec.upi_reference}")
            if nar_san.cleaned_text:
                summary_parts.append(nar_san.cleaned_text)
            if not summary_parts:
                summary_parts.append("Bank transaction record")

            _classify_and_append(
                TimelineEventItem(
                    event_id=f"bank:{rec.id}",
                    evidence_type="bank",
                    case_id=case.id,
                    crime_number=case.crime_number,
                    evidence_file_id=rec.evidence_file_id,
                    filename=fname,
                    raw_reference=rec.raw_reference,
                    sha256_prefix=sha_pref,
                    event_timestamp=ts,
                    timestamp_raw=rec.transaction_date_raw,
                    timestamp_status="valid" if ts is not None else "missing_or_unparsed",
                    title=title,
                    summary=" | ".join(summary_parts),
                    primary_identifier=rec.account_number,
                    secondary_identifier=rec.upi_reference or (cp_san.cleaned_text or None),
                    details={
                        "account_number": rec.account_number,
                        "debit_amount": str(rec.debit_amount) if rec.debit_amount is not None else None,
                        "credit_amount": str(rec.credit_amount) if rec.credit_amount is not None else None,
                        "balance_amount": str(rec.balance_amount) if rec.balance_amount is not None else None,
                        "payment_mode": rec.payment_mode,
                        "counterparty": cp_san.cleaned_text or None,
                        "upi_reference": rec.upi_reference,
                    },
                )
            )

    dated_events.sort(
        key=lambda ev: (
            ev.event_timestamp or datetime.min.replace(tzinfo=timezone.utc),
            ev.evidence_type,
            ev.filename,
            ev.raw_reference,
            ev.event_id,
        ),
        reverse=(sort_order == "desc"),
    )
    undated_events.sort(
        key=lambda ev: (ev.evidence_type, ev.filename, ev.raw_reference, ev.event_id)
    )

    total_dated = len(dated_events)
    total_undated = len(undated_events)
    total_all = total_dated + total_undated

    paged_dated = dated_events[offset : offset + limit]
    exposed_undated = undated_events[offset : offset + limit] if include_undated else []

    missing_notice: str | None = None
    if total_undated > 0:
        missing_notice = (
            f"{total_undated} evidence record(s) lack a valid parsed timestamp and are separated "
            "below with their original raw timestamp field preserved. Timestamps are never fabricated."
        )

    if record_audit:
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="UNIFIED_EVIDENCE_TIMELINE_VIEWED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="success",
            details={
                "source_filters": active_filters,
                "dated_count": total_dated,
                "undated_count": total_undated,
            },
        )
        db.commit()

    return EvidenceTimelineResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        active_source_filters=active_filters,
        sort_order=sort_order,
        total_dated_events=total_dated,
        total_undated_events=total_undated,
        total_events=total_all,
        missing_timestamp_notice=missing_notice,
        events=paged_dated,
        undated_events=exposed_undated,
    )
