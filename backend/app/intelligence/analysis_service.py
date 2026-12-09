"""Deterministic evidence-based intelligence engine (FR-8): contacts, time windows, CDR/IPDR/Bank correlations."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    DocumentExtract,
    IPDRRecord,
)
from app.models.user import User
from app.parsers.common import normalize_phone_token
from app.schemas.intelligence import (
    CaseCompletenessItem,
    ContactFrequencyItem,
    CorrelationFindingItem,
    DailyActivityBucket,
    DeviceOrIdentifierSummary,
    HourlyActivityBucket,
    IntelligenceOverviewResponse,
    SourceCitationItem,
    SubjectProfileItem,
)
from app.ai.retrieval import (
    cite_bank,
    cite_caf,
    cite_cdr,
    cite_ipdr,
    get_case_file_lookup,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case


def _in_hour_window(hour: int, start_hour: int, end_hour: int) -> bool:
    """Evaluate hour-of-day membership supporting overnight wrap-around (e.g. 22..5)."""
    if start_hour <= end_hour:
        return start_hour <= hour <= end_hour
    return hour >= start_hour or hour <= end_hour


def compute_case_intelligence_overview(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    start_date: date | None = None,
    end_date: date | None = None,
    start_hour: int = 22,
    end_hour: int = 5,
    correlation_window_minutes: int = 30,
    record_audit: bool = True,
) -> IntelligenceOverviewResponse:
    """Compute strictly case-isolated FR-8 intelligence analytics directly from parsed DB records."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    file_map = get_case_file_lookup(db, case_id=case.id)

    all_cdrs = list(
        db.execute(select(CDRRecord).where(CDRRecord.case_id == case.id)).scalars().all()
    )
    all_ipdrs = list(
        db.execute(select(IPDRRecord).where(IPDRRecord.case_id == case.id)).scalars().all()
    )
    all_cafs = list(
        db.execute(select(CAFRecord).where(CAFRecord.case_id == case.id)).scalars().all()
    )
    all_banks = list(
        db.execute(select(BankTransaction).where(BankTransaction.case_id == case.id))
        .scalars()
        .all()
    )
    all_docs = list(
        db.execute(select(DocumentExtract).where(DocumentExtract.case_id == case.id))
        .scalars()
        .all()
    )

    missing_sources: list[str] = []
    if not all_cdrs:
        missing_sources.append("CDR (Call Detail Records)")
    if not all_ipdrs:
        missing_sources.append("IPDR (IP Detail Records)")
    if not all_cafs:
        missing_sources.append("CAF (Subscriber KYC Records)")
    if not all_banks:
        missing_sources.append("Bank Statements / Transactions")
    if not all_docs:
        missing_sources.append("Document / OCR Extracts")

    completeness_warnings: list[str] = []
    if all_cdrs and not all_cafs:
        completeness_warnings.append(
            "CAF subscriber records are not present; MSISDN owners remain unverified unless linked from another source."
        )
    if all_cdrs and not all_banks:
        completeness_warnings.append(
            "No bank statements parsed in this case; financial correlation cannot be computed."
        )

    completeness = CaseCompletenessItem(
        cdr_count=len(all_cdrs),
        ipdr_count=len(all_ipdrs),
        caf_count=len(all_cafs),
        bank_count=len(all_banks),
        document_extract_count=len(all_docs),
        missing_sources=missing_sources,
        warnings=completeness_warnings,
    )

    # Filter CDRs by optional date range (timestamped records obey date bounds cleanly)
    filtered_cdrs: list[CDRRecord] = []
    for c in all_cdrs:
        if c.call_datetime is not None:
            d = c.call_datetime.date()
            if start_date and d < start_date:
                continue
            if end_date and d > end_date:
                continue
        elif start_date or end_date:
            continue
        filtered_cdrs.append(c)

    # Build CAF lookup strictly from parsed CAF rows (never guess identity without CAF)
    caf_by_msisdn: dict[str, list[CAFRecord]] = defaultdict(list)
    for caf in all_cafs:
        if caf.msisdn:
            caf_by_msisdn[caf.msisdn].append(caf)

    # 1. Contact frequencies, durations, hourly & daily activity
    contact_stats: dict[str, dict[str, Any]] = {}
    hourly_counts = {h: {"count": 0, "dur": 0} for h in range(24)}
    daily_counts: dict[str, dict[str, Any]] = {}
    night_citations: list[SourceCitationItem] = []
    night_calls_total = 0

    imei_to_phones: dict[str, set[str]] = defaultdict(set)
    imei_citations: dict[str, list[SourceCitationItem]] = defaultdict(list)
    imsi_to_phones: dict[str, set[str]] = defaultdict(set)
    imsi_citations: dict[str, list[SourceCitationItem]] = defaultdict(list)
    phone_occurrences: dict[str, int] = defaultdict(int)
    phone_cits: dict[str, list[SourceCitationItem]] = defaultdict(list)
    phone_imeis: dict[str, set[str]] = defaultdict(set)

    def _ensure_contact(num: str) -> dict[str, Any]:
        if num not in contact_stats:
            contact_stats[num] = {
                "total": 0,
                "in": 0,
                "out": 0,
                "other": 0,
                "dur": 0,
                "night": 0,
                "first": None,
                "last": None,
                "citations": [],
            }
        return contact_stats[num]

    for rec in filtered_cdrs:
        cit, _ = cite_cdr(rec, file_map)
        dur = rec.duration_seconds or 0
        dt = rec.call_datetime
        if dt is not None and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        is_night = bool(dt is not None and _in_hour_window(dt.hour, start_hour, end_hour))

        if dt is not None:
            hourly_counts[dt.hour]["count"] += 1
            hourly_counts[dt.hour]["dur"] += dur
            dkey = dt.date().isoformat()
            dentry = daily_counts.setdefault(
                dkey, {"count": 0, "night": 0, "dur": 0}
            )
            dentry["count"] += 1
            dentry["dur"] += dur
            if is_night:
                dentry["night"] += 1

        if is_night:
            night_calls_total += 1
            if len(night_citations) < 20:
                night_citations.append(cit)

        if rec.calling_number:
            phone_occurrences[rec.calling_number] += 1
            if len(phone_cits[rec.calling_number]) < 5:
                phone_cits[rec.calling_number].append(cit)
            if rec.imei:
                phone_imeis[rec.calling_number].add(rec.imei)
            st = _ensure_contact(rec.calling_number)
            st["total"] += 1
            st["out"] += 1
            st["dur"] += dur
            if is_night:
                st["night"] += 1
            if dt:
                st["first"] = dt if st["first"] is None or dt < st["first"] else st["first"]
                st["last"] = dt if st["last"] is None or dt > st["last"] else st["last"]
            if len(st["citations"]) < 4:
                st["citations"].append(cit)

        if rec.called_number and rec.called_number != rec.calling_number:
            phone_occurrences[rec.called_number] += 1
            if len(phone_cits[rec.called_number]) < 5:
                phone_cits[rec.called_number].append(cit)
            st = _ensure_contact(rec.called_number)
            st["total"] += 1
            st["in"] += 1
            st["dur"] += dur
            if is_night:
                st["night"] += 1
            if dt:
                st["first"] = dt if st["first"] is None or dt < st["first"] else st["first"]
                st["last"] = dt if st["last"] is None or dt > st["last"] else st["last"]
            if len(st["citations"]) < 4:
                st["citations"].append(cit)

        if rec.imei:
            if rec.calling_number:
                imei_to_phones[rec.imei].add(rec.calling_number)
            if len(imei_citations[rec.imei]) < 4:
                imei_citations[rec.imei].append(cit)
        if rec.imsi:
            if rec.calling_number:
                imsi_to_phones[rec.imsi].add(rec.calling_number)
            if len(imsi_citations[rec.imsi]) < 4:
                imsi_citations[rec.imsi].append(cit)

    top_contacts: list[ContactFrequencyItem] = []
    for num, st in sorted(
        contact_stats.items(), key=lambda kv: (-kv[1]["total"], -kv[1]["dur"], kv[0])
    )[:15]:
        caf_matches = caf_by_msisdn.get(num, [])
        sub_name = next((c.subscriber_name for c in caf_matches if c.subscriber_name), None)
        cits = list(st["citations"])
        if caf_matches:
            caf_cit, _ = cite_caf(caf_matches[0], file_map)
            cits.append(caf_cit)
        top_contacts.append(
            ContactFrequencyItem(
                phone_number=num,
                subscriber_name=sub_name,
                identity_status="caf_linked" if caf_matches else "unverified",
                total_calls=st["total"],
                incoming_calls=st["in"],
                outgoing_calls=st["out"],
                other_calls=st["other"],
                total_duration_seconds=st["dur"],
                night_calls_count=st["night"],
                first_contact=st["first"],
                last_contact=st["last"],
                sample_citations=cits,
            )
        )

    hourly_activity = [
        HourlyActivityBucket(
            hour=h,
            call_count=hourly_counts[h]["count"],
            total_duration_seconds=hourly_counts[h]["dur"],
        )
        for h in range(24)
    ]

    daily_list = [daily_counts[d]["count"] for d in daily_counts]
    mean_daily = (sum(daily_list) / len(daily_list)) if daily_list else 0.0
    daily_activity = [
        DailyActivityBucket(
            date=d_str,
            call_count=vals["count"],
            night_call_count=vals["night"],
            total_duration_seconds=vals["dur"],
            is_spike=(vals["count"] >= 3 and vals["count"] >= mean_daily * 1.8),
        )
        for d_str, vals in sorted(daily_counts.items())
    ]

    # 2. IPDR identifiers & repeated IPs
    ip_occurrences: dict[str, int] = defaultdict(int)
    ip_cits: dict[str, list[SourceCitationItem]] = defaultdict(list)
    ip_subs: dict[str, set[str]] = defaultdict(set)
    for ip in all_ipdrs:
        icit, _ = cite_ipdr(ip, file_map)
        for addr in (ip.source_ip, ip.destination_ip, ip.public_ip):
            if addr:
                ip_occurrences[addr] += 1
                if len(ip_cits[addr]) < 4:
                    ip_cits[addr].append(icit)
                if ip.subscriber_id:
                    ip_subs[addr].add(ip.subscriber_id)

    # 3. Bank financial analysis + rapid credit-followed-by-debit + round amounts
    acct_stats: dict[str, dict[str, Any]] = {}
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    upi_count = 0
    correlations: list[CorrelationFindingItem] = []

    banks_sorted = sorted(
        all_banks,
        key=lambda b: b.transaction_date or datetime.min.replace(tzinfo=timezone.utc),
    )

    round_groups: dict[Decimal, list[BankTransaction]] = defaultdict(list)
    for b in banks_sorted:
        bcit, _ = cite_bank(b, file_map)
        acct = b.account_number or "UNSPECIFIED_ACCOUNT"
        ast = acct_stats.setdefault(
            acct,
            {"count": 0, "debit": Decimal("0.00"), "credit": Decimal("0.00"), "cits": []},
        )
        ast["count"] += 1
        if len(ast["cits"]) < 4:
            ast["cits"].append(bcit)

        if b.debit_amount is not None:
            total_debit += b.debit_amount
            ast["debit"] += b.debit_amount
            if b.debit_amount >= Decimal("500.00") and b.debit_amount % Decimal("100.00") == 0:
                round_groups[b.debit_amount].append(b)
        if b.credit_amount is not None:
            total_credit += b.credit_amount
            ast["credit"] += b.credit_amount
            if b.credit_amount >= Decimal("500.00") and b.credit_amount % Decimal("100.00") == 0:
                round_groups[b.credit_amount].append(b)
        if b.upi_reference or (b.payment_mode and "UPI" in b.payment_mode.upper()):
            upi_count += 1

    # Rapid credit -> debit within 120 minutes
    for i, cr in enumerate(banks_sorted):
        if cr.credit_amount is None or cr.credit_amount <= Decimal("0.00") or cr.transaction_date is None:
            continue
        for dr in banks_sorted[i + 1 :]:
            if dr.debit_amount is None or dr.transaction_date is None:
                continue
            delta_s = int((dr.transaction_date - cr.transaction_date).total_seconds())
            if delta_s < 0 or delta_s > 7200:
                continue
            if dr.debit_amount >= cr.credit_amount * Decimal("0.50"):
                cr_cit, _ = cite_bank(cr, file_map, classification="analytical_indicator")
                dr_cit, _ = cite_bank(dr, file_map, classification="analytical_indicator")
                correlations.append(
                    CorrelationFindingItem(
                        correlation_type="rapid_credit_debit",
                        classification="analytical_indicator",
                        title=f"Rapid credit ({cr.credit_amount} INR) followed by debit ({dr.debit_amount} INR)",
                        description=(
                            f"Credit of INR {cr.credit_amount} was followed {delta_s // 60} min later "
                            f"by debit of INR {dr.debit_amount}."
                        ),
                        time_delta_seconds=delta_s,
                        amount_inr=str(dr.debit_amount),
                        confidence_note="Financial indicator: rapid pass-through movement observed; verify counterparties via bank KYC.",
                        citations=[cr_cit, dr_cit],
                    )
                )
                break

    # Repeated round-amount transfers
    for amt, txns in round_groups.items():
        if len(txns) >= 2:
            cits = [cite_bank(t, file_map, classification="analytical_indicator")[0] for t in txns[:4]]
            correlations.append(
                CorrelationFindingItem(
                    correlation_type="repeated_round_transfer",
                    classification="analytical_indicator",
                    title=f"Repeated round-amount transactions of INR {amt} ({len(txns)}x)",
                    description=f"{len(txns)} transactions share exact round amount INR {amt}.",
                    amount_inr=str(amt),
                    confidence_note="Pattern indicator; review narrations and beneficiaries to determine legitimacy.",
                    citations=cits,
                )
            )

    # 4. Call-before-Bank correlation & CDR-IPDR temporal correlation
    win_seconds = max(60, correlation_window_minutes * 60)
    cdr_with_dt = [c for c in filtered_cdrs if c.call_datetime is not None]
    for cdr in cdr_with_dt[:500]:
        c_dt = cdr.call_datetime
        assert c_dt is not None
        if c_dt.tzinfo is None:
            c_dt = c_dt.replace(tzinfo=timezone.utc)

        for txn in banks_sorted[:300]:
            if txn.transaction_date is None:
                continue
            t_dt = txn.transaction_date
            if t_dt.tzinfo is None:
                t_dt = t_dt.replace(tzinfo=timezone.utc)
            delta_s = int((t_dt - c_dt).total_seconds())
            if 0 <= delta_s <= win_seconds:
                cdr_cit, _ = cite_cdr(cdr, file_map, classification="analytical_indicator")
                bank_cit, _ = cite_bank(txn, file_map, classification="analytical_indicator")
                amt_val = txn.debit_amount or txn.credit_amount or Decimal("0.00")
                correlations.append(
                    CorrelationFindingItem(
                        correlation_type="call_before_transaction",
                        classification="analytical_indicator",
                        title=f"Transaction INR {amt_val} occurred {delta_s // 60} min after call",
                        description=(
                            f"Call ({cdr.calling_number or '?'} -> {cdr.called_number or '?'}) "
                            f"preceded bank entry ({txn.narration or 'TXN'}) by {delta_s} seconds."
                        ),
                        time_delta_seconds=delta_s,
                        amount_inr=str(amt_val),
                        confidence_note="Temporal proximity indicator only; does not establish causation or identity without corroboration.",
                        citations=[cdr_cit, bank_cit],
                    )
                )
                if len(correlations) >= 35:
                    break

        for ipdr in all_ipdrs[:300]:
            if ipdr.session_start is None:
                continue
            i_dt = ipdr.session_start
            if i_dt.tzinfo is None:
                i_dt = i_dt.replace(tzinfo=timezone.utc)
            delta_s = abs(int((i_dt - c_dt).total_seconds()))
            sub_match = bool(
                ipdr.subscriber_id
                and normalize_phone_token(ipdr.subscriber_id) in {cdr.calling_number, cdr.called_number}
            )
            if delta_s <= win_seconds and (sub_match or len(all_ipdrs) <= 25):
                cdr_cit, _ = cite_cdr(cdr, file_map, classification="analytical_indicator")
                ip_cit, _ = cite_ipdr(ipdr, file_map, classification="analytical_indicator")
                correlations.append(
                    CorrelationFindingItem(
                        correlation_type="cdr_ipdr_temporal",
                        classification="analytical_indicator",
                        title=(
                            "Subscriber-matched CDR & IPDR overlap"
                            if sub_match
                            else "Temporal CDR & IPDR activity overlap"
                        ),
                        description=(
                            f"CDR call ({cdr.calling_number or '?'}) occurred within {delta_s}s of IPDR session "
                            f"({ipdr.source_ip or '?'} -> {ipdr.destination_ip or '?'})."
                        ),
                        time_delta_seconds=delta_s,
                        confidence_note=(
                            "Analytical correlation: verify CGNAT/public IP lease logs with ISP before attributing session."
                        ),
                        citations=[cdr_cit, ip_cit],
                    )
                )
                if len(correlations) >= 35:
                    break
        if len(correlations) >= 35:
            break

    # 5. Repeated identifiers (phones, IMEIs, IMSIs, IPs, accounts) with ambiguity warnings
    repeated_identifiers: list[DeviceOrIdentifierSummary] = []
    for num, count in sorted(phone_occurrences.items(), key=lambda x: -x[1])[:8]:
        if count >= 2 or num in caf_by_msisdn:
            repeated_identifiers.append(
                DeviceOrIdentifierSummary(
                    identifier_type="phone",
                    value=num,
                    occurrence_count=count,
                    associated_entities=[c.subscriber_name for c in caf_by_msisdn.get(num, []) if c.subscriber_name],
                    sample_citations=phone_cits[num][:3],
                )
            )
    for imei, phones in sorted(imei_to_phones.items(), key=lambda x: -len(imei_citations[x[0]]))[:8]:
        amb = (
            f"Multi-SIM/shared device alert: IMEI observed with {len(phones)} distinct numbers ({', '.join(sorted(phones)[:4])})."
            if len(phones) > 1
            else None
        )
        if len(imei_citations[imei]) >= 2 or amb:
            repeated_identifiers.append(
                DeviceOrIdentifierSummary(
                    identifier_type="imei",
                    value=imei,
                    occurrence_count=len(imei_citations[imei]),
                    associated_entities=sorted(phones)[:6],
                    ambiguity_warning=amb,
                    sample_citations=imei_citations[imei][:3],
                )
            )
    for imsi, phones in sorted(imsi_to_phones.items(), key=lambda x: -len(imsi_citations[x[0]]))[:5]:
        if len(imsi_citations[imsi]) >= 2:
            repeated_identifiers.append(
                DeviceOrIdentifierSummary(
                    identifier_type="imsi",
                    value=imsi,
                    occurrence_count=len(imsi_citations[imsi]),
                    associated_entities=sorted(phones)[:5],
                    sample_citations=imsi_citations[imsi][:3],
                )
            )
    for ip_val, count in sorted(ip_occurrences.items(), key=lambda x: -x[1])[:8]:
        if count >= 2:
            repeated_identifiers.append(
                DeviceOrIdentifierSummary(
                    identifier_type="ip_address",
                    value=ip_val,
                    occurrence_count=count,
                    associated_entities=sorted(ip_subs.get(ip_val, set()))[:5],
                    ambiguity_warning="Public/NAT IPs can be shared across subscribers under CGNAT; corroborate with port & ISP session timestamps.",
                    sample_citations=ip_cits[ip_val][:3],
                )
            )
    for acct, ast in sorted(acct_stats.items(), key=lambda x: -x[1]["count"])[:5]:
        if acct != "UNSPECIFIED_ACCOUNT":
            repeated_identifiers.append(
                DeviceOrIdentifierSummary(
                    identifier_type="bank_account",
                    value=acct,
                    occurrence_count=ast["count"],
                    sample_citations=ast["cits"][:3],
                )
            )

    # 6. Subject / Contact Profiles
    subject_profiles: list[SubjectProfileItem] = []
    for top in top_contacts[:5]:
        caf_list = caf_by_msisdn.get(top.phone_number, [])
        names = sorted({c.subscriber_name for c in caf_list if c.subscriber_name})
        imeis = sorted(
            phone_imeis.get(top.phone_number, set())
            | {c.imei_at_activation for c in caf_list if c.imei_at_activation}
        )
        subject_profiles.append(
            SubjectProfileItem(
                identifier=top.phone_number,
                identifier_type="phone",
                linked_names=names,
                identity_verified=bool(caf_list),
                identity_note=(
                    f"Linked to CAF subscriber record(s): {', '.join(names)}."
                    if caf_list
                    else "Owner identity unverified (no CAF record matched for this number)."
                ),
                linked_imeis=imeis,
                total_calls=top.total_calls,
                citations=top.sample_citations[:4],
            )
        )
    for acct, ast in acct_stats.items():
        if acct == "UNSPECIFIED_ACCOUNT" and ast["count"] == 0:
            continue
        subject_profiles.append(
            SubjectProfileItem(
                identifier=acct,
                identifier_type="bank_account",
                identity_verified=False,
                identity_note="Bank account observed in parsed statement; confirm beneficial ownership via Bank KYC letter.",
                linked_accounts=[acct],
                total_bank_debits_inr=f"{ast['debit']:.2f}",
                total_bank_credits_inr=f"{ast['credit']:.2f}",
                citations=ast["cits"][:3],
            )
        )

    if record_audit:
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="INTELLIGENCE_OVERVIEW_COMPUTED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="success",
            details={
                "cdr_count": len(all_cdrs),
                "ipdr_count": len(all_ipdrs),
                "caf_count": len(all_cafs),
                "bank_count": len(all_banks),
                "correlations_found": len(correlations),
            },
        )
        db.commit()

    return IntelligenceOverviewResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        analysis_scope_note=(
            f"Deterministic analysis over parsed evidence strictly belonging to case {case.crime_number}. "
            "Analytical correlations are investigative indicators, never proof of guilt."
        ),
        completeness=completeness,
        window_filter={
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "start_hour": start_hour,
            "end_hour": end_hour,
            "correlation_window_minutes": correlation_window_minutes,
        },
        subject_profiles=subject_profiles,
        top_contacts=top_contacts,
        hourly_activity=hourly_activity,
        daily_activity=daily_activity,
        night_window_calls_count=night_calls_total,
        night_window_citations=night_citations,
        repeated_identifiers=repeated_identifiers,
        correlations=correlations,
        financial_summary={
            "transaction_count": len(all_banks),
            "total_debits_inr": f"{total_debit:.2f}",
            "total_credits_inr": f"{total_credit:.2f}",
            "upi_transaction_count": upi_count,
        },
    )
