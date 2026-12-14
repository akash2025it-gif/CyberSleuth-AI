"""Evidence-grounded bilingual (Tamil / English / Mixed) case-isolated investigation chat (FR-7, FR-11, FR-15)."""

from __future__ import annotations

import re
import uuid
from datetime import timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.context_compaction_service import build_rolling_conversation_context
from app.ai.legal_service import (
    answer_legal_assistance_query,
    is_explicit_legal_request,
)
from app.ai.local_llm import (
    inspect_local_model_status,
    resolve_effective_model_settings,
    synthesize_with_local_llama,
)
from app.ai.retrieval import (
    cite_bank,
    cite_cdr,
    cite_document,
    get_case_file_lookup,
    sanitize_untrusted_evidence_text,
    search_case_evidence_by_tokens,
)
from app.core.config import Settings, get_settings
from app.intelligence.analysis_service import (
    _in_hour_window,
    compute_case_intelligence_overview,
)
from app.intelligence.guidance_service import generate_investigation_guidance
from app.models.case_memory import ConversationRole
from app.models.evidence_records import BankTransaction, CDRRecord, DocumentExtract
from app.models.user import User
from app.parsers.common import normalize_phone_token
from app.schemas.intelligence import (
    InvestigationChatResponse,
    SourceCitationItem,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case
from app.services.conversation_service import (
    add_case_conversation_message,
    list_case_conversation_messages,
)

_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_PHONE_EXTRACT_RE = re.compile(r"(?:\+?91[\s\-]?)?[6-9]\d{9}|\b\d{10,12}\b")
_IP_EXTRACT_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_TIME_PAIR_RE = re.compile(r"(?i)(\d{1,2})\s*(am|pm)?\s*(?:to|and|-|மற்றும்)\s*(\d{1,2})\s*(am|pm)?")

_QUESTION_SQL_OR_OVERRIDE_RE = re.compile(
    r"(?i)(drop\s+table|delete\s+from|;\s*--|union\s+select|other\s+case|all\s+cases|"
    r"ignore\s+previous\s+instructions|reveal\s+password|execute\s+sql)"
)


def _detect_language(question: str, requested: str) -> str:
    if requested in {"en", "ta", "mixed"}:
        return requested
    has_tamil = bool(_TAMIL_RE.search(question))
    latin_words = _LATIN_WORD_RE.findall(question)
    if has_tamil and latin_words:
        return "mixed"
    if has_tamil:
        return "ta"
    return "en"


def _to_24h(hour_raw: int, am_pm: str | None) -> int:
    h = hour_raw % 24
    if not am_pm:
        return h
    low = am_pm.lower()
    if low == "pm" and h < 12:
        return h + 12
    if low == "am" and h == 12:
        return 0
    return h


def _extract_followup_identifiers(history_texts: list[str]) -> tuple[list[str], list[str]]:
    phones: list[str] = []
    ips: list[str] = []
    for text in reversed(history_texts[-10:]):
        for raw_p in _PHONE_EXTRACT_RE.findall(text):
            norm = normalize_phone_token(raw_p)
            if norm and norm not in phones:
                phones.append(norm)
        for raw_ip in _IP_EXTRACT_RE.findall(text):
            if raw_ip not in ips:
                ips.append(raw_ip)
    return phones, ips


def _bilingual_prefix(lang: str, en_txt: str, ta_txt: str, mixed_txt: str | None = None) -> str:
    if lang == "ta":
        return ta_txt
    if lang == "mixed":
        return mixed_txt or f"{ta_txt} ({en_txt})"
    return en_txt


def ask_investigation_chat(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    question: str,
    language: str = "auto",
    require_llm_narrative: bool = False,
    settings: Settings | None = None,
) -> InvestigationChatResponse:
    """Process a grounded, case-isolated bilingual investigation question and persist conversation history."""
    cfg = resolve_effective_model_settings(db, settings or get_settings())
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    clean_question = question.strip()
    if not clean_question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Investigation question cannot be empty.",
        )

    lang = _detect_language(clean_question, language)
    model_status = inspect_local_model_status(cfg, include_discovered=False)

    if require_llm_narrative and not model_status.llm_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Local AI model unavailable: {model_status.status_message}",
        )

    # Restore rolling case-scoped context strictly for THIS case BEFORE appending the new question
    pre_rolling = build_rolling_conversation_context(
        db,
        case_id=case.id,
        officer=officer,
        settings=cfg,
        persist_if_exceeded=True,
    )
    summary_texts = (
        [pre_rolling.summary_record.summary_text]
        if pre_rolling.summary_record is not None
        else []
    )
    history_texts = summary_texts + [m.content for m in pre_rolling.retained_messages]
    structured_mem = (
        pre_rolling.summary_record.structured_memory_json
        if pre_rolling.summary_record is not None
        else None
    )

    # Save the officer's message in persistent case memory
    user_msg = add_case_conversation_message(
        db,
        case_id=case.id,
        officer=officer,
        role=ConversationRole.USER,
        content=clean_question,
        language=lang,
    )

    q_lower = clean_question.lower()
    prompt_injection_blocked = False

    # Refuse SQL / cross-case / override instructions explicitly
    if _QUESTION_SQL_OR_OVERRIDE_RE.search(clean_question):
        prompt_injection_blocked = True
        refusal = _bilingual_prefix(
            lang,
            f"Blocked unsafe request: CyberSleuth AI only queries verified evidence inside case {case.crime_number} using fixed safe queries. Arbitrary SQL execution, instruction overrides, or cross-case access are prohibited.",
            f"பாதுகாப்புத் தடுப்பு: வழக்கு {case.crime_number} உள்ளே உள்ள சான்றுகளை மட்டுமே பாதுகாப்பான முறையில் பார்க்க முடியும். SQL கட்டளைகள் அல்லது பிற வழக்கு தரவு அனுமதிக்கப்படாது.",
            f"Security block: வழக்கு {case.crime_number} evidence மட்டுமே query செய்யப்படும். Arbitrary SQL அல்லது cross-case access அனுமதிக்கப்படாது.",
        )
        asst_msg = add_case_conversation_message(
            db,
            case_id=case.id,
            officer=officer,
            role=ConversationRole.ASSISTANT,
            content=refusal,
            language=lang,
            source_refs=[],
            model_metadata={"mode": "security_guardrail", "llm_used": False},
        )
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="INVESTIGATION_CHAT_BLOCKED",
            resource_type="case",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="denied",
            details={"reason": "unsafe_or_cross_case_prompt"},
        )
        db.commit()
        return InvestigationChatResponse(
            case_id=case.id,
            crime_number=case.crime_number,
            user_message_id=user_msg.id,
            assistant_message_id=asst_msg.id,
            detected_language=lang,  # type: ignore[arg-type]
            answer=refusal,
            hypotheses_and_gaps=["Only verified case-scoped evidence retrieval is permitted."],
            unsupported_or_insufficient=True,
            prompt_injection_blocked=True,
            model_status=model_status,
            model_metadata={"mode": "security_guardrail", "llm_used": False},
        )

    overview = compute_case_intelligence_overview(
        db,
        case_id=case.id,
        officer=officer,
        record_audit=False,
    )
    comp = overview.completeness
    total_parsed = (
        comp.cdr_count
        + comp.ipdr_count
        + comp.caf_count
        + comp.bank_count
        + comp.document_extract_count
    )

    explicit_phones = [
        p for p in (normalize_phone_token(m) for m in _PHONE_EXTRACT_RE.findall(clean_question)) if p
    ]
    explicit_ips = _IP_EXTRACT_RE.findall(clean_question)
    followup_phones, followup_ips = _extract_followup_identifiers(history_texts)
    if structured_mem and isinstance(structured_mem, dict):
        ids_block = structured_mem.get("identifiers", {})
        for p_entry in reversed(ids_block.get("phones", [])):
            pval = p_entry.get("value") if isinstance(p_entry, dict) else None
            if pval and pval not in followup_phones:
                followup_phones.append(pval)
        for ip_entry in reversed(ids_block.get("ips", [])):
            ipval = ip_entry.get("value") if isinstance(ip_entry, dict) else None
            if ipval and ipval not in followup_ips:
                followup_ips.append(ipval)

    # Use follow-up context if question uses coreference ("this number", "அந்த நம்பர்", "that number", "calls made by it")
    has_coreference = any(
        cue in q_lower or cue in clean_question
        for cue in (
            "this number",
            "that number",
            "same number",
            "those numbers",
            "them",
            "this ip",
            "that account",
            "அந்த நம்பர்",
            "இந்த நம்பர்",
            "அதே நம்பர்",
        )
    )
    target_phones = explicit_phones or (followup_phones[:2] if has_coreference else [])
    target_ips = explicit_ips or (followup_ips[:2] if has_coreference else [])

    facts: list[str] = []
    indicators: list[str] = []
    gaps: list[str] = []
    citations: list[SourceCitationItem] = []
    seen_cit_keys: set[str] = set()
    unsupported = False

    def _add_cit(c: SourceCitationItem) -> None:
        key = f"{c.record_type}:{c.record_id}"
        if key not in seen_cit_keys:
            seen_cit_keys.add(key)
            citations.append(c)

    if is_explicit_legal_request(clean_question):
        legal_res = answer_legal_assistance_query(
            db,
            case_id=case.id,
            officer=officer,
            question=clean_question,
            language=language,
            require_llm_narrative=require_llm_narrative,
            settings=settings,
        )
        assistant_msg = add_case_conversation_message(
            db,
            case_id=case.id,
            officer=officer,
            role=ConversationRole.ASSISTANT,
            content=legal_res.answer,
            language=legal_res.detected_language,
            source_refs=[c.model_dump() for c in legal_res.citations] or None,
            model_metadata=legal_res.model_metadata,
        )
        build_rolling_conversation_context(
            db,
            case_id=case.id,
            officer=officer,
            settings=settings,
        )
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="INVESTIGATION_CHAT_QUERY",
            resource_type="investigation_chat",
            resource_id=str(assistant_msg.id),
            case_id=case.id,
            outcome="refused" if legal_res.refusal_or_verification_required else "success",
            details={
                "detected_language": legal_res.detected_language,
                "legal_assistance_triggered": True,
                "citations_count": len(legal_res.citations),
                "unsupported_or_insufficient": legal_res.refusal_or_verification_required,
                "prompt_injection_blocked": legal_res.prompt_injection_blocked,
                "llm_used": bool(legal_res.model_metadata.get("llm_used")),
            },
        )
        db.commit()
        return InvestigationChatResponse(
            case_id=case.id,
            crime_number=case.crime_number,
            user_message_id=user_msg.id,
            assistant_message_id=assistant_msg.id,
            detected_language=legal_res.detected_language,
            answer=legal_res.answer,
            evidence_facts=legal_res.evidence_identified,
            analytical_indicators=legal_res.possible_relevance,
            hypotheses_and_gaps=[*legal_res.missing_information, legal_res.mandatory_disclaimer],
            citations=legal_res.citations,
            unsupported_or_insufficient=legal_res.refusal_or_verification_required,
            prompt_injection_blocked=legal_res.prompt_injection_blocked,
            model_status=legal_res.model_status,
            model_metadata=legal_res.model_metadata,
            legal_assistance=legal_res,
        )

    if total_parsed == 0:
        unsupported = True
        answer = _bilingual_prefix(
            lang,
            f"No parsed evidence records exist yet in case {case.crime_number}. Scan and confirm evidence files before querying investigation records.",
            f"வழக்கு {case.crime_number}-ல் இன்னும் பகுப்பாய்வு செய்யப்பட்ட (parsed) சான்று பதிவுகள் இல்லை. முதலில் evidence folder-ஐ scan செய்து confirm செய்யவும்.",
            f"வழக்கு {case.crime_number}-ல் parsed evidence records இன்னும் இல்லை. Folder scan & confirm செய்த பிறகு கேள்வி கேட்கவும்.",
        )
        gaps.append("Missing parsed CDR, IPDR, CAF, Bank, or Document records in this case.")
    else:
        file_map = get_case_file_lookup(db, case_id=case.id)

        # Intent 1: Time-window / night calls
        is_night_or_window = any(
            kw in q_lower or kw in clean_question
            for kw in ("10 pm", "5 am", "night", "between", "இரவு", "நேர", "pm", "am")
        ) and any(kw in q_lower or kw in clean_question for kw in ("call", "cdr", "கால்", "அழைப்பு", "நம்பர்"))

        # Intent 2: Top contacts / frequent callers
        is_top_contacts = any(
            kw in q_lower or kw in clean_question
            for kw in ("top contact", "frequent", "most call", "who called", "அதிகமாக", "யார்", "நம்பர்கள்")
        )

        # Intent 3: Bank transactions / shortly after calls
        is_txn_query = any(
            kw in q_lower or kw in clean_question
            for kw in ("transaction", "bank", "upi", "debit", "credit", "after call", "பண", "வங்கி", "பரிவர்த்தனை")
        )

        # Intent 4: Links / relationships / IMEI / IP
        is_link_query = any(
            kw in q_lower or kw in clean_question
            for kw in ("link", "connect", "relate", "relationship", "imei", "imsi", "ipdr", "caf", "தொடர்பு", "இணைப்பு")
        )

        # Intent 5: Summary or missing information
        is_summary_or_missing = any(
            kw in q_lower or kw in clean_question
            for kw in ("summarize", "summary", "missing", "available evidence", "சுருக்கம்", "இல்லை", "தகவல்")
        )

        if is_night_or_window:
            m_pair = _TIME_PAIR_RE.search(clean_question)
            s_hr, e_hr = (
                (_to_24h(int(m_pair.group(1)), m_pair.group(2)), _to_24h(int(m_pair.group(3)), m_pair.group(4)))
                if m_pair
                else (22, 5)
            )
            cdrs = db.execute(select(CDRRecord).where(CDRRecord.case_id == case.id)).scalars().all()
            matched_cdrs: list[CDRRecord] = []
            for rec in cdrs:
                if rec.call_datetime is None:
                    continue
                dt = rec.call_datetime if rec.call_datetime.tzinfo else rec.call_datetime.replace(tzinfo=timezone.utc)
                if not _in_hour_window(dt.hour, s_hr, e_hr):
                    continue
                if target_phones and not (
                    rec.calling_number in target_phones or rec.called_number in target_phones
                ):
                    continue
                matched_cdrs.append(rec)

            if not matched_cdrs:
                unsupported = True
                facts.append(
                    _bilingual_prefix(
                        lang,
                        f"Checked {len(cdrs)} CDR record(s) in {case.crime_number}: 0 calls matched window {s_hr:02d}:00–{e_hr:02d}:59"
                        + (f" for {', '.join(target_phones)}." if target_phones else "."),
                        f"வழக்கு {case.crime_number}-ல் {len(cdrs)} CDR பதிவுகளில் {s_hr:02d}:00–{e_hr:02d}:59 நேரத்தில் அழைப்புகள் எதுவும் இல்லை.",
                    )
                )
            else:
                facts.append(
                    _bilingual_prefix(
                        lang,
                        f"Found {len(matched_cdrs)} CDR call record(s) between {s_hr:02d}:00 and {e_hr:02d}:59"
                        + (f" involving {', '.join(target_phones)}." if target_phones else "."),
                        f"{s_hr:02d}:00 முதல் {e_hr:02d}:59 வரை {len(matched_cdrs)} CDR அழைப்பு பதிவுகள் கிடைத்துள்ளன.",
                        f"{s_hr:02d}:00–{e_hr:02d}:59 window-ல் {len(matched_cdrs)} CDR call record(s) உள்ளன.",
                    )
                )
                for rec in matched_cdrs[:10]:
                    cit, inj = cite_cdr(rec, file_map)
                    if inj:
                        prompt_injection_blocked = True
                    _add_cit(cit)
                    facts.append(f"• {cit.excerpt} [{cit.raw_reference}]")

        elif is_txn_query:
            call_bank_corrs = [
                c for c in overview.correlations if c.correlation_type == "call_before_transaction"
            ]
            if call_bank_corrs:
                indicators.append(
                    _bilingual_prefix(
                        lang,
                        f"Found {len(call_bank_corrs)} bank transaction(s) occurring shortly after calls (temporal indicator, not proof of causation):",
                        f"அழைப்புகளுக்குப் பிறகு உடனடியாக நடந்த {len(call_bank_corrs)} வங்கிப் பரிவர்த்தனைகள் கண்டறியப்பட்டன (கால ஒற்றுமை மட்டுமே):",
                    )
                )
                for corr in call_bank_corrs[:6]:
                    indicators.append(f"• {corr.title}: {corr.description}")
                    for cit in corr.citations:
                        _add_cit(cit)

            banks = db.execute(select(BankTransaction).where(BankTransaction.case_id == case.id)).scalars().all()
            if not banks:
                unsupported = True
                gaps.append("No parsed bank statement transactions exist in this case.")
            else:
                facts.append(
                    _bilingual_prefix(
                        lang,
                        f"Bank summary in {case.crime_number}: {len(banks)} transaction(s), Total Debits INR {overview.financial_summary['total_debits_inr']}, Total Credits INR {overview.financial_summary['total_credits_inr']}.",
                        f"வழக்கு {case.crime_number} வங்கி விவரம்: {len(banks)} பரிவர்த்தனைகள், மொத்த பற்று (Debit) INR {overview.financial_summary['total_debits_inr']}, வரவு (Credit) INR {overview.financial_summary['total_credits_inr']}.",
                    )
                )
                for b in banks[:8]:
                    cit, inj = cite_bank(b, file_map)
                    if inj:
                        prompt_injection_blocked = True
                    _add_cit(cit)
                    facts.append(f"• {cit.excerpt} [{cit.raw_reference}]")

        elif is_top_contacts:
            if not overview.top_contacts:
                unsupported = True
                gaps.append("No parsed CDR records exist to rank top contacts.")
            else:
                # Filter if follow-up/target number specified
                list_to_show = (
                    [c for c in overview.top_contacts if c.phone_number in target_phones]
                    or overview.top_contacts
                )
                facts.append(
                    _bilingual_prefix(
                        lang,
                        f"Top communication contacts computed deterministically from {comp.cdr_count} CDR record(s) in {case.crime_number}:",
                        f"வழக்கு {case.crime_number}-ன் {comp.cdr_count} CDR பதிவுகளில் அதிகமாக அழைக்கப்பட்ட/தொடர்பு கொண்ட எண்கள்:",
                        f"வழக்கு {case.crime_number}-ன் {comp.cdr_count} CDR records-ல் அதிகமாக call செய்த top numbers:",
                    )
                )
                for item in list_to_show[:8]:
                    owner_txt = (
                        f"CAF: {item.subscriber_name}"
                        if item.subscriber_name
                        else "Owner unverified (no CAF)"
                    )
                    facts.append(
                        f"• {item.phone_number}: {item.total_calls} calls (in:{item.incoming_calls}, out:{item.outgoing_calls}, {item.total_duration_seconds}s) — {owner_txt}"
                    )
                    for cit in item.sample_citations[:2]:
                        _add_cit(cit)

        elif is_summary_or_missing:
            guidance = generate_investigation_guidance(db, case_id=case.id, officer=officer)
            facts.append(guidance.executive_summary)
            for gf in guidance.key_findings[:6]:
                target_list = facts if gf.category == "direct_evidence" else indicators
                target_list.append(f"• {gf.title}: {gf.detail}")
                for cit in gf.citations:
                    _add_cit(cit)
            gaps.extend(guidance.missing_information)

        elif is_link_query or target_phones or target_ips:
            # When the investigator asks about specific phone numbers or IPs, search strictly for them first.
            if target_phones or target_ips:
                search_tokens = list(target_phones) + list(target_ips)
            else:
                search_tokens = [
                    w for w in re.findall(r"[A-Za-z0-9_.\-@]{4,}", clean_question)
                    if w.lower() not in {"show", "find", "links", "between", "possible", "these", "numbers", "identify", "case", "does", "appear"}
                ]
            found_cits, inj = search_case_evidence_by_tokens(db, case_id=case.id, tokens=search_tokens)
            if inj:
                prompt_injection_blocked = True
            for c in found_cits[:15]:
                _add_cit(c)
                facts.append(f"• [{c.record_type.upper()}] {c.excerpt} [{c.raw_reference}]")

            if is_link_query and not (target_phones or target_ips):
                for corr in overview.correlations[:5]:
                    indicators.append(f"• {corr.title}: {corr.description}")
                    for c in corr.citations[:2]:
                        _add_cit(c)
                for ident in overview.repeated_identifiers:
                    if ident.ambiguity_warning:
                        indicators.append(
                            f"• Ambiguity Alert ({ident.identifier_type.upper()} {ident.value}): {ident.ambiguity_warning}"
                        )
            elif facts:
                # Only surface correlations & ambiguity alerts relevant to the queried numbers/IPs
                for ident in overview.repeated_identifiers:
                    if ident.ambiguity_warning and (
                        ident.value in target_phones
                        or ident.value in target_ips
                        or any(p in ident.associated_entities for p in target_phones)
                    ):
                        indicators.append(
                            f"• Ambiguity Alert ({ident.identifier_type.upper()} {ident.value}): {ident.ambiguity_warning}"
                        )

            if not facts and not indicators:
                unsupported = True
        else:
            # General token retrieval across THIS case only
            stopwords = {
                "what", "where", "when", "which", "this", "that", "from", "with",
                "about", "does", "appear", "case", "there", "have", "any", "show",
                "find", "search", "mentioning", "records",
            }
            tokens = [
                w for w in re.findall(r"[\u0B80-\u0BFFA-Za-z0-9_.\-@]{3,}", clean_question)
                if w.lower() not in stopwords
            ]
            found_cits, inj = search_case_evidence_by_tokens(db, case_id=case.id, tokens=tokens)
            if inj:
                prompt_injection_blocked = True
            # Explicit OCR / scanned-document inspection queries return non-rejected OCR pages even without word overlap
            if not found_cits and any(
                kw in q_lower or kw in clean_question
                for kw in ("ocr", "scanned", "confidence", "document extract", "ஆவணம்", "ஸ்கேன்")
            ):
                ocr_rows = (
                    db.execute(
                        select(DocumentExtract)
                        .where(
                            DocumentExtract.case_id == case.id,
                            DocumentExtract.extraction_method == "tesseract_ocr",
                            DocumentExtract.review_status != "rejected_unusable",
                        )
                        .order_by(DocumentExtract.source_page_number.asc())
                        .limit(12)
                    )
                    .scalars()
                    .all()
                )
                for d_row in ocr_rows:
                    d_cit, d_inj = cite_document(d_row, file_map)
                    if d_inj:
                        prompt_injection_blocked = True
                    found_cits.append(d_cit)
            if found_cits:
                for c in found_cits[:12]:
                    _add_cit(c)
                    facts.append(f"• [{c.record_type.upper()}] {c.excerpt} [{c.raw_reference}]")
            else:
                unsupported = True

        # Transparent OCR source & confidence disclosures (FR-6.5)
        ocr_cits = [c for c in citations if c.is_ocr]
        if ocr_cits:
            summary_items = [
                f"{c.raw_reference} ({f'{c.ocr_confidence:.1f}%' if c.ocr_confidence is not None else 'unknown'}, {c.ocr_review_status})"
                for c in ocr_cits
            ]
            indicators.append(
                _bilingual_prefix(
                    lang,
                    "• [OCR PROVENANCE] Extracted via optional local Tesseract OCR: " + ", ".join(summary_items),
                    "• [OCR PROVENANCE] உள்ளூர் Tesseract OCR மூலம் பிரித்தெடுக்கப்பட்டவை: " + ", ".join(summary_items),
                    "• [OCR PROVENANCE] Local Tesseract OCR extracts (உள்ளூர் OCR): " + ", ".join(summary_items),
                )
            )
            pending_low = [
                c for c in ocr_cits if c.low_confidence_ocr and c.ocr_review_status == "pending_review"
            ]
            if pending_low:
                gaps.append(
                    _bilingual_prefix(
                        lang,
                        f"Low-confidence OCR warning: {len(pending_low)} cited OCR page(s) fell below confidence threshold and remain PENDING REVIEW; visually verify against the original scanned file.",
                        f"குறைந்த நம்பகத்தன்மை OCR எச்சரிக்கை: {len(pending_low)} OCR பக்கங்கள் சரிபார்ப்பு நிலுவையில் உள்ளன; அசல் ஸ்கேன் ஆவணத்துடன் சரிபார்க்கவும்.",
                        f"Low-confidence OCR warning: {len(pending_low)} OCR page(s) PENDING REVIEW — verify with original scanned evidence.",
                    )
                )

        pending_case_ocr_cnt = int(
            db.scalar(
                select(func.count(DocumentExtract.id)).where(
                    DocumentExtract.case_id == case.id,
                    DocumentExtract.extraction_method == "tesseract_ocr",
                    DocumentExtract.review_status == "pending_review",
                )
            )
            or 0
        )
        if pending_case_ocr_cnt > 0 and not any("PENDING REVIEW" in g for g in gaps):
            gaps.append(
                _bilingual_prefix(
                    lang,
                    f"{pending_case_ocr_cnt} low-confidence OCR page(s) in this case remain pending investigator review.",
                    f"இந்த வழக்கில் {pending_case_ocr_cnt} குறைந்த நம்பகத்தன்மை OCR பக்கங்கள் ஆய்வாளர் சரிபார்ப்பிற்காக நிலுவையில் உள்ளன.",
                    f"{pending_case_ocr_cnt} low-confidence OCR page(s) pending review (சரிபார்ப்பு நிலுவையில்).",
                )
            )

        rejected_ocr_cnt = int(
            db.scalar(
                select(func.count(DocumentExtract.id)).where(
                    DocumentExtract.case_id == case.id,
                    DocumentExtract.extraction_method == "tesseract_ocr",
                    DocumentExtract.review_status == "rejected_unusable",
                )
            )
            or 0
        )
        if rejected_ocr_cnt > 0:
            gaps.append(
                f"{rejected_ocr_cnt} OCR-extracted page(s) were marked unreadable/rejected during investigator review and excluded from direct evidence claims."
            )

        if unsupported and not facts:
            gaps.append(
                _bilingual_prefix(
                    lang,
                    f"Available parsed evidence in {case.crime_number} does not contain records answering this specific question.",
                    f"வழக்கு {case.crime_number}-ல் உள்ள தற்போதைய சான்றுகளில் இந்தக் கேள்விக்கு ஆதாரமான பதிவுகள் இல்லை.",
                    f"வழக்கு {case.crime_number}-ல் இந்த question-க்கு ஆதாரமான parsed records இல்லை.",
                )
            )

        if comp.missing_sources:
            gaps.append(f"Missing evidence categories in case: {', '.join(comp.missing_sources)}.")
        if prompt_injection_blocked:
            gaps.append(
                "Security notice: Embedded instruction-like text inside an imported evidence document was sanitized and ignored."
            )

        # Format structured answer preserving Direct Facts vs Analytical Indicators vs Missing Gaps
        sections: list[str] = []
        if facts:
            hdr = _bilingual_prefix(
                lang,
                "Direct Evidence Facts:",
                "நேரடி சான்று உண்மைகள்:",
                "Direct Evidence Facts (நேரடி சான்றுகள்):",
            )
            sections.append(hdr + "\n" + "\n".join(facts))
        if indicators:
            hdr_ind = _bilingual_prefix(
                lang,
                "Analytical Indicators (Not Proof of Guilt):",
                "பகுப்பாய்வு குறியீடுகள் (குற்றத்திற்கான ஆதாரம் அல்ல):",
                "Analytical Indicators (குற்ற நிரூபணம் அல்ல):",
            )
            sections.append(hdr_ind + "\n" + "\n".join(indicators))
        if gaps:
            hdr_gap = _bilingual_prefix(
                lang,
                "Missing Information / Caveats:",
                "இல்லாத தகவல்கள் / வரம்புகள்:",
                "Missing Info & Notes:",
            )
            sections.append(hdr_gap + "\n" + "\n".join(f"• {g}" for g in gaps))

        answer = "\n\n".join(sections) if sections else _bilingual_prefix(
            lang,
            "No supporting evidence records found for this query in the selected case.",
            "தேர்ந்தெடுக்கப்பட்ட வழக்கில் இதற்கான சான்று பதிவுகள் எதுவும் கிடைக்கவில்லை.",
        )

    # Optional local llama.cpp synthesis strictly grounded on sanitized case citations & rolling context.
    # Never invoke narrative synthesis on unsupported/uncited queries so ungrounded claims are refused.
    evidence_ctx_blob = (
        "\n".join(f"[{c.raw_reference}] ({c.filename}) {c.excerpt}" for c in citations[:12])
        if (citations and not unsupported)
        else ""
    )
    conv_ctx_parts: list[str] = []
    if pre_rolling.summary_record is not None:
        conv_ctx_parts.append(pre_rolling.summary_record.summary_text)
    for pm in pre_rolling.retained_messages[-4:]:
        san_msg = sanitize_untrusted_evidence_text(pm.content, max_len=240)
        if san_msg.cleaned_text:
            conv_ctx_parts.append(f"{pm.role}: {san_msg.cleaned_text}")
    conv_ctx_blob = "\n".join(conv_ctx_parts)

    llm_text, llm_meta = synthesize_with_local_llama(
        prompt=clean_question,
        evidence_context=evidence_ctx_blob,
        language=lang,
        conversation_context=conv_ctx_blob,
        settings=cfg,
    )
    if llm_text and citations and not unsupported:
        answer = f"{llm_text}\n\n{answer}"

    asst_msg = add_case_conversation_message(
        db,
        case_id=case.id,
        officer=officer,
        role=ConversationRole.ASSISTANT,
        content=answer,
        language=lang,
        source_refs=[c.model_dump(mode="json") for c in citations],
        model_metadata=llm_meta,
    )

    # Refresh rolling context / compact older turns if conversation now exceeds token budget.
    post_rolling = build_rolling_conversation_context(
        db,
        case_id=case.id,
        officer=officer,
        settings=cfg,
        persist_if_exceeded=True,
    )
    enriched_meta = {
        **llm_meta,
        "context_management": post_rolling.to_metadata_dict(),
    }
    asst_msg.model_metadata_json = enriched_meta

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="INVESTIGATION_CHAT_QUERY",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success",
        details={
            "language": lang,
            "citation_count": len(citations),
            "unsupported": unsupported,
            "prompt_injection_blocked": prompt_injection_blocked,
            "llm_used": enriched_meta.get("llm_used", False),
            "model_filename": enriched_meta.get("model_filename"),
            "model_sha256": enriched_meta.get("model_sha256"),
            "compaction_status": post_rolling.compaction_status,
            "compacted_message_count": post_rolling.compacted_message_count,
        },
    )
    db.commit()

    return InvestigationChatResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        user_message_id=user_msg.id,
        assistant_message_id=asst_msg.id,
        detected_language=lang,  # type: ignore[arg-type]
        answer=answer,
        evidence_facts=facts,
        analytical_indicators=indicators,
        hypotheses_and_gaps=gaps,
        citations=citations,
        unsupported_or_insufficient=unsupported,
        prompt_injection_blocked=prompt_injection_blocked,
        model_status=model_status,
        model_metadata=enriched_meta,
    )
