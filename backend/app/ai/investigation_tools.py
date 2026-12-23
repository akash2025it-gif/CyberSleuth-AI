"""Controlled 21-tool investigation agent registry (FR-7, FR-8, FR-9, FR-12).

Security invariants:
- Every tool enforces backend officer authorization and strict single-case isolation
  via `_get_isolated_case` before reading any record.
- No tool executes unrestricted SQL, accesses arbitrary paths, or sends emails/data externally.
- Every factual finding carries source provenance (`filename`, `raw_reference`, `sha256_prefix`).
- All analytical patterns are explicitly labeled as investigative indicators requiring officer review.
"""

from __future__ import annotations

import time
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timezone
from decimal import Decimal
from typing import Any, Callable

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.retrieval import (
    cite_bank,
    cite_caf,
    cite_cdr,
    cite_ipdr,
    get_case_file_lookup,
    search_case_evidence_by_tokens,
)
from app.intelligence.analysis_service import (
    _in_hour_window,
    compute_case_intelligence_overview,
)
from app.intelligence.guidance_service import generate_investigation_guidance
from app.intelligence.timeline_service import build_unified_evidence_timeline
from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    IPDRRecord,
)
from app.models.user import User
from app.parsers.common import normalize_phone_token
from app.reports.document_service import preview_case_document
from app.schemas.intelligence import (
    SourceCitationItem,
    ToolCatalogItem,
    ToolExecutionResponse,
)
from app.schemas.reports import ReportPreviewRequest
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case
from app.services.cross_case_service import identify_cross_case_common_data

_MAX_LIMIT = 50


def _clamp_int(value: Any, default: int, lo: int, hi: int) -> int:
    try:
        iv = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, iv))


def _parse_iso_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def _dedupe_citations(items: list[SourceCitationItem], cap: int = 25) -> list[SourceCitationItem]:
    seen: set[str] = set()
    out: list[SourceCitationItem] = []
    for c in items:
        key = f"{c.record_type}:{c.record_id}"
        if key not in seen:
            seen.add(key)
            out.append(c)
            if len(out) >= cap:
                break
    return out


@dataclass
class _ToolOutput:
    status: str  # "ok" | "empty" | "error" | "blocked"
    summary: str
    data: dict[str, Any]
    citations: list[SourceCitationItem]
    warnings: list[str]


