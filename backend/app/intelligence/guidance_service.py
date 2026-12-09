"""Evidence-backed investigation summary and non-conclusory guidance generator (FR-9)."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.intelligence.analysis_service import compute_case_intelligence_overview
from app.models.user import User
from app.schemas.intelligence import (
    GuidanceFindingItem,
    InvestigationGuidanceResponse,
)
from app.services.case_service import _get_isolated_case


def generate_investigation_guidance(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
) -> InvestigationGuidanceResponse:
    """
    Produce an evidence-backed case summary, highlight missing data gaps, and suggest
    non-conclusory investigative follow-up steps and bilingual prompts.
    """
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    overview = compute_case_intelligence_overview(
        db,
        case_id=case.id,
        officer=officer,
        record_audit=False,
    )
    comp = overview.completeness

    findings: list[GuidanceFindingItem] = []
    next_steps: list[str] = []

    if overview.top_contacts:
        top = overview.top_contacts[0]
        findings.append(
            GuidanceFindingItem(
                category="direct_evidence",
                title=f"Highest CDR communication volume: {top.phone_number} ({top.total_calls} calls)",
                detail=(
                    f"Number {top.phone_number} appears in {top.total_calls} parsed CDR record(s) "
                    f"(total duration {top.total_duration_seconds}s, night-window calls {top.night_calls_count}). "
                    + (
                        f"Linked via CAF to '{top.subscriber_name}'."
                        if top.subscriber_name
                        else "Owner identity is currently unverified."
                    )
                ),
                citations=top.sample_citations[:3],
            )
        )
        if top.identity_status == "unverified":
            next_steps.append(
                f"Issue CAF / KYC requisition to the telecom operator for frequent contact {top.phone_number} "
                f"(triggered by {top.sample_citations[0].raw_reference if top.sample_citations else 'CDR frequency'})."
            )

    if overview.night_window_calls_count > 0:
        findings.append(
            GuidanceFindingItem(
                category="analytical_indicator",
                title=f"Night-window activity detected ({overview.night_window_calls_count} calls between 22:00 and 05:00)",
                detail=(
                    f"{overview.night_window_calls_count} call record(s) fall within the late-night time window. "
                    "Review tower locations and subscriber alignment before drawing operational conclusions."
                ),
                citations=overview.night_window_citations[:3],
            )
        )

    for corr in overview.correlations[:3]:
        findings.append(
            GuidanceFindingItem(
                category="analytical_indicator",
                title=corr.title,
                detail=f"{corr.description} ({corr.confidence_note})",
                citations=corr.citations[:3],
            )
        )

    for ident in overview.repeated_identifiers:
        if ident.ambiguity_warning:
            findings.append(
                GuidanceFindingItem(
                    category="analytical_indicator",
                    title=f"Ambiguity / shared {ident.identifier_type.upper()}: {ident.value}",
                    detail=ident.ambiguity_warning,
                    citations=ident.sample_citations[:3],
                )
            )
            if ident.identifier_type == "imei":
                next_steps.append(
                    f"Obtain device seizure verification or multi-SIM CDR history for shared IMEI {ident.value}."
                )
            elif ident.identifier_type == "ip_address":
                next_steps.append(
                    f"Request CGNAT port-level subscriber attribution logs from ISP for IP {ident.value}."
                )

    for gap in comp.missing_sources:
        findings.append(
            GuidanceFindingItem(
                category="data_gap",
                title=f"Missing evidence category: {gap}",
                detail=f"No parsed {gap} records exist in case {case.crime_number}.",
                citations=[],
            )
        )

    if comp.cdr_count > 0 and comp.bank_count == 0:
        next_steps.append(
            "Collect and verify bank statements / UPI transaction logs to test financial timing against parsed CDR activity."
        )
    if comp.ipdr_count == 0 and (comp.cdr_count > 0 or comp.bank_count > 0):
        next_steps.append(
            "Request IPDR / CGNAT session logs if online portals, phishing links, or banking logins are part of the complaint."
        )
    if not next_steps and not findings:
        next_steps.append(
            "Assign the case evidence folder, scan files read-only, confirm classifications, and run structured parsing before requesting guidance."
        )

    total_records = (
        comp.cdr_count
        + comp.ipdr_count
        + comp.caf_count
        + comp.bank_count
        + comp.document_extract_count
    )
    if total_records == 0:
        exec_summary = (
            f"Case {case.crime_number} currently has zero parsed evidence records. "
            "No analytical conclusions can be drawn until evidence files are scanned and confirmed for parsing."
        )
    else:
        exec_summary = (
            f"Case {case.crime_number} holds {total_records} parsed evidence record(s) across "
            f"CDR ({comp.cdr_count}), IPDR ({comp.ipdr_count}), CAF ({comp.caf_count}), "
            f"Bank ({comp.bank_count}), and Document Extracts ({comp.document_extract_count}). "
            f"Identified {len(overview.correlations)} analytical correlation indicator(s) and "
            f"{len(comp.missing_sources)} missing evidence source category(ies)."
        )

    suggested_questions = [
        {
            "language": "en",
            "question": "Show calls made between 10 PM and 5 AM.",
        },
        {
            "language": "ta",
            "question": "இந்த வழக்கில் அதிகமாக call செய்த நம்பர்கள் யாவை?",
        },
        {
            "language": "en",
            "question": "Find transactions occurring shortly after calls.",
        },
        {
            "language": "mixed",
            "question": "இந்த case-ல் என்ன information missing ஆக உள்ளது?",
        },
    ]

    return InvestigationGuidanceResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        executive_summary=exec_summary,
        disclaimer=(
            "Investigation-support summary only: analytical correlations and frequency counts are investigative indicators, "
            "never proof of guilt. Verify all findings against original source records."
        ),
        key_findings=findings,
        missing_information=comp.missing_sources + comp.warnings,
        next_steps=next_steps,
        suggested_questions=suggested_questions,
    )
