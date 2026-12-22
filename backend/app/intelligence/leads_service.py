"""Evidence-backed Investigation Leads Engine (FR-8, FR-9).

Produces structured investigative leads strictly from real parsed case records:
Finding -> Why it matters -> Supporting records -> Source references ->
Confidence/limitations -> Suggested next action -> Officer review status.

Zero fabricated leads. Every lead links directly to InvestigationFindingVerification
so officers can verify or reject findings with an auditable trail.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.ai.investigation_tools import execute_investigation_tool
from app.intelligence.analysis_service import compute_case_intelligence_overview
from app.intelligence.verification_service import list_finding_verifications
from app.models.user import User
from app.schemas.intelligence import (
    InvestigationLeadItem,
    InvestigationLeadsResponse,
    SourceCitationItem,
)
from app.services.case_service import _get_isolated_case
from app.services.cross_case_service import identify_cross_case_common_data

LEADS_DISCLAIMER = (
    "Investigation leads are evidence-backed analytical indicators generated strictly from "
    "processed case records. They are never proof of guilt and require officer verification "
    "against original source evidence."
)


def build_investigation_leads(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
) -> InvestigationLeadsResponse:
    """Compute prioritized, verifiable investigation leads for an isolated case."""
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    overview = compute_case_intelligence_overview(
        db,
        case_id=case.id,
        officer=officer,
        record_audit=False,
    )
    verifications = list_finding_verifications(db, case_id=case.id, officer=officer)
    ver_map = {v.target_key: v for v in verifications}

    leads: list[InvestigationLeadItem] = []

    def _add_lead(
        *,
        lead_id: str,
        target_key: str,
        lead_type: str,
        severity: str,
        finding: str,
        why_it_matters: str,
        supporting_records: list[str],
        source_references: list[SourceCitationItem],
        confidence_and_limitations: str,
        suggested_next_action: str,
    ) -> None:
        ver = ver_map.get(target_key)
        leads.append(
            InvestigationLeadItem(
                lead_id=lead_id,
                target_key=target_key,
                lead_type=lead_type,  # type: ignore[arg-type]
                severity=severity,  # type: ignore[arg-type]
                finding=finding,
                why_it_matters=why_it_matters,
                supporting_records=supporting_records,
                source_references=source_references,
                confidence_and_limitations=confidence_and_limitations,
                suggested_next_action=suggested_next_action,
                verification_status=(ver.status if ver else "pending"),  # type: ignore[arg-type]
                verification_notes=(ver.notes if ver else None),
                verified_by_name=(ver.verified_by_name if ver else None),
            )
        )

    # 1. Cross-case shared identifiers (high priority)
    cross_res = identify_cross_case_common_data(db, case_id=case.id, officer=officer)
    for idx, m in enumerate(cross_res.matches[:5]):
        refs = [
            f"[{s.source_type.upper()}] {s.source_reference}"
            for s in (m.current_case_sources or [])[:3]
        ]
        _add_lead(
            lead_id=f"lead-xcase-{idx+1}",
            target_key=f"lead:xcase:{m.indicator_type}:{m.normalized_value}:{m.matched_case_id}",
            lead_type="cross_case_match",
            severity="high",
            finding=f"Shared {m.indicator_type.upper()} {m.normalized_value} linked to case {m.matched_crime_number}",
            why_it_matters=(
                f"The same identifier appears in another authorized investigation ({m.matched_case_title}), "
                "suggesting possible operational linkage worth verifying."
            ),
            supporting_records=refs or [f"Matched case: {m.matched_crime_number}"],
            source_references=[],
            confidence_and_limitations=(
                m.ambiguity_warning
                or "Deterministic normalized match across authorized cases; verify primary records in both cases."
            ),
            suggested_next_action=(
                f"Coordinate with the docket records for {m.matched_crime_number} and verify CAF/bank KYC "
                f"for {m.normalized_value}."
            ),
        )

    # 2. Correlation leads (call before transaction, rapid credit/debit, round transfers, CDR/IPDR)
    for idx, corr in enumerate(overview.correlations[:10]):
        sev = (
            "high"
            if corr.correlation_type in {"call_before_transaction", "rapid_credit_debit"}
            else "medium"
        )
        action = {
            "call_before_transaction": "Verify bank beneficiary account and narration for the linked transaction and obtain CAF/KYC for the caller.",
            "rapid_credit_debit": "Issue a bank freeze/layer-trail request for the immediate outbound transfer destination account.",
            "repeated_round_transfer": "Review counterparty patterns and request statement details for repeated round-sum transfers.",
            "cdr_ipdr_temporal": "Request exact CGNAT port-level subscriber logs from the ISP for the matching timestamp window.",
        }.get(corr.correlation_type, "Verify underlying source records before taking formal action.")
        _add_lead(
            lead_id=f"lead-corr-{idx+1}",
            target_key=f"correlation:{corr.correlation_type}:{idx}",
            lead_type=(
                corr.correlation_type
                if corr.correlation_type in {
                    "call_before_transaction",
                    "rapid_credit_debit",
                    "repeated_round_transfer",
                }
                else "shared_identifier"
            ),
            severity=sev,
            finding=corr.title,
            why_it_matters=corr.description,
            supporting_records=[f"{c.raw_reference}: {c.excerpt}" for c in corr.citations[:4]],
            source_references=corr.citations[:4],
            confidence_and_limitations=corr.confidence_note,
            suggested_next_action=action,
        )

    # 3. Frequent contact lead
    if overview.top_contacts:
        top = overview.top_contacts[0]
        _add_lead(
            lead_id="lead-freq-1",
            target_key=f"lead:frequent_contact:{top.phone_number}",
            lead_type="frequent_contact",
            severity="medium" if top.identity_status == "caf_linked" else "high",
            finding=(
                f"Highest-volume contact: {top.phone_number} ({top.total_calls} calls, "
                f"{top.total_duration_seconds}s)"
            ),
            why_it_matters=(
                f"Identity status: {'CAF linked to ' + top.subscriber_name if top.subscriber_name else 'UNVERIFIED'}. "
                f"Includes {top.night_calls_count} night-window call(s)."
            ),
            supporting_records=[f"{c.raw_reference}: {c.excerpt}" for c in top.sample_citations[:3]],
            source_references=top.sample_citations[:3],
            confidence_and_limitations=(
                "High call frequency alone is not suspicious; correlate with complaint timeline and KYC records."
            ),
            suggested_next_action=(
                f"Generate a CAF/KYC requisition letter for {top.phone_number} in Document Centre."
                if top.identity_status == "unverified"
                else f"Cross-check {top.subscriber_name} ({top.phone_number}) against bank beneficiaries and IPDR sessions."
            ),
        )

    # 4. Night-time activity lead
    if overview.night_window_calls_count > 0:
        _add_lead(
            lead_id="lead-night-1",
            target_key=f"lead:night_calls:{case.id}",
            lead_type="night_communication",
            severity="medium",
            finding=f"{overview.night_window_calls_count} call(s) recorded between 22:00 and 05:59 UTC",
            why_it_matters="Late-night communication bursts may align with account-takeover or unauthorized transfer windows.",
            supporting_records=[f"{c.raw_reference}: {c.excerpt}" for c in overview.night_window_citations[:3]],
            source_references=overview.night_window_citations[:3],
            confidence_and_limitations="Timestamps reflect parsed CDR timezone (UTC); confirm local IST alignment against bank records.",
            suggested_next_action="Inspect tower/cell locations and compare exact minutes with the Case Timeline.",
        )

    # 5. Shared IMEI / IMSI / IP ambiguity leads
    for idx, ident in enumerate(overview.repeated_identifiers[:6]):
        if not ident.ambiguity_warning:
            continue
        _add_lead(
            lead_id=f"lead-ident-{idx+1}",
            target_key=f"lead:shared_id:{ident.identifier_type}:{ident.value}",
            lead_type="shared_identifier",
            severity="high" if ident.identifier_type == "imei" else "medium",
            finding=f"Shared {ident.identifier_type.upper()}: {ident.value} ({ident.occurrence_count} occurrences)",
            why_it_matters=ident.ambiguity_warning,
            supporting_records=[f"{c.raw_reference}: {c.excerpt}" for c in ident.sample_citations[:3]],
            source_references=ident.sample_citations[:3],
            confidence_and_limitations="Shared devices or CGNAT IPs cannot uniquely attribute conduct to a single individual.",
            suggested_next_action=(
                f"Request multi-SIM history and handset seizure check for IMEI {ident.value}."
                if ident.identifier_type == "imei"
                else f"Request NAT port-binding attribution from ISP for IP {ident.value}."
            ),
        )

    # 6. Call-forwarding / relay indicator lead
    cf_res = execute_investigation_tool(
        db,
        case_id=case.id,
        officer=officer,
        tool_name="detect_call_forwarding_indicators",
        record_audit=False,
    )
    if cf_res.status == "ok":
        _add_lead(
            lead_id="lead-cf-1",
            target_key=f"lead:call_forwarding:{case.id}",
            lead_type="call_forwarding_indicator",
            severity="medium",
            finding=cf_res.summary,
            why_it_matters="Call forwarding or rapid A→B→C relay patterns can obscure the originating caller or redirect OTP calls.",
            supporting_records=[f"{c.raw_reference}: {c.excerpt}" for c in cf_res.citations[:3]],
            source_references=cf_res.citations[:3],
            confidence_and_limitations=cf_res.warnings[0] if cf_res.warnings else "Indirect relay indicator only.",
            suggested_next_action="Request call-forwarding/diversion flags directly from the telecom operator.",
        )

    # 7. Daily activity spike lead
    spikes = [d for d in overview.daily_activity if d.is_spike]
    for idx, sp in enumerate(spikes[:2]):
        _add_lead(
            lead_id=f"lead-spike-{idx+1}",
            target_key=f"lead:activity_spike:{sp.date}",
            lead_type="activity_spike",
            severity="medium",
            finding=f"Call-volume spike on {sp.date}: {sp.call_count} call(s) ({sp.night_call_count} night-window)",
            why_it_matters="Burst activity concentrated on a single date may mark key operational coordination.",
            supporting_records=[f"Date {sp.date}: {sp.total_duration_seconds}s total duration"],
            source_references=[],
            confidence_and_limitations="Statistical threshold (>= 3 calls and >= 1.8x daily mean); review exact records on timeline.",
            suggested_next_action=f"Filter Case Timeline to {sp.date} and compare CDR calls with bank/IPDR events.",
        )

    # 8. Evidence gap leads
    for idx, gap in enumerate(overview.completeness.missing_sources[:4]):
        _add_lead(
            lead_id=f"lead-gap-{idx+1}",
            target_key=f"lead:evidence_gap:{gap}",
            lead_type="evidence_gap",
            severity="low",
            finding=f"Missing evidence category: {gap}",
            why_it_matters="Without this evidence source, relevant links or attribution facts may remain invisible.",
            supporting_records=[f"Case {case.crime_number} currently has 0 parsed records for {gap}."],
            source_references=[],
            confidence_and_limitations="Reflects currently ingested and confirmed files only.",
            suggested_next_action=f"Prepare an official requisition draft for {gap} in Document Centre or upload verified files.",
        )

    sev_rank = {"high": 0, "medium": 1, "low": 2}
    leads.sort(key=lambda l: (sev_rank.get(l.severity, 3), 0 if l.verification_status == "pending" else 1))

    high_count = sum(1 for l in leads if l.severity == "high")
    pending_count = sum(1 for l in leads if l.verification_status == "pending")
    verified_count = sum(1 for l in leads if l.verification_status == "verified")
    rejected_count = sum(1 for l in leads if l.verification_status == "rejected")

    return InvestigationLeadsResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        total_leads=len(leads),
        high_priority_count=high_count,
        pending_review_count=pending_count,
        verified_count=verified_count,
        rejected_count=rejected_count,
        disclaimer=LEADS_DISCLAIMER,
        leads=leads,
    )