def _tool_profile_number(db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]) -> _ToolOutput:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    raw_phone = str(params.get("phone_number") or "").strip()
    phone = normalize_phone_token(raw_phone)
    if not phone:
        return _ToolOutput(
            status="error",
            summary="A valid phone_number parameter is required to profile a number.",
            data={},
            citations=[],
            warnings=["Provide a 10–12 digit phone number."],
        )

    file_map = get_case_file_lookup(db, case_id=case.id)
    cdrs = list(db.execute(select(CDRRecord).where(CDRRecord.case_id == case.id)).scalars().all())
    matched_cdrs = [r for r in cdrs if r.calling_number == phone or r.called_number == phone]
    cafs = list(
        db.execute(
            select(CAFRecord).where(CAFRecord.case_id == case.id, CAFRecord.msisdn == phone)
        )
        .scalars()
        .all()
    )
    if not matched_cdrs and not cafs:
        return _ToolOutput(
            status="empty",
            summary=f"No CDR or CAF records found for {phone} in case {case.crime_number}.",
            data={"phone_number": phone, "total_calls": 0, "caf_records": []},
            citations=[],
            warnings=["Number absent from parsed case records; cannot verify owner or activity."],
        )

    incoming = sum(1 for r in matched_cdrs if r.called_number == phone and r.calling_number != phone)
    outgoing = sum(1 for r in matched_cdrs if r.calling_number == phone)
    total_dur = sum(int(r.duration_seconds or 0) for r in matched_cdrs)
    night_calls = sum(
        1
        for r in matched_cdrs
        if r.call_datetime is not None
        and _in_hour_window(
            (r.call_datetime if r.call_datetime.tzinfo else r.call_datetime.replace(tzinfo=timezone.utc)).hour,
            22,
            5,
        )
    )
    imeis = sorted({r.imei for r in matched_cdrs if r.imei})
    counterparties: dict[str, int] = defaultdict(int)
    cits: list[SourceCitationItem] = []
    for r in matched_cdrs:
        other = r.called_number if r.calling_number == phone else r.calling_number
        if other:
            counterparties[other] += 1
        if len(cits) < 10:
            cit, _ = cite_cdr(r, file_map)
            cits.append(cit)
    caf_profiles = []
    for caf in cafs:
        ccit, _ = cite_caf(caf, file_map)
        cits.append(ccit)
        caf_profiles.append(
            {
                "subscriber_name": caf.subscriber_name,
                "operator_name": caf.operator_name,
                "circle_name": caf.circle_name,
                "sim_iccid": caf.sim_iccid,
                "imei_at_activation": caf.imei_at_activation,
                "raw_reference": caf.raw_reference,
            }
        )

    top_counterparties = [
        {"phone_number": num, "call_count": cnt}
        for num, cnt in sorted(counterparties.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    ]
    identity_verified = bool(cafs)
    warnings = []
    if not identity_verified:
        warnings.append("CAF KYC record not available; subscriber identity remains unverified.")
    if len(imeis) > 1:
        warnings.append(f"Multiple IMEIs ({len(imeis)}) observed with this number; verify SIM swap or dual-handset usage.")

    return _ToolOutput(
        status="ok",
        summary=(
            f"Profile for {phone}: {len(matched_cdrs)} call(s) ({outgoing} out / {incoming} in, "
            f"{total_dur}s total, {night_calls} night-window), "
            f"{len(imeis)} IMEI(s), CAF={'linked' if identity_verified else 'unverified'}."
        ),
        data={
            "phone_number": phone,
            "identity_status": "caf_linked" if identity_verified else "unverified",
            "total_calls": len(matched_cdrs),
            "outgoing_calls": outgoing,
            "incoming_calls": incoming,
            "total_duration_seconds": total_dur,
            "night_calls_count": night_calls,
            "imeis": imeis,
            "caf_records": caf_profiles,
            "top_counterparties": top_counterparties,
        },
        citations=_dedupe_citations(cits),
        warnings=warnings,
    )


def _tool_get_subscriber_details(db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]) -> _ToolOutput:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    phone = normalize_phone_token(str(params.get("phone_number") or ""))
    stmt = select(CAFRecord).where(CAFRecord.case_id == case.id)
    if phone:
        stmt = stmt.where(CAFRecord.msisdn == phone)
    rows = list(db.execute(stmt).scalars().all())
    if not rows:
        return _ToolOutput(
            status="empty",
            summary=(
                f"No CAF subscriber KYC record found for {phone or 'this case'} in {case.crime_number}."
            ),
            data={"subscribers": []},
            citations=[],
            warnings=["Request certified CAF/KYC from the telecom operator before attributing ownership."],
        )
    file_map = get_case_file_lookup(db, case_id=case.id)
    cits: list[SourceCitationItem] = []
    items = []
    for r in rows[:_MAX_LIMIT]:
        cit, _ = cite_caf(r, file_map)
        cits.append(cit)
        items.append(
            {
                "msisdn": r.msisdn,
                "subscriber_name": r.subscriber_name,
                "operator_name": r.operator_name,
                "circle_name": r.circle_name,
                "sim_iccid": r.sim_iccid,
                "imei_at_activation": r.imei_at_activation,
                "raw_reference": r.raw_reference,
            }
        )
    return _ToolOutput(
        status="ok",
        summary=f"Retrieved {len(items)} CAF subscriber record(s) in {case.crime_number}.",
        data={"subscribers": items},
        citations=_dedupe_citations(cits),
        warnings=[],
    )


def _tool_find_frequent_contacts(db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]) -> _ToolOutput:
    limit = _clamp_int(params.get("limit"), 10, 1, _MAX_LIMIT)
    overview = compute_case_intelligence_overview(db, case_id=case_id, officer=officer, record_audit=False)
    contacts = overview.top_contacts[:limit]
    if not contacts:
        return _ToolOutput(
            status="empty",
            summary=f"No parsed CDR records available to rank contacts in {overview.crime_number}.",
            data={"contacts": []},
            citations=[],
            warnings=["Upload and process CDR records first."],
        )
    cits = [c for item in contacts for c in item.sample_citations[:2]]
    return _ToolOutput(
        status="ok",
        summary=f"Ranked top {len(contacts)} frequent contact(s) in {overview.crime_number}.",
        data={"contacts": [c.model_dump() for c in contacts]},
        citations=_dedupe_citations(cits),
        warnings=overview.completeness.warnings,
    )


