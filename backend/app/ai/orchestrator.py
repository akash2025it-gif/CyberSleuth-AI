"""Intelligent multi-tool investigation planner and orchestrator (EN / Tamil / Tanglish).

Security & grounding invariants:
- Only selects from the 21 approved read-only/preview tools in `TOOL_REGISTRY`.
- Never executes unrestricted SQL, accesses arbitrary filesystem paths, or sends external data.
- Deduplicates tool calls, validates arguments, and surfaces empty/error tool results honestly.
- Preserves exact file names, row/page references, and officer-review disclaimers.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.ai.investigation_tools import execute_investigation_tool
from app.models.case_memory import CaseConversationMessage
from app.models.user import User
from app.schemas.intelligence import (
    SourceCitationItem,
    ToolExecutionResponse,
    ToolExecutionTrace,
)


@dataclass(frozen=True)
class PlannedToolCall:
    tool_name: str
    params: dict[str, Any] = field(default_factory=dict)
    reason: str = ""


@dataclass
class InvestigationPlan:
    intent_label: str
    calls: list[PlannedToolCall]
    is_conversation_recap: bool = False
    is_contradiction_check: bool = False
    is_followup_from_night: bool = False


def _has_any(q_lower: str, q_raw: str, keywords: tuple[str, ...]) -> bool:
    return any(kw in q_lower or kw in q_raw for kw in keywords)


def plan_investigation_tools(
    *,
    question: str,
    target_phones: list[str],
    target_ips: list[str],
    start_hour: int = 22,
    end_hour: int = 5,
    recent_messages: list[CaseConversationMessage] | None = None,
) -> InvestigationPlan:
    """
    Interpret unrestricted natural-language questions (EN / Tamil / Tanglish) into a
    deduplicated, ordered plan of approved backend investigation tools.
    """
    q_raw = question.strip()
    q_low = q_raw.lower()
    calls: list[PlannedToolCall] = []
    seen_keys: set[tuple[str, str]] = set()

    def _add(tool_name: str, params: dict[str, Any] | None = None, reason: str = "") -> None:
        p = {k: v for k, v in (params or {}).items() if v is not None}
        key = (tool_name, repr(sorted(p.items())))
        if key not in seen_keys:
            seen_keys.add(key)
            calls.append(PlannedToolCall(tool_name=tool_name, params=p, reason=reason))

    primary_phone = target_phones[0] if target_phones else None

    # 1. Conversation recap ("summarise everything discussed so far", "what did we discuss", etc.)
    is_recap = _has_any(
        q_low,
        q_raw,
        (
            "discussed so far", "so far", "recap", "previous conversation", "our chat",
            "everything discussed", "what did we find", "இதுவரை பேசிய", "இதுவரை பார்த்த",
            "ithuvarai",
        ),
    )
    if is_recap:
        _add("generate_case_summary", reason="Ground conversation recap with current case totals")
        return InvestigationPlan(
            intent_label="conversation_recap",
            calls=calls,
            is_conversation_recap=True,
        )

    # 2. Complete / full investigation explanation (multi-tool comprehensive briefing)
    is_complete_brief = _has_any(
        q_low,
        q_raw,
        (
            "complete investigation", "explain this investigation", "full investigation",
            "entire case", "full briefing", "full overview", "all findings",
            "explain everything", "complete analysis", "முழு வழக்கு", "முழு வழக்க", "முழுமையான",
            "muzhuvathum",
        ),
    )
    if is_complete_brief:
        _add("generate_case_summary", reason="Executive case overview")
        _add("find_frequent_contacts", reason="Identify primary communicating numbers")
        _add("find_night_activity", {"start_hour": 22, "end_hour": 5}, reason="Check late-night calls")
        _add("correlate_calls_and_transactions", {"window_minutes": 30}, reason="Check call-to-bank links")
        _add("find_shared_identifiers_across_cases", reason="Check cross-case identifier overlap")
        _add("identify_evidence_gaps", reason="Identify missing evidence categories")
        _add("recommend_investigation_steps", reason="Provide prioritized next investigative steps")
        return InvestigationPlan(intent_label="complete_investigation", calls=calls)

    # 3. Document drafting previews (never auto-sent or saved without confirmation)
    if _has_any(q_low, q_raw, ("draft", "letter", "email", "கடிதம்", "மின்னஞ்சல்", "report preview", "prepare report")):
        if _has_any(q_low, q_raw, ("telecom", "operator", "cdr request", "tsp", "தொலைத்தொடர்பு")):
            _add("draft_telecom_request_letter", reason="Prepare telecom operator request letter preview")
        elif _has_any(q_low, q_raw, ("bank request", "bank letter", "nodal", "வங்கி கடிதம்")):
            _add("draft_bank_request_letter", reason="Prepare bank request letter preview")
        elif _has_any(q_low, q_raw, ("email", "mail", "மின்னஞ்சல்")):
            _add("draft_email", reason="Prepare offline plain-text email draft preview")
        else:
            _add("draft_investigation_report", reason="Prepare investigation report preview")
        return InvestigationPlan(intent_label="document_draft", calls=calls)

    # 4. Contradictions / conflicts / inconsistencies check
    is_contradiction = _has_any(
        q_low,
        q_raw,
        (
            "contradict", "inconsisten", "conflict", "mismatch", "discrepanc", "ambigu",
            "multi-sim", "multiple sim", "முரண்பாடு", "மாறுபாடு", "muranpaadu",
        ),
    )
    if is_contradiction:
        _add("find_shared_identifiers_across_cases", reason="Check cross-case conflicting records")
        _add("correlate_ipdr_sessions", {"window_minutes": 30}, reason="Check repeated/conflicting IP sessions")
        _add("identify_evidence_gaps", reason="Check completeness and parsing warnings")
        if primary_phone:
            _add("profile_number", {"phone_number": primary_phone}, reason="Check subscriber/IMEI consistency")
        return InvestigationPlan(
            intent_label="contradiction_analysis",
            calls=calls,
            is_contradiction_check=True,
        )

    # 4b. Explicit keyword/mention searches must route to sanitized token retrieval, not multi-tool plans.
    is_explicit_keyword_search = _has_any(
        q_low,
        q_raw,
        ("mentioning", "search records", "search bank records", "search cdr records"),
    )
    if is_explicit_keyword_search:
        return InvestigationPlan(intent_label="source_retrieval", calls=[])

    # 5. Detect multi-turn follow-up referencing prior night-activity turn
    prev_was_night = False
    if recent_messages:
        last_turns = recent_messages[-4:]
        prev_was_night = any(
            _has_any(
                (m.content or "").lower(),
                m.content or "",
                ("night", "22:00", "05:59", "10 pm", "5 am", "இரவு", "rathiri"),
            )
            for m in last_turns
        )

    # Individual intent signals (can combine for multi-tool execution!)
    wants_unusual_calls = _has_any(
        q_low,
        q_raw,
        (
            "unusual call", "abnormal call", "suspicious call", "call pattern",
            "activity spike", "burst", "spike", "forwarding", "divert", "relay",
            "call time", "hourly", "வழக்கத்திற்கு மாறான", "சந்தேகத்திற்குரிய அழைப்பு",
        ),
    )
    wants_night = _has_any(
        q_low,
        q_raw,
        ("night", "late night", "midnight", "10 pm", "5 am", "இரவு", "நள்ளிரவு", "rathiri", "iravu"),
    ) or (
        _has_any(q_low, q_raw, ("between", "நேர", "pm", "am"))
        and _has_any(q_low, q_raw, ("call", "cdr", "activity", "கால்", "அழைப்பு", "நம்பர்"))
    )
    wants_frequent = _has_any(
        q_low,
        q_raw,
        (
            "top contact", "frequent", "most call", "most frequent", "who called",
            "most contacted", "important contact", "appears most", "repeated number",
            "அதிகமாக", "அடிக்கடி", "தொடர் அழைப்பு", "நம்பர்கள்",
            "athigam", "thodarbu", "yar call",
        ),
    )
    wants_suspicious_bank = _has_any(
        q_low,
        q_raw,
        (
            "suspicious bank", "suspicious transaction", "financial anomal", "money trail",
            "rapid", "pass-through", "round amount", "round transfer", "repeated amount",
            "சந்தேகத்திற்குரிய பரிவர்த்தனை", "வேகமாக",
        ),
    )
    wants_txn = wants_suspicious_bank or _has_any(
        q_low,
        q_raw,
        (
            "transaction", "bank", "upi", "debit", "credit", "after call", "financial",
            "transfer", "money", "amount", "பண", "வங்கி", "பரிவர்த்தனை", "வரவு", "பற்று",
            "panam", "vangi",
        ),
    )
    wants_ipdr = _has_any(q_low, q_raw, ("ipdr", "ip session", "public ip", "nat", "session")) or bool(target_ips)
    wants_cross_case = _has_any(
        q_low,
        q_raw,
        ("other case", "across case", "cross-case", "cross case", "common number", "shared identifier", "பிற வழக்கு", "pira vazhakku"),
    )
    wants_links = _has_any(
        q_low,
        q_raw,
        ("link", "connect", "relate", "relationship", "imei", "imsi", "தொடர்பு", "இணைப்பு", "inaippu"),
    )
    wants_caf = _has_any(
        q_low,
        q_raw,
        ("caf", "subscriber", "owner", "kyc", "who owns", "whose number", "உரிமையாளர்", "சந்தாதாரர்"),
    )
    wants_timeline = _has_any(
        q_low,
        q_raw,
        ("timeline", "chronolog", "sequence of events", "order of events", "காலவரிசை", "varisai"),
    )
    wants_gaps = _has_any(
        q_low,
        q_raw,
        (
            "missing", "gap", "what evidence", "needed", "incomplete",
            "ஆதாரங்கள் தேவை", "என்ன தேவை", "தேவை", "குறை", "aadharam", "thevai", "kurai",
        ),
    )
    wants_next_steps = _has_any(
        q_low,
        q_raw,
        (
            "what next", "next step", "next action", "investigate next", "recommend",
            "what should", "what else", "action plan", "அடுத்த", "பரிந்துரை",
            "adutha", "adutha enna",
        ),
    ) or q_low.strip("?!. ") == "next"
    wants_summary = _has_any(q_low, q_raw, ("summarize", "summarise", "summary", "overview", "சுருக்கம்", "surukkam"))
    wants_profile = _has_any(q_low, q_raw, ("profile", "about this number", "about number", "detail")) or (
        bool(primary_phone) and not (wants_night or wants_txn or wants_gaps or wants_next_steps)
    )

    if wants_unusual_calls:
        _add("analyze_call_time_patterns", reason="Analyze 24-hour call time distribution")
        _add("find_night_activity", {"start_hour": start_hour, "end_hour": end_hour, "phone_number": primary_phone}, reason="Check late-night calls")
        _add("detect_activity_spikes", reason="Detect abnormal call-volume spikes")
        _add("detect_call_forwarding_indicators", reason="Check potential relay/forwarding indicators")

    if wants_night:
        _add("find_night_activity", {"start_hour": start_hour, "end_hour": end_hour, "phone_number": primary_phone}, reason="Identify calls in requested time window")

    if wants_frequent:
        _add("find_frequent_contacts", {"limit": 10}, reason="Rank most frequently contacted numbers")

    if wants_suspicious_bank:
        _add("correlate_calls_and_transactions", {"window_minutes": 30}, reason="Correlate calls occurring shortly before transactions")
        _add("analyze_rapid_credit_debit_sequences", {"window_minutes": 60}, reason="Detect rapid pass-through credit→debit sequences")
        _add("analyze_round_amount_transfers", reason="Detect repeated round-amount transfers")
    elif wants_txn:
        _add("correlate_calls_and_transactions", {"window_minutes": 30}, reason="Correlate calls with bank transactions")
        if _has_any(q_low, q_raw, ("rapid", "credit", "debit", "pass-through")):
            _add("analyze_rapid_credit_debit_sequences", {"window_minutes": 60})
        if _has_any(q_low, q_raw, ("round", "repeated")):
            _add("analyze_round_amount_transfers")

    if wants_ipdr:
        _add("correlate_ipdr_sessions", {"window_minutes": 30}, reason="Correlate IPDR sessions with CDR activity")

    if wants_cross_case:
        _add("find_shared_identifiers_across_cases", reason="Identify shared numbers, IMEIs, IPs, or accounts across officer cases")

    if wants_links and not (wants_cross_case or wants_ipdr):
        _add("correlate_ipdr_sessions", {"window_minutes": 30}, reason="Check IPDR/IP correlations")
        _add("find_shared_identifiers_across_cases", reason="Check shared identifiers across cases")

    if wants_caf:
        _add("get_subscriber_details", {"phone_number": primary_phone}, reason="Retrieve CAF subscriber ownership records")

    if wants_profile and primary_phone:
        _add("profile_number", {"phone_number": primary_phone}, reason="Build complete profile for target phone number")

    if wants_timeline:
        _add("build_unified_evidence_timeline", {"sort_order": "asc", "limit": 20}, reason="Assemble chronological evidence timeline")

    if wants_gaps:
        _add("identify_evidence_gaps", reason="Identify missing evidence categories and warnings")

    if wants_next_steps:
        _add("recommend_investigation_steps", reason="Recommend evidence-backed next investigation steps")

    if wants_summary and not calls:
        _add("generate_case_summary", reason="Generate executive case summary")

    intent_label = (
        "multi_tool_investigation"
        if len(calls) >= 2
        else (calls[0].tool_name if calls else "source_retrieval")
    )
    return InvestigationPlan(
        intent_label=intent_label,
        calls=calls,
        is_followup_from_night=bool(prev_was_night and wants_frequent and not wants_night),
    )


def execute_investigation_plan(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    plan: InvestigationPlan,
) -> tuple[list[ToolExecutionResponse], list[ToolExecutionTrace], list[SourceCitationItem]]:
    """Execute planned approved tools sequentially within strict case isolation."""
    responses: list[ToolExecutionResponse] = []
    traces: list[ToolExecutionTrace] = []
    citations: list[SourceCitationItem] = []
    seen_cits: set[str] = set()

    for call in plan.calls:
        res = execute_investigation_tool(
            db,
            case_id=case_id,
            officer=officer,
            tool_name=call.tool_name,
            params=call.params,
            record_audit=False,
        )
        responses.append(res)
        traces.append(
            ToolExecutionTrace(
                tool_name=res.tool_name,
                status=res.status,
                duration_ms=res.duration_ms,
                summary=res.summary,
                citations_count=len(res.citations),
                inputs=res.inputs,
            )
        )
        for cit in res.citations:
            ckey = f"{cit.record_type}:{cit.record_id}"
            if ckey not in seen_cits:
                seen_cits.add(ckey)
                citations.append(cit)

    return responses, traces, citations
