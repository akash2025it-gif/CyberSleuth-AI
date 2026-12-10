"""Token-budget-aware rolling context management and deterministic offline compaction (FR-11)."""

from __future__ import annotations

import ipaddress
import math
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.case import Case
from app.models.case_memory import (
    CaseConversationMessage,
    CaseConversationSummary,
    ConversationRole,
)
from app.models.user import User
from app.parsers.common import normalize_phone_token
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case
from app.services.conversation_service import list_case_conversation_messages

_PHONE_RE = re.compile(r"(?<![A-Za-z0-9])(?:\+?91[\s\-]?)?[6-9]\d{9}(?![A-Za-z0-9])")
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IMEI_OR_IMSI_RE = re.compile(r"(?<![A-Za-z0-9])\d{14,16}(?![A-Za-z0-9])")
_UPI_RE = re.compile(r"\b[A-Za-z0-9._\-]{2,}@[A-Za-z]{2,}\b")
_BANK_ACCT_RE = re.compile(r"\b(?:[A-Z]{4}0[A-Z0-9]{4,14}|(?:Acct|Account)\s*[:#]?\s*[A-Za-z0-9\-]{6,20})\b", re.IGNORECASE)
_DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}(?:[T\s]\d{2}:\d{2}(?::\d{2})?(?:\s*UTC|Z)?)?|\d{2}[/-]\d{2}[/-]\d{4})\b"
)

_UNSUPPORTED_CUES = (
    "does not contain",
    "no parsed evidence",
    "no supporting evidence",
    "0 calls matched",
    "missing parsed",
    "இல்லை",
    "கிடைக்கவில்லை",
)


@dataclass
class RollingConversationContext:
    """Bounded conversation context built strictly from persisted case records."""

    case_id: uuid.UUID
    crime_number: str
    token_budget: int
    total_persisted_messages: int
    total_persisted_tokens: int
    estimated_active_tokens: int
    compaction_triggered: bool
    compaction_status: str
    summary_record: CaseConversationSummary | None
    retained_messages: list[CaseConversationMessage]
    compacted_message_count: int
    warning: str | None = None

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "token_budget": self.token_budget,
            "total_persisted_messages": self.total_persisted_messages,
            "total_persisted_tokens": self.total_persisted_tokens,
            "estimated_active_tokens": self.estimated_active_tokens,
            "compaction_triggered": self.compaction_triggered,
            "compaction_status": self.compaction_status,
            "compacted_message_count": self.compacted_message_count,
            "retained_recent_count": len(self.retained_messages),
            "summary_version": self.summary_record.summary_version if self.summary_record else None,
            "warning": self.warning,
        }


def estimate_tokens(text: str | None) -> int:
    """Estimate subword token count offline across English, Tamil Unicode, and identifiers."""
    if not text:
        return 0
    weight = 0.0
    for ch in text:
        if "\u0b80" <= ch <= "\u0bff":
            weight += 1.2
        elif ch.isspace():
            weight += 0.1
        else:
            weight += 0.28
    return max(1, math.ceil(weight))


def split_recent_verbatim_window(
    messages: list[CaseConversationMessage],
    *,
    token_budget: int,
    recent_verbatim_turns: int,
) -> tuple[list[CaseConversationMessage], list[CaseConversationMessage]]:
    """Split persisted history into older messages to compact and recent verbatim messages."""
    if not messages:
        return [], []

    total_tokens = sum(estimate_tokens(m.content) for m in messages)
    if total_tokens <= token_budget:
        return [], list(messages)

    max_recent_count = min(max(2, recent_verbatim_turns), len(messages))
    summary_reserve = max(48, int(token_budget * 0.25))
    recent_budget = max(64, min(int(token_budget * 0.65), token_budget - summary_reserve))

    retained_rev: list[CaseConversationMessage] = []
    running_tokens = 0
    for msg in reversed(messages):
        msg_tokens = estimate_tokens(msg.content)
        if len(retained_rev) >= max_recent_count:
            break
        if retained_rev and running_tokens + msg_tokens > recent_budget:
            if len(retained_rev) >= 2 or (running_tokens + msg_tokens > token_budget - summary_reserve):
                break
        retained_rev.append(msg)
        running_tokens += msg_tokens

    retained = list(reversed(retained_rev))
    cut_idx = len(messages) - len(retained)
    return messages[:cut_idx], retained


