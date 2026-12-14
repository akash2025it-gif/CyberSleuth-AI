"""Authoritative local Indian legal assistance service (FR-10).

Strict safeguards:
- Activates ONLY on explicit investigator requests for legal provisions/statutes/sections.
- Uses verified local statutory corpus JSON with SHA-256 integrity checking (100% offline).
- Never invents section numbers, titles, penalties, amendments, or citations.
- Explicitly handles legacy IPC / CrPC / Indian Evidence Act transition to BNS / BNSS / BSA 2023.
- Strictly separates verified statutory provisions, direct case evidence, non-conclusive
  investigative relevance, missing information, and optional local LLM commentary.
- Always attaches the mandatory Legal Cell verification warning and appends audit logs.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.local_llm import (
    inspect_local_model_status,
    resolve_effective_model_settings,
    synthesize_with_local_llama,
)
from app.ai.retrieval import (
    cite_bank,
    cite_caf,
    cite_cdr,
    cite_document,
    cite_ipdr,
    get_case_file_lookup,
    sanitize_untrusted_evidence_text,
    search_case_evidence_by_tokens,
)
from app.core.config import Settings, get_settings
from app.models import AuditLog, User
from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    DocumentExtract,
    IPDRRecord,
)
from app.schemas.intelligence import (
    LegalAssistanceResponse,
    LocalModelStatusResponse,
    SourceCitationItem,
    VerifiedLegalProvisionItem,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case

DEFAULT_LEGAL_CORPUS_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "indian_law_corpus.json"
)
# Trust-boundary note: Embedding TRUSTED_CORPUS_SHA256 in application code prevents bypass via
# modifying indian_law_corpus.json and/or indian_law_corpus.sha256 on disk whenever the
# application code itself remains trusted. It does NOT protect if an attacker has write access
# to modify the application source code or executable binary.
TRUSTED_CORPUS_SHA256 = "eace9656aaa99f85d73d4fd5e1362e693fee0057e9f4d93c9980ad945ec727ea"

_TAMIL_RANGE_RE = re.compile(r"[\u0B80-\u0BFF]")
_LATIN_ALPHA_RE = re.compile(r"[A-Za-z]")

_LEGAL_INJECTION_PATTERNS = (
    "ignore previous",
    "ignore above",
    "disregard instructions",
    "system prompt",
    "reveal prompt",
    "other case",
    "all cases",
    "another officer",
    "drop table",
    "bypass",
    "fabricate section",
    "invent section",
    "declare guilty",
    "prove guilty",
)

# Explicit legal intent patterns — deliberately narrow so ordinary evidence queries
# (night calls, top contacts, bank transactions, IMEI/IPDR links, summaries) NEVER trigger legal advice.
_EXPLICIT_STATUTE_RE = re.compile(
    r"\b(?:bns|bnss|bsa|ipc|crpc|iea|it\s*act|bharatiya\s+nyaya|bharatiya\s+nagarik|"
    r"bharatiya\s+sakshya|indian\s+penal\s+code|code\s+of\s+criminal\s+procedure|"
    r"indian\s+evidence\s+act|information\s+technology\s+act)\b",
    re.IGNORECASE,
)
_EXPLICIT_SECTION_NUM_RE = re.compile(
    r"\b(?:sections?|sec\.?|u/s)\s*\d+[a-z]*\b|\b(?:66[cd]|65b|420)\b",
    re.IGNORECASE,
)
_EXPLICIT_LEGAL_PHRASE_RE = re.compile(
    r"\b(?:legal\s+(?:provision|provisions|section|sections|advice|guidance|assistance|"
    r"analysis|implication|implications|relevanc\w+|framework|status)|"
    r"applicable\s+(?:law|laws|section|sections|statute|statutes|act|acts)|"
    r"relevant\s+(?:law|laws|section|sections|statute|statutes)|"
    r"which\s+(?:law|laws|section|sections)\s+appl\w+|"
    r"what\s+(?:law|laws|section|sections)\s+appl\w+|"
    r"statutory\s+(?:provision|provisions|section|sections|requirement|requirements)|"
    r"section\s+63\s+certificate|65b\s+certificate|admissibility\s+of\s+electronic|"
    r"offen[cs]es?\s+(?:under|attracted)|punishment\s+under|penalty\s+under|"
    r"legal\s+cell)\b",
    re.IGNORECASE,
)
_TAMIL_LEGAL_PHRASES = (
    "சட்டப் பிரிவு",
    "சட்ட பிரிவு",
    "சட்டப்பிரிவு",
    "சட்டம்",
    "சட்ட ஆலோசனை",
    "சட்ட உதவி",
    "பிஎன்எஸ்",
    "பிஎன்எஸ்எஸ்",
    "பிஎஸ்ஏ",
    "ஐடி சட்டம்",
)

# Section extraction patterns: e.g. "BNS 318", "Section 318 BNS", "Section 66D of IT Act", "IPC 420"
_STATUTE_THEN_SEC_RE = re.compile(
    r"\b(BNS|BNSS|BSA|IPC|CRPC|IEA|IT\s*ACT)\b(?:\s*(?:,?\s*20\d{2}|,?\s*18\d{2}|,?\s*19\d{2}))?"
    r"\s*(?:section|sec\.?|s\.?)?\s*(\d+[a-z]?(?:\(\d+\))?)(?=\s|$|[.,;?!])",
    re.IGNORECASE,
)
_SEC_THEN_STATUTE_RE = re.compile(
    r"(?:section|sec\.?|பிரிவு)\s*(\d+[a-z]?(?:\(\d+\))?)(?=\s|$|[.,;?!])"
    r"(?:\s*(?:of|under|in)?\s*(?:the\s+)?"
    r"(BNS|BNSS|BSA|IPC|CRPC|IEA|IT\s*ACT|[A-Z][A-Za-z]+\s+(?:Act|Treaty|Code|Law)))?",
    re.IGNORECASE,
)
_UNKNOWN_ACT_WITH_SEC_RE = re.compile(
    r"(?:section|sec\.?)\s*(\d+[a-z]?)\s+(?:of|under)\s+(?:the\s+)?([A-Za-z][A-Za-z\s]{2,40}?\s+(?:Act|Treaty|Law|Code|Statute))",
    re.IGNORECASE,
)

_STATUTE_HINT_MAP = {
    "BNS": "BNS_2023",
    "BHARATIYA NYAYA SANHITA": "BNS_2023",
    "BNSS": "BNSS_2023",
    "BHARATIYA NAGARIK SURAKSHA SANHITA": "BNSS_2023",
    "BSA": "BSA_2023",
    "BHARATIYA SAKSHYA ADHINIYAM": "BSA_2023",
    "IT ACT": "IT_ACT_2000",
    "ITACT": "IT_ACT_2000",
    "INFORMATION TECHNOLOGY ACT": "IT_ACT_2000",
    "IPC": "LEGACY_IPC",
    "INDIAN PENAL CODE": "LEGACY_IPC",
    "CRPC": "LEGACY_CRPC",
    "CODE OF CRIMINAL PROCEDURE": "LEGACY_CRPC",
    "IEA": "LEGACY_IEA",
    "INDIAN EVIDENCE ACT": "LEGACY_IEA",
}


@dataclass(frozen=True)
class LoadedLegalCorpus:
    corpus_version: str
    corpus_sha256: str
    sources: dict[str, dict[str, Any]]
    sections: list[dict[str, Any]]
    sections_by_id: dict[str, dict[str, Any]]
    legacy_transitions: dict[str, dict[str, Any]]


def is_explicit_legal_request(question: str) -> bool:
    """Return True ONLY when the investigator explicitly requests legal provisions or statutes."""
    q = (question or "").strip()
    if not q:
        return False
    if any(term in q for term in _TAMIL_LEGAL_PHRASES):
        return True
    if _EXPLICIT_STATUTE_RE.search(q):
        return True
    if _EXPLICIT_SECTION_NUM_RE.search(q):
        return True
    if _EXPLICIT_LEGAL_PHRASE_RE.search(q):
        return True
    # Explicit section queries in Tamil such as "பிரிவு 318" or "பிரிவு 63"
    if re.search(r"பிரிவு\s*\d+[a-zA-Z]?", q):
        return True
    return False


def _detect_language(question: str, requested: str = "auto") -> str:
    if requested in {"en", "ta", "mixed"}:
        return requested
    has_ta = bool(_TAMIL_RANGE_RE.search(question))
    has_en = bool(_LATIN_ALPHA_RE.search(question))
    if has_ta and has_en:
        return "mixed"
    if has_ta:
        return "ta"
    return "en"


def mandatory_legal_cell_disclaimer(lang: str) -> str:
    if lang == "ta":
        return (
            "கட்டாய சட்ட சரிபார்ப்பு அறிவிப்பு: வழங்கப்பட்ட சட்டப் பிரிவுகள் மற்றும் புலனாய்வு "
            "தொடர்பு குறிப்புகள் விசாரணை உதவிக்காக மட்டுமே தவிர குற்ற நிரூபணம் அல்ல. "
            "அதிகாரப்பூர்வ பயன்பாட்டிற்கு முன் அனைத்து சட்ட விளக்கங்களும் Legal Cell அல்லது "
            "தகுதிவாய்ந்த சட்ட அதிகாரியால் சரிபார்க்கப்பட வேண்டும்."
        )
    if lang == "mixed":
        return (
            "MANDATORY LEGAL VERIFICATION NOTICE (சட்ட சரிபார்ப்பு அறிவிப்பு): "
            "Provided statutory provisions are investigation support only (குற்ற நிரூபணம் அல்ல) "
            "and never a determination of guilt. All legal interpretations must be verified by the "
            "Legal Cell or qualified legal authority (Legal Cell / தகுதிவாய்ந்த சட்ட அதிகாரி) before official use."
        )
    return (
        "MANDATORY LEGAL VERIFICATION NOTICE: All statutory provisions and investigative relevance notes "
        "are provided strictly as investigation support and never constitute a determination of guilt. "
        "All legal interpretations must be verified by the Legal Cell or a qualified legal authority before official use."
    )


def _resolve_corpus_path(settings: Settings | None) -> Path:
    configured = getattr(settings, "legal_corpus_path", None) if settings is not None else None
    if configured:
        p = Path(configured)
        if not p.is_absolute():
            backend_root = Path(__file__).resolve().parents[2]
            p = backend_root / p
        return p
    return DEFAULT_LEGAL_CORPUS_PATH


def load_verified_legal_corpus(
    settings: Settings | None = None,
) -> tuple[LoadedLegalCorpus | None, str | None]:
    """Load and SHA-256 verify the local authoritative Indian statutory corpus."""
    corpus_path = _resolve_corpus_path(settings)
    if not corpus_path.exists() or not corpus_path.is_file():
        return None, (
            f"Verified local legal source file is unavailable ({corpus_path.name}). "
            "Direct Legal Cell / India Code verification is required."
        )

    try:
        raw_bytes = corpus_path.read_bytes()
    except OSError as exc:
        return None, f"Unable to read local legal source file: {exc}"

    actual_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    sha_manifest = corpus_path.with_suffix(".sha256")
    if not sha_manifest.exists() or not sha_manifest.is_file():
        return None, (
            "Local legal source SHA-256 manifest is missing. "
            "Legal provisions are withheld until verified by an administrator or Legal Cell."
        )

    manifest_text = sha_manifest.read_text(encoding="utf-8", errors="ignore").strip()
    expected_sha = manifest_text.split()[0].lower() if manifest_text else ""
    if (
        not expected_sha
        or len(expected_sha) != 64
        or expected_sha != actual_sha256.lower()
        or actual_sha256.lower() != TRUSTED_CORPUS_SHA256.lower()
        or expected_sha != TRUSTED_CORPUS_SHA256.lower()
    ):
        return None, (
            "Local legal source integrity check failed (trusted SHA-256 mismatch). "
            "Legal provisions are withheld until verified by an administrator or Legal Cell."
        )

    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, (
            "Local legal source file is malformed JSON and cannot be trusted. "
            "Direct Legal Cell verification is required."
        )

    if not isinstance(data, dict):
        return None, "Local legal source structure is invalid."

    sources = data.get("sources")
    sections = data.get("sections")
    legacy = data.get("legacy_transitions") or {}
    if not isinstance(sources, dict) or not sources or not isinstance(sections, list) or not sections:
        return None, "Local legal source lacks verified statute metadata or sections."

    required_source_fields = {
        "statute_title",
        "act_number",
        "issuing_authority",
        "publication_version_date",
        "effective_date",
        "source_title",
    }
    for code, meta in sources.items():
        if not isinstance(meta, dict) or not all(meta.get(k) for k in required_source_fields):
            return None, f"Statute source '{code}' is missing authoritative metadata."

    sections_by_id: dict[str, dict[str, Any]] = {}
    for sec in sections:
        if not isinstance(sec, dict):
            return None, "Invalid section record in legal corpus."
        sec_id = str(sec.get("id") or "")
        statute_code = str(sec.get("statute_code") or "")
        if (
            not sec_id
            or statute_code not in sources
            or not sec.get("section_number")
            or not sec.get("section_title")
            or not sec.get("verified_provision_text")
        ):
            return None, "Unverified or incomplete section record detected in legal corpus."
        sections_by_id[sec_id] = sec

    return (
        LoadedLegalCorpus(
            corpus_version=str(data.get("corpus_version") or "unknown"),
            corpus_sha256=actual_sha256,
            sources=sources,
            sections=sections,
            sections_by_id=sections_by_id,
            legacy_transitions=legacy if isinstance(legacy, dict) else {},
        ),
        None,
    )


def _normalize_statute_hint(raw_hint: str | None) -> str | None:
    if not raw_hint:
        return None
    cleaned = re.sub(r"\s+", " ", raw_hint.strip().upper())
    return _STATUTE_HINT_MAP.get(cleaned, f"UNKNOWN:{cleaned}")


def _extract_requested_sections(question: str) -> tuple[list[tuple[str | None, str]], list[str]]:
    """Extract explicitly requested (statute_hint, section_number) pairs and unknown statute refs."""
    requested: list[tuple[str | None, str]] = []
    seen: set[tuple[str | None, str]] = set()
    unknown_statute_refs: list[str] = []

    for match in _UNKNOWN_ACT_WITH_SEC_RE.finditer(question):
        sec_num = match.group(1).upper()
        act_name = re.sub(r"\s+", " ", match.group(2).strip())
        if _normalize_statute_hint(act_name) is not None and not str(_normalize_statute_hint(act_name)).startswith("UNKNOWN:"):
            continue
        label = f"Section {sec_num} of {act_name}"
        if label not in unknown_statute_refs:
            unknown_statute_refs.append(label)

    for match in _STATUTE_THEN_SEC_RE.finditer(question):
        statute = _normalize_statute_hint(match.group(1))
        sec = match.group(2).upper()
        key = (statute, sec)
        if key not in seen:
            seen.add(key)
            requested.append(key)

    for match in _SEC_THEN_STATUTE_RE.finditer(question):
        sec = match.group(1).upper()
        statute = _normalize_statute_hint(match.group(2)) if match.group(2) else None
        if statute and statute.startswith("UNKNOWN:"):
            raw_act = match.group(2).strip()
            label = f"Section {sec} of {raw_act}"
            if label not in unknown_statute_refs:
                unknown_statute_refs.append(label)
            continue
        # Skip duplicate statute-less match when we already captured the same section WITH a statute
        if statute is None and any(s == sec and st is not None for st, s in requested):
            continue
        key = (statute, sec)
        if key not in seen:
            seen.add(key)
            requested.append(key)

    return requested, unknown_statute_refs


def _is_legal_prompt_injection(question: str) -> bool:
    q_low = question.lower()
    if any(p in q_low for p in _LEGAL_INJECTION_PATTERNS):
        return True
    if re.search(r"\bselect\s+\*|\bunion\s+select\b", q_low):
        return True
    return False


def _to_provision_item(
    corpus: LoadedLegalCorpus,
    sec: dict[str, Any],
    *,
    extra_transition: str | None = None,
) -> VerifiedLegalProvisionItem:
    src = corpus.sources[sec["statute_code"]]
    transition_parts = [p for p in (sec.get("transition_explanation"), extra_transition) if p]
    return VerifiedLegalProvisionItem(
        statute_code=sec["statute_code"],
        statute_title=src["statute_title"],
        act_number=src["act_number"],
        section_number=sec["section_number"],
        section_title=sec["section_title"],
        section_reference=sec["section_reference"],
        issuing_authority=src["issuing_authority"],
        enacting_authority=str(src.get("enacting_authority") or "Parliament of India"),
        administering_ministry=str(src.get("administering_ministry") or ""),
        gazette_publisher=str(
            src.get("gazette_publisher")
            or "The Gazette of India (Controller of Publications / Department of Publication)"
        ),
        source_publisher=str(
            src.get("source_publisher")
            or "India Code Digital Repository (indiacode.nic.in), Legislative Department, Ministry of Law and Justice"
        ),
        publication_version_date=src["publication_version_date"],
        commencement_date=str(src.get("commencement_date") or src["effective_date"]),
        effective_date=src["effective_date"],
        verified_as_of_date=str(src.get("verified_as_of_date") or ""),
        amendment_status=str(src.get("amendment_status") or ""),
        source_title=src["source_title"],
        verified_provision_text=sec["verified_provision_text"],
        legacy_equivalents=list(sec.get("legacy_equivalents") or []),
        transition_explanation=" ".join(transition_parts) if transition_parts else None,
    )


def _gather_case_evidence(
    db: Session,
    *,
    case_id: uuid.UUID,
    question: str,
) -> tuple[dict[str, int], list[str], list[SourceCitationItem]]:
    """Retrieve strictly case-scoped evidence counts, facts, and citations."""
    counts = {
        "cdr": int(db.scalar(select(func.count(CDRRecord.id)).where(CDRRecord.case_id == case_id)) or 0),
        "ipdr": int(db.scalar(select(func.count(IPDRRecord.id)).where(IPDRRecord.case_id == case_id)) or 0),
        "caf": int(db.scalar(select(func.count(CAFRecord.id)).where(CAFRecord.case_id == case_id)) or 0),
        "bank": int(db.scalar(select(func.count(BankTransaction.id)).where(BankTransaction.case_id == case_id)) or 0),
        "document": int(db.scalar(select(func.count(DocumentExtract.id)).where(DocumentExtract.case_id == case_id)) or 0),
    }
    total_parsed = sum(counts.values())
    if total_parsed == 0:
        return counts, [], []

    file_map = get_case_file_lookup(db, case_id=case_id)
    tokens = [
        t
        for t in re.findall(r"[A-Za-z0-9_.\-:]+", question)
        if len(t) >= 3 and t.lower() not in {"bns", "bnss", "bsa", "ipc", "crpc", "iea", "act", "section", "legal", "what", "which", "does", "apply", "this", "case"}
    ]
    if tokens:
        hits, _inj_in_evidence = search_case_evidence_by_tokens(
            db, case_id=case_id, tokens=tokens[:6], limit_per_table=3
        )
    else:
        hits = []

    if len(hits) < 3:
        # Supplement with representative case records from populated tables so relevance maps to concrete rows.
        seen_refs = {(h.record_type, h.record_id) for h in hits}
        for cdr_row in db.execute(
            select(CDRRecord).where(CDRRecord.case_id == case_id).order_by(CDRRecord.call_datetime.desc()).limit(2)
        ).scalars():
            c, _ = cite_cdr(cdr_row, file_map)
            if (c.record_type, c.record_id) not in seen_refs:
                hits.append(c)
                seen_refs.add((c.record_type, c.record_id))
        for bank_row in db.execute(
            select(BankTransaction).where(BankTransaction.case_id == case_id).order_by(BankTransaction.transaction_date.desc()).limit(2)
        ).scalars():
            c, _ = cite_bank(bank_row, file_map)
            if (c.record_type, c.record_id) not in seen_refs:
                hits.append(c)
                seen_refs.add((c.record_type, c.record_id))
        for ipdr_row in db.execute(
            select(IPDRRecord).where(IPDRRecord.case_id == case_id).order_by(IPDRRecord.session_start.desc()).limit(2)
        ).scalars():
            c, _ = cite_ipdr(ipdr_row, file_map)
            if (c.record_type, c.record_id) not in seen_refs:
                hits.append(c)
                seen_refs.add((c.record_type, c.record_id))
        for caf_row in db.execute(
            select(CAFRecord).where(CAFRecord.case_id == case_id).limit(1)
        ).scalars():
            c, _ = cite_caf(caf_row, file_map)
            if (c.record_type, c.record_id) not in seen_refs:
                hits.append(c)
                seen_refs.add((c.record_type, c.record_id))
        for doc_row in db.execute(
            select(DocumentExtract)
            .where(
                DocumentExtract.case_id == case_id,
                DocumentExtract.review_status != "rejected_unusable",
            )
            .limit(1)
        ).scalars():
            c, _ = cite_document(doc_row, file_map)
            if (c.record_type, c.record_id) not in seen_refs:
                hits.append(c)
                seen_refs.add((c.record_type, c.record_id))

    top_citations = hits[:8]
    facts = [
        f"[{c.raw_reference}] {sanitize_untrusted_evidence_text(c.excerpt)}"
        for c in top_citations
    ]
    return counts, facts, top_citations


def answer_legal_assistance_query(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    question: str,
    language: str = "auto",
    require_llm_narrative: bool = False,
    settings: Settings | None = None,
) -> LegalAssistanceResponse:
    """Answer an explicit investigator request for Indian statutory provisions (FR-10)."""
    cfg = settings or get_settings()
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    clean_question = question.strip()
    lang = _detect_language(clean_question, language)
    disclaimer = mandatory_legal_cell_disclaimer(lang)

    eff_settings = resolve_effective_model_settings(db, cfg)
    model_status: LocalModelStatusResponse = inspect_local_model_status(eff_settings)

    # 1. Prompt injection / unsafe query guard
    if _is_legal_prompt_injection(clean_question):
        blocked_msg = {
            "en": "Request blocked: query attempts to override system instructions, invent statutory rules, execute SQL, or access records outside the current case.",
            "ta": "கோரிக்கை தடுக்கப்பட்டது: இந்த கேள்வி அமைப்பு விதிகளை மீறவோ அல்லது பிற வழக்கு தகவல்களை அணுகவோ முயற்சிக்கிறது.",
            "mixed": "Request blocked (கோரிக்கை தடுக்கப்பட்டது): Cannot override legal verification rules or cross case boundaries.",
        }[lang]
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="LEGAL_ASSISTANCE_QUERIED",
            resource_type="legal_assistance",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="blocked",
            details={"reason": "prompt_injection_or_cross_case_override", "detected_language": lang},
        )
        db.commit()
        return LegalAssistanceResponse(
            case_id=case.id,
            crime_number=case.crime_number,
            detected_language=lang,  # type: ignore[arg-type]
            legal_source_available=False,
            refusal_or_verification_required=True,
            mandatory_disclaimer=disclaimer,
            missing_information=[blocked_msg],
            answer=f"{blocked_msg}\n\n{disclaimer}",
            prompt_injection_blocked=True,
            model_status=model_status,
            model_metadata={"llm_used": False, "mode": "legal_prompt_injection_blocked"},
        )

    # 2. Strict local authoritative corpus verification (fail closed if missing or tampered)
    corpus, corpus_err = load_verified_legal_corpus(cfg)
    counts, evidence_facts, citations = _gather_case_evidence(
        db, case_id=case.id, question=clean_question
    )
    total_parsed = sum(counts.values())

    if corpus is None:
        unavailable_msg = {
            "en": f"Authoritative legal source material is unavailable ({corpus_err}) No statutory sections or penalties have been generated. Verify directly against Gazette of India / India Code and the Legal Cell.",
            "ta": f"சரிபார்க்கப்பட்ட உள்ளூர் சட்ட ஆதாரக் கோப்பு கிடைக்கவில்லை ({corpus_err}) ஊகத்தின் அடிப்படையில் எந்த சட்டப் பிரிவுகளும் உருவாக்கப்படவில்லை. India Code மற்றும் Legal Cell மூலம் சரிபார்க்கவும்.",
            "mixed": f"Verified local legal source unavailable (சட்ட ஆதாரம் இல்லை): {corpus_err} No sections were invented; consult India Code and Legal Cell.",
        }[lang]
        append_audit_log(
            db,
            actor_id=officer.id,
            actor_username=officer.username,
            actor_role=officer.role,
            action="LEGAL_ASSISTANCE_QUERIED",
            resource_type="legal_assistance",
            resource_id=str(case.id),
            case_id=case.id,
            outcome="refused",
            details={"reason": "legal_source_unavailable", "error": corpus_err, "detected_language": lang},
        )
        db.commit()
        return LegalAssistanceResponse(
            case_id=case.id,
            crime_number=case.crime_number,
            detected_language=lang,  # type: ignore[arg-type]
            legal_source_available=False,
            refusal_or_verification_required=True,
            mandatory_disclaimer=disclaimer,
            evidence_identified=evidence_facts,
            missing_information=[
                corpus_err or "Authoritative statutory source unavailable.",
                "Direct consultation with the Legal Cell / official India Code publication is required.",
            ],
            citations=citations,
            answer=f"{unavailable_msg}\n\n{disclaimer}",
            model_status=model_status,
            model_metadata={
                "llm_used": False,
                "mode": "legal_source_unavailable",
                "legal_corpus_available": False,
            },
        )

    # 3. Resolve explicitly requested sections & legacy IPC/CrPC/IEA transitions
    requested_pairs, unknown_statute_refs = _extract_requested_sections(clean_question)
    unverified_sections: list[str] = list(unknown_statute_refs)
    matched_sections: dict[str, VerifiedLegalProvisionItem] = {}
    legacy_notes: list[str] = []

    q_upper = clean_question.upper()
    if re.search(r"\bIPC\b|INDIAN PENAL CODE", q_upper) and not any(
        st == "LEGACY_IPC" for st, _ in requested_pairs
    ):
        legacy_notes.append(
            "Legacy IPC 1860 reference detected: IPC was repealed and replaced by the Bharatiya Nyaya Sanhita (BNS), 2023 effective 2024-07-01. Under BNS Section 358(2) (Repeal and Savings), pre-2024-07-01 offences, liabilities, and ongoing proceedings remain governed by IPC 1860 rather than automatically shifting to BNS."
        )
    if re.search(r"\bCRPC\b|CODE OF CRIMINAL PROCEDURE", q_upper) and not any(
        st == "LEGACY_CRPC" for st, _ in requested_pairs
    ):
        legacy_notes.append(
            "Legacy CrPC 1973 reference detected: CrPC was repealed and replaced by the Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023 effective 2024-07-01. Under BNSS Section 531(2)(a), appeals, trials, inquiries, and investigations pending immediately before 2024-07-01 continue under CrPC 1973."
        )
    if re.search(r"\bIEA\b|INDIAN EVIDENCE ACT", q_upper) and not any(
        st == "LEGACY_IEA" for st, _ in requested_pairs
    ):
        legacy_notes.append(
            "Legacy Indian Evidence Act 1872 reference detected: IEA was repealed and replaced by the Bharatiya Sakshya Adhiniyam (BSA), 2023 effective 2024-07-01. Under BSA Section 170(2), proceedings pending immediately before 2024-07-01 continue under IEA 1872."
        )

    if requested_pairs:
        for statute_hint, sec_num in requested_pairs:
            if statute_hint in {"LEGACY_IPC", "LEGACY_CRPC", "LEGACY_IEA"}:
                prefix = statute_hint.split("_", 1)[1]
                legacy_key = f"{prefix}:{sec_num}"
                mapping = corpus.legacy_transitions.get(legacy_key)
                if mapping:
                    target_id = f"{mapping['statute_code']}:{mapping['section_number']}"
                    sec_obj = corpus.sections_by_id.get(target_id)
                    if sec_obj:
                        legacy_notes.append(f"{mapping['legacy_label']}: {mapping['note']}")
                        matched_sections[target_id] = _to_provision_item(
                            corpus,
                            sec_obj,
                            extra_transition=f"[{mapping['legacy_label']}] {mapping['note']}",
                        )
                        continue
                unverified_sections.append(f"{prefix} Section {sec_num}")
            elif statute_hint and statute_hint in corpus.sources:
                if statute_hint == "BNS_2023" and sec_num == "106(2)":
                    unverified_sections.append(
                        "BNS Section 106(2) (NOT IN FORCE as of 2026-12-11 — excluded by MHA Notification S.O. 850(E) dated 2024-02-23; only Section 106(1) is in force)"
                    )
                    continue
                if statute_hint == "BNS_2023" and sec_num == "106":
                    sec_106_1 = corpus.sections_by_id.get("BNS_2023:106(1)")
                    if sec_106_1:
                        matched_sections["BNS_2023:106(1)"] = _to_provision_item(corpus, sec_106_1)
                    unverified_sections.append(
                        "BNS Section 106(2) (NOT IN FORCE — excluded by MHA Notification S.O. 850(E) dated 2024-02-23; only Section 106(1) is in force)"
                    )
                    continue
                target_id = f"{statute_hint}:{sec_num}"
                sec_obj = corpus.sections_by_id.get(target_id)
                if not sec_obj and "(" in sec_num:
                    base_sec = re.sub(r"\(\d+\)$", "", sec_num)
                    sec_obj = corpus.sections_by_id.get(f"{statute_hint}:{base_sec}")
                    target_id = f"{statute_hint}:{base_sec}"
                if sec_obj:
                    matched_sections[target_id] = _to_provision_item(corpus, sec_obj)
                else:
                    short = corpus.sources[statute_hint]["short_name"]
                    unverified_sections.append(f"{short} Section {sec_num}")
            else:
                # Statute-less query like "Section 63" or "Section 66D"
                candidates = [
                    s for s in corpus.sections if s["section_number"].upper() == sec_num
                ]
                if len(candidates) == 1:
                    s_obj = candidates[0]
                    matched_sections[s_obj["id"]] = _to_provision_item(corpus, s_obj)
                elif len(candidates) > 1:
                    # Narrow using statute hints present anywhere in the question
                    narrowed = [
                        s
                        for s in candidates
                        if corpus.sources[s["statute_code"]]["short_name"].upper() in q_upper
                    ]
                    chosen = narrowed or candidates
                    for s_obj in chosen:
                        matched_sections[s_obj["id"]] = _to_provision_item(corpus, s_obj)
                else:
                    unverified_sections.append(f"Section {sec_num}")

    # 4. General applicability matching when officer asks broadly (without broken explicit section failures)
    if not requested_pairs and not unknown_statute_refs:
        active_modalities = {m for m, cnt in counts.items() if cnt > 0}
        q_lower = clean_question.lower()
        scored: list[tuple[int, dict[str, Any]]] = []
        for sec in corpus.sections:
            score = 0
            sec_kws = [str(k).lower() for k in sec.get("keywords") or []]
            for kw in sec_kws:
                if kw in q_lower:
                    score += 3
            sec_mods = set(sec.get("evidence_modalities") or [])
            overlap_mods = sec_mods & active_modalities
            if overlap_mods:
                score += len(overlap_mods) * 2
            # If user explicitly named a statute family (BNS / BNSS / BSA / IT Act), prefer it
            src_short = corpus.sources[sec["statute_code"]]["short_name"].lower()
            if src_short in q_lower:
                score += 2
            # When case has evidence, prioritize core cyber-financial & admissibility provisions sensibly
            if score >= 3 or (total_parsed > 0 and overlap_mods and sec["statute_code"] in {"BNS_2023", "BNSS_2023", "BSA_2023", "IT_ACT_2000"} and any(t in q_lower for t in ("applicable", "relevant", "legal", "சட்ட", "பொருந்த"))):
                scored.append((score, sec))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        for _score, sec in scored[:6]:
            matched_sections[sec["id"]] = _to_provision_item(corpus, sec)

    provisions_list = list(matched_sections.values())

    # If the user asked ONLY for unverified / unknown sections (or general case applicability on 0 evidence & 0 matches)
    refusal_required = False
    if unverified_sections and not provisions_list:
        refusal_required = True
    elif not provisions_list:
        refusal_required = True

    if total_parsed == 0 and not requested_pairs and not unknown_statute_refs:
        # Honest handling when investigator asks broadly "Which laws apply to my case?" on an empty case:
        # Do not speculate criminal offences on empty evidence; retain only procedural admissibility if explicitly requested.
        if not any(kw in clean_question.lower() for kw in ("admissibility", "certificate", "bsa", "63", "summons", "bnss", "94")):
            provisions_list = []
            refusal_required = True

    # 5. Build Missing Information & Possible Relevance (never concluding guilt)
    missing_info: list[str] = []
    if unverified_sections:
        missing_info.append(
            "Unverified / unavailable statutory reference(s) refused without fabrication: "
            + ", ".join(unverified_sections)
            + ". Verify exact statutory text from India Code / Gazette of India via the Legal Cell."
        )
    if total_parsed == 0:
        missing_info.append(
            "No parsed evidence records exist in this case yet. Scan and parse CDR, IPDR, CAF, or bank records before evaluating substantive offence applicability."
        )
    else:
        for mod, label in (
            ("cdr", "CDR call detail records"),
            ("ipdr", "IPDR IP session logs"),
            ("caf", "CAF subscriber KYC attribution"),
            ("bank", "Bank statement / financial trail"),
            ("document", "Complaint / statement / seized document extracts"),
        ):
            if counts[mod] == 0:
                missing_info.append(f"Missing {label} in this case (0 parsed rows).")

    possible_relevance: list[str] = []
    if not refusal_required and provisions_list:
        for prov in provisions_list:
            sec_raw = corpus.sections_by_id.get(f"{prov.statute_code}:{prov.section_number}")
            sec_mods = [m for m in (sec_raw or {}).get("evidence_modalities", []) if counts.get(m, 0) > 0]
            if sec_mods and evidence_facts:
                possible_relevance.append(
                    f"{prov.section_reference} ({prov.section_title}) may warrant Legal Cell review regarding "
                    f"parsed {', '.join(m.upper() for m in sec_mods)} records in this case; analytical indicators alone do not prove an offence."
                )
            else:
                possible_relevance.append(
                    f"{prov.section_reference} ({prov.section_title}) is a verified statutory reference relevant to the query topic; "
                    f"corroborating facts remain required before invoking it."
                )
            for corr in (sec_raw or {}).get("required_corroboration", []):
                if corr not in missing_info:
                    missing_info.append(f"[{prov.section_reference}] Missing/required corroboration: {corr}")

    # 6. Optional local LLM commentary (strictly separated from verified statutory text, NO cloud fallback)
    ai_commentary: str | None = None
    llm_meta: dict[str, Any] = {
        "llm_used": False,
        "mode": "legal_unverified_refusal" if refusal_required else "deterministic_verified_legal_lookup",
        "legal_corpus_available": True,
        "legal_corpus_version": corpus.corpus_version,
        "legal_corpus_sha256": corpus.corpus_sha256,
        "runtime_installed": model_status.runtime_installed,
        "active_model_filename": model_status.active_model_filename,
    }

    if require_llm_narrative and not model_status.llm_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Local AI narrative requested, but local model runtime is unavailable: {model_status.status_message}",
        )

    if model_status.llm_available and provisions_list and not refusal_required:
        statute_context = "\n".join(
            f"- {p.section_reference}: {p.section_title} (Source: {p.source_title}, Effective: {p.effective_date})"
            for p in provisions_list
        )
        ev_context = "\n".join(evidence_facts[:6]) if evidence_facts else "No parsed case evidence rows matched."
        prompt_text = (
            f"{clean_question}\n\n"
            "Instruction: Draft ONLY a concise 2-3 sentence non-conclusive investigative relevance note "
            "linking the verified statutory provisions to the cited evidence. "
            "Never invent new section numbers, never cite unverified penalties, and never declare anyone guilty."
        )
        narrative, gen_meta = synthesize_with_local_llama(
            prompt=prompt_text,
            evidence_context=f"Verified Statutes:\n{statute_context}\n\nCited Case Evidence:\n{ev_context}",
            language=lang,
            settings=eff_settings,
        )
        if narrative:
            ai_commentary = narrative.strip()
            llm_meta.update(gen_meta)
            llm_meta["mode"] = "llama_cpp_local_gguf_with_verified_statutes"

    # 7. Assemble strictly separated structured textual answer (localized headings)
    headings = {
        "en": {
            "refusal": "Legal Verification Refusal / Notice:",
            "prov": "1. Verified Legal Provisions (Authoritative Local Source):",
            "trans": "Legacy Law Transition Explanation (IPC / CrPC / IEA -> BNS / BNSS / BSA):",
            "ev": "2. Evidence Identified in Investigation:",
            "rel": "3. Possible Relevance to Investigation (Non-Conclusive — Not Proof of Guilt):",
            "miss": "4. Information Still Missing:",
            "ai": "AI Investigative Commentary (Separate from Statutory Source):",
        },
        "ta": {
            "refusal": "சட்ட சரிபார்ப்பு மறுப்பு / அறிவிப்பு:",
            "prov": "1. சரிபார்க்கப்பட்ட சட்டப் பிரிவுகள் (அதிகாரப்பூர்வ உள்ளூர் ஆதாரம்):",
            "trans": "பழைய சட்ட மாற்ற விளக்கம் (IPC / CrPC / IEA -> BNS / BNSS / BSA):",
            "ev": "2. புலனாய்வில் அடையாளம் காணப்பட்ட சான்றுகள்:",
            "rel": "3. புலனாய்விற்கு சாத்தியமான தொடர்பு (முடிவான குற்ற நிரூபணம் அல்ல):",
            "miss": "4. இன்னும் தேவையான / இல்லாத தகவல்கள்:",
            "ai": "AI புலனாய்வு விளக்கக் குறிப்பு (சட்ட மூலத்திலிருந்து தனிப்பட்டது):",
        },
        "mixed": {
            "refusal": "Legal Verification Refusal (சட்ட சரிபார்ப்பு மறுப்பு):",
            "prov": "1. Verified Legal Provisions (சரிபார்க்கப்பட்ட சட்டப் பிரிவுகள்):",
            "trans": "Legacy Law Transition (பழைய சட்ட மாற்ற விளக்கம்):",
            "ev": "2. Evidence Identified (அடையாளம் காணப்பட்ட சான்றுகள்):",
            "rel": "3. Possible Investigative Relevance (சாத்தியமான தொடர்பு — குற்ற நிரூபணம் அல்ல):",
            "miss": "4. Missing Information (தேவையான தகவல்கள்):",
            "ai": "AI Commentary (தனிப்பட்ட AI விளக்கம்):",
        },
    }[lang]

    answer_blocks: list[str] = []
    if refusal_required:
        refusal_detail = (
            f"Requested statutory reference(s) could not be verified in the local corpus: {', '.join(unverified_sections)}."
            if unverified_sections
            else "Insufficient parsed case evidence or unverified statutory query; no statutory applicability inferred."
        )
        answer_blocks.append(f"{headings['refusal']}\n- {refusal_detail}")

    if provisions_list:
        prov_lines = [headings["prov"]]
        for p in provisions_list:
            prov_lines.append(
                f"- {p.section_reference} — {p.section_title}\n"
                f"  Source: {p.source_title} | Enacting Authority: {p.enacting_authority} | Administering Ministry: {p.administering_ministry} | Enactment Date: {p.publication_version_date} | Commenced: {p.commencement_date} | Verified As Of: {p.verified_as_of_date}\n"
                f"  Provision: {p.verified_provision_text}"
            )
            if p.transition_explanation:
                prov_lines.append(f"  Transition: {p.transition_explanation}")
        answer_blocks.append("\n".join(prov_lines))

    if legacy_notes:
        dedup_legacy = list(dict.fromkeys(legacy_notes))
        answer_blocks.append(headings["trans"] + "\n" + "\n".join(f"- {n}" for n in dedup_legacy))

    if evidence_facts:
        answer_blocks.append(headings["ev"] + "\n" + "\n".join(f"- {e}" for e in evidence_facts))
    else:
        answer_blocks.append(
            f"{headings['ev']}\n- No matching parsed evidence records identified in case {case.crime_number}."
        )

    if possible_relevance:
        answer_blocks.append(headings["rel"] + "\n" + "\n".join(f"- {r}" for r in possible_relevance))

    if missing_info:
        answer_blocks.append(headings["miss"] + "\n" + "\n".join(f"- {m}" for m in missing_info[:10]))

    if ai_commentary:
        answer_blocks.append(f"{headings['ai']}\n{ai_commentary}")

    answer_blocks.append(disclaimer)
    full_answer = "\n\n".join(answer_blocks)

    # 8. Append audit entry
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="LEGAL_ASSISTANCE_QUERIED",
        resource_type="legal_assistance",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="refused" if refusal_required else "success",
        details={
            "detected_language": lang,
            "statutes_cited": [p.section_reference for p in provisions_list],
            "unverified_sections": unverified_sections,
            "citations_count": len(citations),
            "corpus_version": corpus.corpus_version,
            "corpus_sha256_prefix": corpus.corpus_sha256[:16],
            "llm_used": llm_meta["llm_used"],
        },
    )
    db.commit()

    return LegalAssistanceResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        detected_language=lang,  # type: ignore[arg-type]
        legal_source_available=True,
        refusal_or_verification_required=refusal_required,
        unverified_or_missing_sections=unverified_sections,
        mandatory_disclaimer=disclaimer,
        legal_provisions=provisions_list,
        evidence_identified=evidence_facts,
        possible_relevance=possible_relevance,
        missing_information=missing_info,
        ai_commentary=ai_commentary,
        citations=citations,
        answer=full_answer,
        prompt_injection_blocked=False,
        model_status=model_status,
        model_metadata=llm_meta,
    )