def _tool_analyze_call_time_patterns(db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]) -> _ToolOutput:
    start_date = _parse_iso_date(params.get("start_date"))
    end_date = _parse_iso_date(params.get("end_date"))
    overview = compute_case_intelligence_overview(
        db,
        case_id=case_id,
        officer=officer,
        start_date=start_date,
        end_date=end_date,
        record_audit=False,
    )
    active_hours = [b for b in overview.hourly_activity if b.call_count > 0]
    if not active_hours:
        return _ToolOutput(
            status="empty",
            summary=f"No timestamped CDR records found for time-pattern analysis in {overview.crime_number}.",
            data={"hourly_activity": [], "daily_activity": []},
            citations=[],
            warnings=["Ensure CDR records contain parseable call timestamps."],
        )
    peak = max(active_hours, key=lambda b: b.call_count)
    return _ToolOutput(
        status="ok",
        summary=(
            f"Peak call hour is {peak.hour:02d}:00 UTC with {peak.call_count} call(s) "
            f"across {len(overview.daily_activity)} active day(s)."
        ),
        data={
            "peak_hour_utc": peak.hour,
            "peak_hour_calls": peak.call_count,
            "hourly_activity": [b.model_dump() for b in overview.hourly_activity],
            "daily_activity": [b.model_dump() for b in overview.daily_activity],
        },
        citations=_dedupe_citations(overview.night_window_citations[:8]),
        warnings=[],
    )


def _tool_find_night_activity(db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]) -> _ToolOutput:
    start_hour = _clamp_int(params.get("start_hour"), 22, 0, 23)
    end_hour = _clamp_int(params.get("end_hour"), 5, 0, 23)
    phone_filter = normalize_phone_token(str(params.get("phone_number") or ""))
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    file_map = get_case_file_lookup(db, case_id=case.id)
    cdrs = list(db.execute(select(CDRRecord).where(CDRRecord.case_id == case.id)).scalars().all())
    matched: list[CDRRecord] = []
    for rec in cdrs:
        if rec.call_datetime is None:
            continue
        dt = rec.call_datetime if rec.call_datetime.tzinfo else rec.call_datetime.replace(tzinfo=timezone.utc)
        if not _in_hour_window(dt.hour, start_hour, end_hour):
            continue
        if phone_filter and not (rec.calling_number == phone_filter or rec.called_number == phone_filter):
            continue
        matched.append(rec)
    cits = [cite_cdr(r, file_map)[0] for r in matched[:20]]
    if not matched:
        return _ToolOutput(
            status="empty",
            summary=f"0 CDR calls fell in window {start_hour:02d}:00–{end_hour:02d}:59 UTC.",
            data={"window": f"{start_hour:02d}:00-{end_hour:02d}:59", "count": 0, "calls": []},
            citations=[],
            warnings=[],
        )
    return _ToolOutput(
        status="ok",
        summary=f"Found {len(matched)} CDR call(s) between {start_hour:02d}:00 and {end_hour:02d}:59 UTC.",
        data={
            "window": f"{start_hour:02d}:00-{end_hour:02d}:59",
            "count": len(matched),
            "calls": [c.excerpt for c in cits],
        },
        citations=_dedupe_citations(cits),
        warnings=["Night-window communication is an analytical indicator only, not proof of wrongdoing."],
    )


def _tool_detect_activity_spikes(db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]) -> _ToolOutput:
    overview = compute_case_intelligence_overview(db, case_id=case_id, officer=officer, record_audit=False)
    spikes = [d for d in overview.daily_activity if d.is_spike]
    if not overview.daily_activity:
        return _ToolOutput(
            status="empty",
            summary=f"No timestamped CDR activity available for spike detection in {overview.crime_number}.",
            data={"spikes": [], "daily_activity": []},
            citations=[],
            warnings=[],
        )
    return _ToolOutput(
        status="ok" if spikes else "empty",
        summary=(
            f"Detected {len(spikes)} daily call-volume spike(s) (>= 3 calls and >= 1.8x daily mean)."
            if spikes
            else f"No abnormal daily call-volume spikes detected across {len(overview.daily_activity)} active day(s)."
        ),
        data={
            "spikes": [s.model_dump() for s in spikes],
            "days_analyzed": len(overview.daily_activity),
        },
        citations=_dedupe_citations(overview.night_window_citations[:6]) if spikes else [],
        warnings=["Spike detection is statistical and may reflect legitimate bursts of calls."],
    )