def _parse_structured_sections(content: str) -> tuple[list[str], list[str], list[str]]:
    """Extract Confirmed Facts, Analytical Indicators, and Data Gaps from persisted assistant replies."""
    facts: list[str] = []
    indicators: list[str] = []
    gaps: list[str] = []

    active_bucket: str | None = None
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        if "direct evidence facts" in low or "நேரடி சான்று" in line:
            active_bucket = "facts"
            continue
        if "analytical indicators" in low or "பகுப்பாய்வு குறியீடுகள்" in line:
            active_bucket = "indicators"
            continue
        if "missing information" in low or "missing info" in low or "இல்லாத தகவல்கள்" in line:
            active_bucket = "gaps"
            continue

        clean_bullet = line.lstrip("•-* ").strip()
        if not clean_bullet:
            continue
        if active_bucket == "facts":
            facts.append(clean_bullet)
        elif active_bucket == "indicators":
            indicators.append(clean_bullet)
        elif active_bucket == "gaps":
            gaps.append(clean_bullet)

    return facts, indicators, gaps


def extract_structured_compaction_memory(
    older_messages: list[CaseConversationMessage],
) -> dict[str, Any]:
    """
    Deterministically compact older persisted turns using ONLY stored message contents and citations.
    Never invents facts, entities, or source citations.
    """
    phones: list[dict[str, str]] = []
    seen_phones: set[str] = set()
    ips: list[dict[str, str]] = []
    seen_ips: set[str] = set()
    imeis: list[dict[str, str]] = []
    seen_imeis: set[str] = set()
    financial_ids: list[dict[str, str]] = []
    seen_fin: set[str] = set()
    dates_observed: list[dict[str, str]] = []
    seen_dates: set[str] = set()

    confirmed_evidence: list[dict[str, str]] = []
    seen_facts: set[str] = set()
    analytical_indicators: list[dict[str, str]] = []
    seen_inds: set[str] = set()
    data_gaps: list[dict[str, str]] = []
    seen_gaps: set[str] = set()
    unanswered_questions: list[dict[str, str]] = []
    seen_unanswered: set[str] = set()
    citations_map: dict[tuple[str, str, str, str], dict[str, Any]] = {}

    for idx, msg in enumerate(older_messages):
        msg_id = str(msg.id)
        text = msg.content

        for raw_p in _PHONE_RE.findall(text):
            norm_p = normalize_phone_token(raw_p)
            if norm_p and len(norm_p) >= 7 and norm_p not in seen_phones:
                seen_phones.add(norm_p)
                phones.append({"value": norm_p, "source_message_id": msg_id})

        for raw_ip in _IP_RE.findall(text):
            try:
                ip_norm = str(ipaddress.ip_address(raw_ip))
            except ValueError:
                continue
            if ip_norm not in seen_ips:
                seen_ips.add(ip_norm)
                ips.append({"value": ip_norm, "source_message_id": msg_id})

        for raw_imei in _IMEI_OR_IMSI_RE.findall(text):
            if raw_imei not in seen_imeis:
                seen_imeis.add(raw_imei)
                imeis.append({"value": raw_imei, "source_message_id": msg_id})

        for raw_upi in _UPI_RE.findall(text):
            norm_u = raw_upi.lower()
            if norm_u not in seen_fin:
                seen_fin.add(norm_u)
                financial_ids.append({"value": norm_u, "kind": "upi", "source_message_id": msg_id})

        for raw_acct in _BANK_ACCT_RE.findall(text):
            norm_a = raw_acct.strip()
            if norm_a not in seen_fin:
                seen_fin.add(norm_a)
                financial_ids.append(
                    {"value": norm_a, "kind": "account", "source_message_id": msg_id}
                )

        for raw_dt in _DATE_RE.findall(text):
            norm_dt = raw_dt.strip()
            if norm_dt not in seen_dates:
                seen_dates.add(norm_dt)
                dates_observed.append({"value": norm_dt, "source_message_id": msg_id})

        if msg.source_refs_json:
            for ref in msg.source_refs_json:
                if not isinstance(ref, dict):
                    continue
                fname = str(ref.get("filename") or "")
                raw_ref = str(ref.get("raw_reference") or "")
                rtype = str(ref.get("record_type") or "record")
                rid = str(ref.get("record_id") or "")
                if not raw_ref and not fname:
                    continue
                ckey = (fname, raw_ref, rtype, rid)
                entry = citations_map.get(ckey)
                if entry is None:
                    citations_map[ckey] = {
                        "filename": fname or raw_ref.split(":")[0],
                        "raw_reference": raw_ref,
                        "record_type": rtype,
                        "record_id": rid,
                        "sha256_prefix": ref.get("sha256_prefix"),
                        "source_message_ids": [msg_id],
                    }
                elif msg_id not in entry["source_message_ids"]:
                    entry["source_message_ids"].append(msg_id)

        if msg.role == ConversationRole.ASSISTANT.value:
            f_lines, i_lines, g_lines = _parse_structured_sections(text)
            for fl in f_lines:
                if fl not in seen_facts:
                    seen_facts.add(fl)
                    confirmed_evidence.append({"text": fl, "source_message_id": msg_id})
            for il in i_lines:
                if il not in seen_inds:
                    seen_inds.add(il)
                    analytical_indicators.append({"text": il, "source_message_id": msg_id})
            for gl in g_lines:
                if gl not in seen_gaps:
                    seen_gaps.add(gl)
                    data_gaps.append({"text": gl, "source_message_id": msg_id})
        elif msg.role == ConversationRole.USER.value:
            # Determine whether this user question received an unsupported/empty answer or remains unanswered.
            next_asst = None
            for cand in older_messages[idx + 1 :]:
                if cand.role == ConversationRole.ASSISTANT.value:
                    next_asst = cand
                    break
                if cand.role == ConversationRole.USER.value:
                    break
            is_unanswered = next_asst is None or any(
                cue in next_asst.content.lower() or cue in next_asst.content
                for cue in _UNSUPPORTED_CUES
            )
            if is_unanswered and text not in seen_unanswered:
                seen_unanswered.add(text)
                unanswered_questions.append(
                    {
                        "question": text,
                        "language": msg.language,
                        "source_message_id": msg_id,
                    }
                )

    return {
        "compacted_message_ids": [str(m.id) for m in older_messages],
        "identifiers": {
            "phones": phones,
            "ips": ips,
            "imeis_or_imsis": imeis,
            "financial_ids": financial_ids,
        },
        "dates_observed": dates_observed,
        "confirmed_evidence": confirmed_evidence,
        "analytical_indicators": analytical_indicators,
        "data_gaps": data_gaps,
        "unanswered_questions": unanswered_questions,
        "citations": list(citations_map.values()),
    }


def render_budgeted_summary_text(
    *,
    crime_number: str,
    compacted_count: int,
    structured: dict[str, Any],
    summary_token_budget: int,
) -> str:
    """Render concise factual summary fitting cleanly inside the allocated summary token budget."""
    ids = structured["identifiers"]
    header = (
        f"CASE CONTEXT SUMMARY ({crime_number} — {compacted_count} earlier messages compacted offline; "
        "confirmed facts are cited separately from analytical indicators, which are not proof of guilt):"
    )
    blocks: list[str] = [header]

    id_parts: list[str] = []
    if ids["phones"]:
        id_parts.append("Phones: " + ", ".join(p["value"] for p in ids["phones"][:12]))
    if ids["ips"]:
        id_parts.append("IPs: " + ", ".join(ip["value"] for ip in ids["ips"][:10]))
    if ids["imeis_or_imsis"]:
        id_parts.append("IMEI/IMSI: " + ", ".join(x["value"] for x in ids["imeis_or_imsis"][:8]))
    if ids["financial_ids"]:
        id_parts.append(
            "Financial IDs: " + ", ".join(x["value"] for x in ids["financial_ids"][:8])
        )
    if structured["dates_observed"]:
        id_parts.append(
            "Dates/Times: " + ", ".join(d["value"] for d in structured["dates_observed"][:10])
        )
    if id_parts:
        blocks.append("Key Identifiers & Dates:\n- " + "\n- ".join(id_parts))

    if structured["unanswered_questions"] or structured["data_gaps"]:
        gap_lines = [f"Unanswered Q: {u['question']}" for u in structured["unanswered_questions"][:6]]
        gap_lines.extend(g["text"] for g in structured["data_gaps"][:5])
        blocks.append("Unanswered Questions & Data Gaps:\n- " + "\n- ".join(gap_lines))

    if structured["citations"]:
        cit_labels = [
            f"{c['raw_reference']} (file: {c['filename']}, msg:{c['source_message_ids'][0][:8]})"
            for c in structured["citations"][:12]
        ]
        blocks.append("Traceable Evidence Citations:\n- " + "\n- ".join(cit_labels))

    if structured["confirmed_evidence"]:
        fact_lines = [f["text"] for f in structured["confirmed_evidence"][:8]]
        blocks.append("Confirmed Evidence Facts:\n- " + "\n- ".join(fact_lines))

    if structured["analytical_indicators"]:
        ind_lines = [i["text"] for i in structured["analytical_indicators"][:6]]
        blocks.append(
            "Analytical Indicators (Not Proof of Guilt):\n- " + "\n- ".join(ind_lines)
        )

    rendered = "\n\n".join(blocks)
    if estimate_tokens(rendered) <= summary_token_budget:
        return rendered

    # Budget trim: allocate header first, then take up to 2 key lines from every critical section
    # before adding remaining lines so identifiers, gaps, citations, and fact distinctions survive.
    chosen_lines: dict[int, list[str]] = {0: [header]}
    block_lines = [b.splitlines() for b in blocks]

    def _current_text() -> str:
        parts = [
            "\n".join(chosen_lines[idx])
            for idx in range(len(blocks))
            if idx in chosen_lines and chosen_lines[idx]
        ]
        return "\n\n".join(parts)

    # Reserve at least the title + first 2 bullets of every block when budget permits.
    # For comma-separated identifier lines exceeding remaining budget, trim trailing items gracefully.
    for pass_limit in (3, len(max(block_lines, key=len, default=[]))):
        for b_idx in range(1, len(block_lines)):
            lines = block_lines[b_idx]
            existing = chosen_lines.setdefault(b_idx, [lines[0]])
            if estimate_tokens(_current_text()) > summary_token_budget and len(existing) == 1:
                chosen_lines[b_idx] = []
                continue
            for ln in lines[len(existing) : pass_limit]:
                chosen_lines[b_idx].append(ln)
                if estimate_tokens(_current_text()) > summary_token_budget:
                    chosen_lines[b_idx].pop()
                    if "," in ln and ":" in ln:
                        prefix, rest = ln.split(":", 1)
                        parts = [p.strip() for p in rest.split(",") if p.strip()]
                        kept_parts: list[str] = []
                        for item in parts:
                            trial_ln = f"{prefix}: {', '.join([*kept_parts, item])}"
                            chosen_lines[b_idx].append(trial_ln)
                            if estimate_tokens(_current_text()) <= summary_token_budget:
                                kept_parts.append(item)
                                chosen_lines[b_idx].pop()
                            else:
                                chosen_lines[b_idx].pop()
                                break
                        if kept_parts:
                            chosen_lines[b_idx].append(f"{prefix}: {', '.join(kept_parts)}")
                    break

    result_text = _current_text()
    while estimate_tokens(result_text) > summary_token_budget and len(result_text) > 36:
        lines_list = result_text.splitlines()
        if len(lines_list) > 1:
            lines_list.pop()
            result_text = "\n".join(lines_list).rstrip()
        else:
            cut_chars = max(24, int(len(result_text) * 0.85))
            result_text = result_text[:cut_chars].rstrip() + "..."
    return result_text