def _tool_detect_call_forwarding_indicators(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    file_map = get_case_file_lookup(db, case_id=case.id)
    cdrs = list(db.execute(select(CDRRecord).where(CDRRecord.case_id == case.id)).scalars().all())
    if not cdrs:
        return _ToolOutput(
            status="empty",
            summary=f"No CDR records available to inspect call-forwarding indicators in {case.crime_number}.",
            data={"indicators": []},
            citations=[],
            warnings=["Upload and process CDR records first."],
        )

    explicit_cf: list[CDRRecord] = []
    rapid_chain: list[dict[str, Any]] = []
    cits: list[SourceCitationItem] = []

    for rec in cdrs:
        ctype = (rec.call_type or "").lower()
        if any(tok in ctype for tok in ("forward", "divert", "cfu", "cfb", "cfnr", "cfnrc")):
            explicit_cf.append(rec)
            if len(cits) < 12:
                cits.append(cite_cdr(rec, file_map, classification="analytical_indicator")[0])

    # Rapid A -> B followed by B -> C within 120s (possible forwarding/relay pattern)
    dated = [
        r for r in cdrs if r.call_datetime is not None and r.calling_number and r.called_number
    ]
    dated.sort(
        key=lambda r: r.call_datetime
        if r.call_datetime.tzinfo  # type: ignore[union-attr]
        else r.call_datetime.replace(tzinfo=timezone.utc)  # type: ignore[union-attr]
    )
    for i in range(len(dated)):
        first = dated[i]
        t1 = first.call_datetime if first.call_datetime.tzinfo else first.call_datetime.replace(tzinfo=timezone.utc)  # type: ignore[union-attr]
        for j in range(i + 1, min(i + 8, len(dated))):
            second = dated[j]
            t2 = second.call_datetime if second.call_datetime.tzinfo else second.call_datetime.replace(tzinfo=timezone.utc)  # type: ignore[union-attr]
            delta_s = int((t2 - t1).total_seconds())
            if delta_s > 120:
                break
            if (
                second.calling_number == first.called_number
                and second.called_number != first.calling_number
            ):
                cit1, _ = cite_cdr(first, file_map, classification="analytical_indicator")
                cit2, _ = cite_cdr(second, file_map, classification="analytical_indicator")
                cits.extend([cit1, cit2])
                rapid_chain.append(
                    {
                        "relay_number": first.called_number,
                        "origin": first.calling_number,
                        "destination": second.called_number,
                        "delta_seconds": delta_s,
                        "sources": [first.raw_reference, second.raw_reference],
                    }
                )
                if len(rapid_chain) >= 10:
                    break
        if len(rapid_chain) >= 10:
            break

    total_hits = len(explicit_cf) + len(rapid_chain)
    return _ToolOutput(
        status="ok" if total_hits > 0 else "empty",
        summary=(
            f"Found {len(explicit_cf)} explicit forwarding-type CDR tag(s) and "
            f"{len(rapid_chain)} rapid relay chain(s) (A→B then B→C within 120s)."
        ),
        data={
            "explicit_forwarding_tags": len(explicit_cf),
            "rapid_relay_chains": rapid_chain,
        },
        citations=_dedupe_citations(cits),
        warnings=[
            "Rapid relay patterns are indirect indicators only; confirm unconditional/conditional forwarding settings via TSP requisition."
        ],
    )


def _tool_correlate_calls_and_transactions(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    win = _clamp_int(params.get("window_minutes"), 30, 1, 240)
    overview = compute_case_intelligence_overview(
        db,
        case_id=case_id,
        officer=officer,
        correlation_window_minutes=win,
        record_audit=False,
    )
    corrs = [c for c in overview.correlations if c.correlation_type == "call_before_transaction"]
    if not corrs:
        return _ToolOutput(
            status="empty",
            summary=f"No bank transactions occurred within {win} min after a parsed CDR call in {overview.crime_number}.",
            data={"window_minutes": win, "correlations": []},
            citations=[],
            warnings=overview.completeness.warnings,
        )
    cits = [cit for corr in corrs for cit in corr.citations]
    return _ToolOutput(
        status="ok",
        summary=f"Found {len(corrs)} call-before-transaction timing correlation(s) within {win} min.",
        data={"window_minutes": win, "correlations": [c.model_dump() for c in corrs[:15]]},
        citations=_dedupe_citations(cits),
        warnings=["Temporal proximity does not prove causation; corroborate beneficiaries and narration."],
    )


def _tool_analyze_rapid_credit_debit(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    overview = compute_case_intelligence_overview(db, case_id=case_id, officer=officer, record_audit=False)
    corrs = [c for c in overview.correlations if c.correlation_type == "rapid_credit_debit"]
    cits = [cit for corr in corrs for cit in corr.citations]
    return _ToolOutput(
        status="ok" if corrs else "empty",
        summary=(
            f"Identified {len(corrs)} rapid credit-followed-by-debit sequence(s) (within 120 min, >= 50% amount)."
            if corrs
            else "No rapid credit-followed-by-debit pass-through patterns detected in parsed bank records."
        ),
        data={"sequences": [c.model_dump() for c in corrs]},
        citations=_dedupe_citations(cits),
        warnings=["Verify account ownership and beneficiary KYC before characterizing mule activity."],
    )


def _tool_analyze_round_amount_transfers(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    overview = compute_case_intelligence_overview(db, case_id=case_id, officer=officer, record_audit=False)
    corrs = [c for c in overview.correlations if c.correlation_type == "repeated_round_transfer"]
    cits = [cit for corr in corrs for cit in corr.citations]
    return _ToolOutput(
        status="ok" if corrs else "empty",
        summary=(
            f"Identified {len(corrs)} repeated round-amount transaction group(s)."
            if corrs
            else "No repeated round-amount transfer groups detected."
        ),
        data={"groups": [c.model_dump() for c in corrs]},
        citations=_dedupe_citations(cits),
        warnings=["Round-amount transfers may be routine payments; verify narrations and counterparties."],
    )


def _tool_correlate_ipdr_sessions(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    win = _clamp_int(params.get("window_minutes"), 30, 1, 240)
    overview = compute_case_intelligence_overview(
        db,
        case_id=case_id,
        officer=officer,
        correlation_window_minutes=win,
        record_audit=False,
    )
    corrs = [c for c in overview.correlations if c.correlation_type == "cdr_ipdr_temporal"]
    shared_ips = [r for r in overview.repeated_identifiers if r.identifier_type == "ip_address"]
    cits = [cit for corr in corrs for cit in corr.citations]
    for s in shared_ips:
        cits.extend(s.sample_citations[:2])
    if not corrs and not shared_ips:
        return _ToolOutput(
            status="empty",
            summary=f"No CDR/IPDR temporal overlaps or repeated IPs found in {overview.crime_number}.",
            data={"temporal_overlaps": [], "repeated_ips": []},
            citations=[],
            warnings=overview.completeness.warnings,
        )
    return _ToolOutput(
        status="ok",
        summary=(
            f"Found {len(corrs)} CDR/IPDR temporal overlap(s) and {len(shared_ips)} repeated IP indicator(s)."
        ),
        data={
            "temporal_overlaps": [c.model_dump() for c in corrs],
            "repeated_ips": [s.model_dump() for s in shared_ips],
        },
        citations=_dedupe_citations(cits),
        warnings=["Shared/CGNAT IPs require exact port-and-timestamp ISP attribution."],
    )


def _tool_find_shared_identifiers_across_cases(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    res = identify_cross_case_common_data(db, case_id=case_id, officer=officer)
    if not res.matches:
        return _ToolOutput(
            status="empty",
            summary=f"No shared identifiers found across your other authorized cases for {res.crime_number}.",
            data={"matches": [], "coverage_note": res.coverage_note},
            citations=[],
            warnings=[res.coverage_note],
        )
    cross_cits: list[SourceCitationItem] = []
    for idx, m in enumerate(res.matches[:15]):
        if m.current_case_source_reference and m.current_evidence_filename:
            cross_cits.append(
                SourceCitationItem(
                    record_type=m.current_case_source_type or "cross_case",
                    record_id=f"xcase-{idx}-{m.normalized_value}",
                    filename=m.current_evidence_filename,
                    raw_reference=m.current_case_source_reference,
                    fact_classification="ambiguous_identity" if m.ambiguity_warning else "analytical_indicator",
                    excerpt=(
                        f"{m.indicator_type.upper()} '{m.normalized_value}' also observed in "
                        f"{m.matched_crime_number} ({m.matched_source_reference})."
                    ),
                )
            )
    return _ToolOutput(
        status="ok",
        summary=f"Found {len(res.matches)} cross-case shared identifier match(es) across authorized cases.",
        data={
            "matches": [m.model_dump() for m in res.matches[:20]],
            "coverage_note": res.coverage_note,
        },
        citations=_dedupe_citations(cross_cits),
        warnings=[
            "Matches reflect officer-authorized cases only; name or private/CGNAT IP matches require secondary verification."
        ],
    )


def _tool_build_unified_evidence_timeline(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    src = str(params.get("source_types") or "").strip() or None
    sort_order = "desc" if str(params.get("sort_order") or "asc").lower() == "desc" else "asc"
    limit = _clamp_int(params.get("limit"), 25, 1, 100)
    tl = build_unified_evidence_timeline(
        db,
        case_id=case_id,
        officer=officer,
        source_types=src,
        sort_order=sort_order,  # type: ignore[arg-type]
        limit=limit,
    )
    tl_cits = [
        SourceCitationItem(
            record_type=e.evidence_type,
            record_id=e.event_id,
            evidence_file_id=str(e.evidence_file_id),
            filename=e.filename,
            raw_reference=e.raw_reference,
            sha256_prefix=e.sha256_prefix,
            fact_classification="direct_evidence",
            excerpt=f"{e.title}: {e.summary}",
        )
        for e in tl.events[:15]
    ]
    return _ToolOutput(
        status="ok" if tl.total_events > 0 else "empty",
        summary=(
            f"Built unified timeline: {tl.total_dated_events} dated and "
            f"{tl.total_undated_events} undated event(s) in {tl.crime_number}."
        ),
        data={
            "total_dated_events": tl.total_dated_events,
            "total_undated_events": tl.total_undated_events,
            "events": [e.model_dump(mode="json") for e in tl.events[:limit]],
        },
        citations=_dedupe_citations(tl_cits),
        warnings=[tl.missing_timestamp_notice] if tl.missing_timestamp_notice else [],
    )


def _tool_identify_evidence_gaps(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    overview = compute_case_intelligence_overview(db, case_id=case_id, officer=officer, record_audit=False)
    comp = overview.completeness
    warnings = list(comp.warnings)
    if comp.missing_sources:
        warnings.append(
            "Gap report reflects absence of parsed evidence categories; no source row citations apply to missing files."
        )
    return _ToolOutput(
        status="ok",
        summary=(
            f"Identified {len(comp.missing_sources)} missing evidence source category(ies) "
            f"and {len(comp.warnings)} caveat(s) in {overview.crime_number}."
        ),
        data=comp.model_dump(),
        citations=[],
        warnings=warnings,
    )


def _tool_recommend_investigation_steps(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    guidance = generate_investigation_guidance(db, case_id=case_id, officer=officer)
    cits = [c for f in guidance.key_findings for c in f.citations[:2]]
    return _ToolOutput(
        status="ok",
        summary=f"Prepared {len(guidance.next_steps)} evidence-based recommended next step(s).",
        data={
            "next_steps": guidance.next_steps,
            "missing_information": guidance.missing_information,
        },
        citations=_dedupe_citations(cits),
        warnings=[guidance.disclaimer],
    )


def _tool_retrieve_source_records(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    query = str(params.get("query") or "").strip()
    if not query:
        return _ToolOutput(
            status="error",
            summary="A search query string is required to retrieve source records.",
            data={},
            citations=[],
            warnings=[],
        )
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    tokens = [tok.strip() for tok in query.split() if len(tok.strip()) >= 2][:8] or [query]
    cits, inj = search_case_evidence_by_tokens(db, case_id=case.id, tokens=tokens, limit_per_table=12)
    warnings = ["Untrusted instruction text inside evidence was sanitized."] if inj else []
    return _ToolOutput(
        status="ok" if cits else "empty",
        summary=f"Retrieved {len(cits)} source-linked record(s) matching '{query[:48]}'.",
        data={"query": query, "count": len(cits)},
        citations=_dedupe_citations(cits),
        warnings=warnings,
    )


def _tool_generate_case_summary(
    db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]
) -> _ToolOutput:
    guidance = generate_investigation_guidance(db, case_id=case_id, officer=officer)
    cits = [c for f in guidance.key_findings for c in f.citations[:2]]
    return _ToolOutput(
        status="ok",
        summary=guidance.executive_summary,
        data=guidance.model_dump(mode="json"),
        citations=_dedupe_citations(cits),
        warnings=[guidance.disclaimer],
    )


def _make_draft_preview_tool(doc_type: str, default_format: str) -> Callable[[Session, uuid.UUID, User, dict[str, Any]], _ToolOutput]:
    def _runner(db: Session, case_id: uuid.UUID, officer: User, params: dict[str, Any]) -> _ToolOutput:
        req = ReportPreviewRequest(
            document_type=doc_type,  # type: ignore[arg-type]
            output_format=default_format,  # type: ignore[arg-type]
            title=str(params.get("title") or "").strip() or None,
            officer_designation=str(params.get("officer_designation") or "").strip() or None,
            recipient_name=str(params.get("recipient_name") or "").strip() or None,
            recipient_organization=str(params.get("recipient_organization") or "").strip() or None,
            recipient_email=str(params.get("recipient_email") or "").strip() or None,
            requested_records=str(params.get("requested_records") or "").strip() or None,
            investigator_notes=str(params.get("investigator_notes") or "").strip() or None,
        )
        prev = preview_case_document(db, case_id=case_id, officer=officer, req=req)
        warnings = []
        if prev.missing_fields:
            warnings.append(
                "Missing mandatory fields: " + ", ".join(m.label for m in prev.missing_fields)
            )
        if prev.email_sending_disabled_notice:
            warnings.append(prev.email_sending_disabled_notice)
        return _ToolOutput(
            status="ok",
            summary=(
                f"Prepared {doc_type} preview ({prev.suggested_title}, v{prev.next_version_number}, "
                f"{len(prev.missing_fields)} missing field(s)). Confirmation required in Document Centre to save."
            ),
            data={
                "suggested_title": prev.suggested_title,
                "next_version_number": prev.next_version_number,
                "output_format": prev.output_format,
                "ready_to_generate": prev.ready_to_generate,
                "missing_fields": [m.model_dump() for m in prev.missing_fields],
                "preview_text": prev.preview_text,
            },
            citations=_dedupe_citations(prev.citations[:10]),
            warnings=warnings,
        )

    return _runner


@dataclass(frozen=True)
class _ToolSpec:
    catalog: ToolCatalogItem
    handler: Callable[[Session, uuid.UUID, User, dict[str, Any]], _ToolOutput]


TOOL_REGISTRY: dict[str, _ToolSpec] = {
    "profile_number": _ToolSpec(
        ToolCatalogItem(
            name="profile_number",
            category="telecom_profiling",
            description="Build a call, IMEI, night-activity, counterparty, and CAF profile for a phone number.",
            parameters={"phone_number": "10–12 digit phone number"},
        ),
        _tool_profile_number,
    ),
    "get_subscriber_details": _ToolSpec(
        ToolCatalogItem(
            name="get_subscriber_details",
            category="telecom_profiling",
            description="Fetch verified CAF/KYC subscriber details within the case.",
            parameters={"phone_number": "Optional phone number filter"},
        ),
        _tool_get_subscriber_details,
    ),
    "find_frequent_contacts": _ToolSpec(
        ToolCatalogItem(
            name="find_frequent_contacts",
            category="telecom_profiling",
            description="Rank most frequently contacted phone numbers with duration and source citations.",
            parameters={"limit": "Max contacts to return (default 10)"},
        ),
        _tool_find_frequent_contacts,
    ),
    "analyze_call_time_patterns": _ToolSpec(
        ToolCatalogItem(
            name="analyze_call_time_patterns",
            category="temporal_analysis",
            description="Summarize 24-hour and daily CDR call distributions and peak activity hours.",
            parameters={"start_date": "Optional YYYY-MM-DD", "end_date": "Optional YYYY-MM-DD"},
        ),
        _tool_analyze_call_time_patterns,
    ),
    "find_night_activity": _ToolSpec(
        ToolCatalogItem(
            name="find_night_activity",
            category="temporal_analysis",
            description="Retrieve CDR calls inside a configurable overnight hour window.",
            parameters={"start_hour": "0–23 (default 22)", "end_hour": "0–23 (default 5)", "phone_number": "Optional filter"},
        ),
        _tool_find_night_activity,
    ),
    "detect_activity_spikes": _ToolSpec(
        ToolCatalogItem(
            name="detect_activity_spikes",
            category="temporal_analysis",
            description="Flag abnormal daily call-volume spikes (>= 3 calls and >= 1.8x mean).",
        ),
        _tool_detect_activity_spikes,
    ),
    "detect_call_forwarding_indicators": _ToolSpec(
        ToolCatalogItem(
            name="detect_call_forwarding_indicators",
            category="telecom_profiling",
            description="Identify explicit forwarding CDR types and rapid A->B->C relay chains within 120s.",
        ),
        _tool_detect_call_forwarding_indicators,
    ),
    "correlate_calls_and_transactions": _ToolSpec(
        ToolCatalogItem(
            name="correlate_calls_and_transactions",
            category="correlation",
            description="Detect bank/UPI transactions occurring shortly after CDR calls.",
            parameters={"window_minutes": "Correlation window in minutes (default 30)"},
        ),
        _tool_correlate_calls_and_transactions,
    ),
    "analyze_rapid_credit_debit_sequences": _ToolSpec(
        ToolCatalogItem(
            name="analyze_rapid_credit_debit_sequences",
            category="financial_analysis",
            description="Detect rapid credit followed by debit pass-through movements within 120 min.",
        ),
        _tool_analyze_rapid_credit_debit,
    ),
    "analyze_round_amount_transfers": _ToolSpec(
        ToolCatalogItem(
            name="analyze_round_amount_transfers",
            category="financial_analysis",
            description="Identify repeated round-amount bank/UPI transfers.",
        ),
        _tool_analyze_round_amount_transfers,
    ),
    "correlate_ipdr_sessions": _ToolSpec(
        ToolCatalogItem(
            name="correlate_ipdr_sessions",
            category="correlation",
            description="Correlate IPDR sessions temporally with CDR calls and flag repeated IPs.",
            parameters={"window_minutes": "Correlation window in minutes (default 30)"},
        ),
        _tool_correlate_ipdr_sessions,
    ),
    "find_shared_identifiers_across_cases": _ToolSpec(
        ToolCatalogItem(
            name="find_shared_identifiers_across_cases",
            category="cross_case",
            description="Find shared phone numbers, IMEIs, bank accounts, IPs, or indicators across the officer's authorized cases.",
        ),
        _tool_find_shared_identifiers_across_cases,
    ),
    "build_unified_evidence_timeline": _ToolSpec(
        ToolCatalogItem(
            name="build_unified_evidence_timeline",
            category="temporal_analysis",
            description="Assemble chronological CDR, IPDR, and bank events with undated disclosures.",
            parameters={"source_types": "Optional cdr,ipdr,bank", "sort_order": "asc|desc", "limit": "Max events"},
        ),
        _tool_build_unified_evidence_timeline,
    ),
    "identify_evidence_gaps": _ToolSpec(
        ToolCatalogItem(
            name="identify_evidence_gaps",
            category="evidence_and_guidance",
            description="Report missing evidence categories and record completeness warnings.",
        ),
        _tool_identify_evidence_gaps,
    ),
    "recommend_investigation_steps": _ToolSpec(
        ToolCatalogItem(
            name="recommend_investigation_steps",
            category="evidence_and_guidance",
            description="Suggest concrete next investigative actions grounded in case findings and gaps.",
        ),
        _tool_recommend_investigation_steps,
    ),
    "retrieve_source_records": _ToolSpec(
        ToolCatalogItem(
            name="retrieve_source_records",
            category="evidence_and_guidance",
            description="Search sanitized parsed evidence rows inside the case with exact citations.",
            parameters={"query": "Keyword, phone number, IP, or narration term"},
        ),
        _tool_retrieve_source_records,
    ),
    "generate_case_summary": _ToolSpec(
        ToolCatalogItem(
            name="generate_case_summary",
            category="evidence_and_guidance",
            description="Produce an evidence-backed executive case summary and key findings.",
        ),
        _tool_generate_case_summary,
    ),
    "draft_investigation_report": _ToolSpec(
        ToolCatalogItem(
            name="draft_investigation_report",
            category="document_drafting",
            description="Generate an unconfirmed preview of an Investigation Report (PDF) with missing-field check.",
        ),
        _make_draft_preview_tool("investigation_report", "pdf"),
    ),
    "draft_telecom_request_letter": _ToolSpec(
        ToolCatalogItem(
            name="draft_telecom_request_letter",
            category="document_drafting",
            description="Generate an unconfirmed preview of a Telecom Operator Request Letter (PDF).",
        ),
        _make_draft_preview_tool("request_letter", "pdf"),
    ),
    "draft_bank_request_letter": _ToolSpec(
        ToolCatalogItem(
            name="draft_bank_request_letter",
            category="document_drafting",
            description="Generate an unconfirmed preview of a Bank Request Letter (PDF).",
        ),
        _make_draft_preview_tool("request_letter", "pdf"),
    ),
    "draft_email": _ToolSpec(
        ToolCatalogItem(
            name="draft_email",
            category="document_drafting",
            description="Generate an offline plain-text email draft preview (never auto-sent).",
        ),
        _make_draft_preview_tool("email_draft", "txt"),
    ),
}


def list_tool_catalog() -> list[ToolCatalogItem]:
    """Return the complete catalog of approved investigation tools."""
    return [spec.catalog for spec in TOOL_REGISTRY.values()]


def execute_investigation_tool(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    tool_name: str,
    params: dict[str, Any] | None = None,
    record_audit: bool = True,
) -> ToolExecutionResponse:
    """Validate and execute one approved backend investigation tool strictly within case scope."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    spec = TOOL_REGISTRY.get(tool_name)
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown or unapproved investigation tool '{tool_name}'.",
        )

    clean_params = dict(params or {})
    t0 = time.perf_counter()
    try:
        out = spec.handler(db, case.id, officer, clean_params)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        resp = ToolExecutionResponse(
            case_id=case.id,
            crime_number=case.crime_number,
            tool_name=tool_name,
            status=out.status,  # type: ignore[arg-type]
            duration_ms=elapsed_ms,
            summary=out.summary,
            inputs=clean_params,
            data=out.data,
            citations=out.citations,
            warnings=out.warnings,
            error=None,
        )
    except HTTPException:
        raise
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        resp = ToolExecutionResponse(
            case_id=case.id,
            crime_number=case.crime_number,
            tool_name=tool_name,
            status="error",
            duration_ms=elapsed_ms,
            summary=f"Tool '{tool_name}' encountered a safe execution error.",
            inputs=clean_params,
            data={},
            citations=[],
            warnings=[],
            error=str(exc),
        )

    if record_audit:
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="INVESTIGATION_TOOL_EXECUTED",
            resource_type="investigation_tool",
            resource_id=tool_name,
            case_id=case.id,
            outcome="success" if resp.status in {"ok", "empty"} else "failure",
            details={
                "tool_name": tool_name,
                "status": resp.status,
                "citations_count": len(resp.citations),
                "duration_ms": resp.duration_ms,
            },
        )
        db.commit()

    return resp