def get_active_conversation_summary(
    db: Session,
    *,
    case_id: uuid.UUID,
) -> CaseConversationSummary | None:
    """Return latest active rolling summary strictly for one case."""
    return (
        db.execute(
            select(CaseConversationSummary)
            .where(
                CaseConversationSummary.case_id == case_id,
                CaseConversationSummary.is_active.is_(True),
            )
            .order_by(CaseConversationSummary.summary_version.desc())
        )
        .scalars()
        .first()
    )


def _create_or_reuse_compacted_summary(
    db: Session,
    *,
    case: Case,
    officer: User,
    older_messages: list[CaseConversationMessage],
    retained_messages: list[CaseConversationMessage],
    token_budget: int,
) -> tuple[CaseConversationSummary, bool]:
    """Persist new compacted summary version (append-only w/ active pointer) when covered set changes."""
    covered_ids = [str(m.id) for m in older_messages]
    retained_recent_count = len(retained_messages)
    existing_active = get_active_conversation_summary(db, case_id=case.id)
    if (
        existing_active is not None
        and (existing_active.covered_message_ids_json or []) == covered_ids
        and existing_active.token_budget == token_budget
    ):
        if existing_active.retained_recent_count != retained_recent_count:
            existing_active.retained_recent_count = retained_recent_count
            existing_active.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(existing_active)
        return existing_active, False

    structured = extract_structured_compaction_memory(older_messages)
    retained_tokens = sum(estimate_tokens(m.content) for m in retained_messages)
    remaining_budget = token_budget - retained_tokens
    summary_budget = (
        max(24, min(int(token_budget * 0.45), remaining_budget))
        if remaining_budget > 0
        else 24
    )
    summary_text = render_budgeted_summary_text(
        crime_number=case.crime_number,
        compacted_count=len(older_messages),
        structured=structured,
        summary_token_budget=summary_budget,
    )
    summary_tokens = estimate_tokens(summary_text)

    latest_any = (
        db.execute(
            select(CaseConversationSummary)
            .where(CaseConversationSummary.case_id == case.id)
            .order_by(CaseConversationSummary.summary_version.desc())
        )
        .scalars()
        .first()
    )
    next_version = (latest_any.summary_version + 1) if latest_any is not None else 1

    # Deactivate prior snapshots cleanly while preserving them for history/traceability.
    if existing_active is not None:
        existing_active.is_active = False
        existing_active.updated_at = datetime.now(timezone.utc)

    now_utc = datetime.now(timezone.utc)
    summary_row = CaseConversationSummary(
        case_id=case.id,
        summary_version=next_version,
        compacted_message_count=len(older_messages),
        retained_recent_count=retained_recent_count,
        covered_through_message_id=older_messages[-1].id if older_messages else None,
        covered_message_ids_json=covered_ids,
        token_budget=token_budget,
        compacted_token_estimate=summary_tokens,
        generation_mode="deterministic_local_compaction",
        summary_text=summary_text,
        structured_memory_json=structured,
        is_active=True,
        created_at=now_utc,
        updated_at=now_utc,
    )
    db.add(summary_row)
    db.flush()

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="CASE_CONVERSATION_COMPACTED",
        resource_type="case_conversation_summary",
        resource_id=str(summary_row.id),
        case_id=case.id,
        outcome="success",
        details={
            "summary_version": next_version,
            "compacted_message_count": len(older_messages),
            "retained_recent_count": retained_recent_count,
            "token_budget": token_budget,
            "compacted_token_estimate": summary_tokens,
        },
    )
    db.commit()
    db.refresh(summary_row)
    return summary_row, True


def build_rolling_conversation_context(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    settings: Settings | None = None,
    persist_if_exceeded: bool = True,
) -> RollingConversationContext:
    """
    Build token-budget-aware rolling context strictly scoped to one case.
    Persists complete message history untouched; compacts only older turns into CaseConversationSummary.
    Falls back safely without losing any persisted conversation history if compaction fails.
    """
    cfg = settings or get_settings()
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    all_messages = list_case_conversation_messages(db, case_id=case.id, officer=officer)

    token_budget = cfg.conversation_context_token_budget
    recent_turns = cfg.conversation_recent_verbatim_turns
    total_tokens = sum(estimate_tokens(m.content) for m in all_messages)

    older_messages, retained_messages = split_recent_verbatim_window(
        all_messages,
        token_budget=token_budget,
        recent_verbatim_turns=recent_turns,
    )

    if not older_messages:
        return RollingConversationContext(
            case_id=case.id,
            crime_number=case.crime_number,
            token_budget=token_budget,
            total_persisted_messages=len(all_messages),
            total_persisted_tokens=total_tokens,
            estimated_active_tokens=total_tokens,
            compaction_triggered=False,
            compaction_status="within_budget",
            summary_record=get_active_conversation_summary(db, case_id=case.id),
            retained_messages=retained_messages,
            compacted_message_count=0,
        )

    if not persist_if_exceeded:
        existing_summary = get_active_conversation_summary(db, case_id=case.id)
        sum_tok = existing_summary.compacted_token_estimate if existing_summary else 0
        ret_tok = sum(estimate_tokens(m.content) for m in retained_messages)
        return RollingConversationContext(
            case_id=case.id,
            crime_number=case.crime_number,
            token_budget=token_budget,
            total_persisted_messages=len(all_messages),
            total_persisted_tokens=total_tokens,
            estimated_active_tokens=sum_tok + ret_tok,
            compaction_triggered=existing_summary is not None,
            compaction_status="existing_summary_reused" if existing_summary else "budget_exceeded_pending",
            summary_record=existing_summary,
            retained_messages=retained_messages,
            compacted_message_count=len(older_messages),
        )

    try:
        summary_row, created_new = _create_or_reuse_compacted_summary(
            db,
            case=case,
            officer=officer,
            older_messages=older_messages,
            retained_messages=retained_messages,
            token_budget=token_budget,
        )
        active_tokens = summary_row.compacted_token_estimate + sum(
            estimate_tokens(m.content) for m in retained_messages
        )
        return RollingConversationContext(
            case_id=case.id,
            crime_number=case.crime_number,
            token_budget=token_budget,
            total_persisted_messages=len(all_messages),
            total_persisted_tokens=total_tokens,
            estimated_active_tokens=active_tokens,
            compaction_triggered=True,
            compaction_status="compacted" if created_new else "compacted_reused",
            summary_record=summary_row,
            retained_messages=retained_messages,
            compacted_message_count=len(older_messages),
        )
    except Exception as exc:
        # Never lose or mutate persisted conversation messages when summary generation/storage fails.
        db.rollback()
        existing_summary = get_active_conversation_summary(db, case_id=case.id)
        active_tokens = (
            existing_summary.compacted_token_estimate if existing_summary else 0
        ) + sum(estimate_tokens(m.content) for m in retained_messages)
        return RollingConversationContext(
            case_id=case.id,
            crime_number=case.crime_number,
            token_budget=token_budget,
            total_persisted_messages=len(all_messages),
            total_persisted_tokens=total_tokens,
            estimated_active_tokens=active_tokens,
            compaction_triggered=False,
            compaction_status="fallback_recent_window",
            summary_record=existing_summary,
            retained_messages=retained_messages,
            compacted_message_count=(
                existing_summary.compacted_message_count if existing_summary else 0
            ),
            warning=(
                f"Context compaction fell back to recent verbatim window cleanly without altering "
                f"persisted history: {exc}"
            ),
        )
