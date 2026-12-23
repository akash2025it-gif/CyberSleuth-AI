"""Optional free-tier Groq LLM synthesis strictly restricted to synthetic Judge Demo cases."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings
from app.models.case import Case
from app.models.user import User

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_DEMO_EMAIL = "judge@cybersleuth.ai"


def is_synthetic_demo_case(case: Case, officer: User) -> bool:
    """Allow external free-tier LLM only for synthetic Judge Demo cases, never real case data."""
    crime_upper = (case.crime_number or "").upper()
    username_lower = (officer.username or "").lower()
    is_demo_case = crime_upper.startswith("FIR-UPI-2026-DEMO")
    is_demo_officer = (
        username_lower.startswith("judge_") or username_lower == DEFAULT_DEMO_EMAIL
    )
    return is_demo_case and is_demo_officer


def synthesize_with_groq_free(
    *,
    prompt: str,
    evidence_context: str,
    language: str,
    conversation_context: str = "",
    deterministic_summary: str = "",
    settings: Settings,
) -> tuple[str | None, dict[str, Any]]:
    """Call Groq OpenAI-compatible chat endpoint for synthetic Judge Demo narrative synthesis."""
    api_key = (settings.groq_api_key or "").strip()
    model_id = (settings.groq_model or "qwen/qwen3.8-27b").strip()
    base_meta: dict[str, Any] = {
        "llm_used": False,
        "provider": "groq_free",
        "mode": "deterministic_evidence_retrieval",
        "model_filename": model_id,
        "offline_only": False,
        "quota_exhausted": False,
        "reason": None,
    }
    if not api_key:
        base_meta["reason"] = "Hosted AI key not configured; showing case-record analysis."
        return None, base_meta
    if not evidence_context.strip():
        base_meta["reason"] = "No cited evidence context available for LLM synthesis."
        return None, base_meta

    lang_rule = {
        "ta": "Respond in clear Tamil with exact English/numeric identifiers, amounts, timestamps, and [file:row] citations.",
        "mixed": "Respond in clear Tamil-English (Tanglish) with exact numbers, timestamps, and [file:row] citations.",
    }.get(
        language,
        "Respond in clear, professional police-investigation English with exact numbers, timestamps, and [file:row] citations.",
    )

    system_prompt = (
        "You are CyberSleuth AI, a police cybercrime investigation assistant operating on synthetic demonstration data. "
        f"{lang_rule} "
        "STRICT RULES: "
        "1. Rely ONLY on the Deterministic Case Summary and Cited Evidence below. "
        "2. Never invent phone numbers, names, amounts, timestamps, or citations. "
        "3. Never declare any individual guilty; frame patterns as investigative indicators requiring officer verification. "
        "4. Keep the explanation concise (3-5 sentences) and directly answer the officer's question."
    )

    user_parts = []
    if conversation_context.strip():
        user_parts.append(f"Prior Case Conversation:\n{conversation_context.strip()}")
    if deterministic_summary.strip():
        user_parts.append(f"Deterministic Case Summary:\n{deterministic_summary.strip()}")
    user_parts.append(f"Cited Evidence Records:\n{evidence_context.strip()}")
    user_parts.append(f"Officer Question: {prompt.strip()}")

    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ],
        "temperature": 0.1,
        "max_tokens": 320,
    }

    try:
        with httpx.Client(timeout=float(settings.groq_timeout_seconds)) as client:
            resp = client.post(
                GROQ_CHAT_COMPLETIONS_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code == 429:
            base_meta["quota_exhausted"] = True
            base_meta["reason"] = "Free AI quota temporarily reached; showing case-record analysis."
            return None, base_meta
        if resp.status_code in (401, 403):
            base_meta["reason"] = "Hosted AI service authentication failed; showing case-record analysis."
            return None, base_meta
        if resp.status_code >= 400:
            base_meta["reason"] = f"Hosted AI service unavailable (HTTP {resp.status_code}); showing case-record analysis."
            return None, base_meta

        data = resp.json()
        choices = data.get("choices") or []
        text = ((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
        if not text:
            base_meta["reason"] = "Hosted AI returned an empty response; showing case-record analysis."
            return None, base_meta

        return text, {
            "llm_used": True,
            "provider": "groq_free",
            "mode": "hosted_free_llm",
            "model_filename": model_id,
            "offline_only": False,
            "quota_exhausted": False,
            "reason": None,
        }
    except httpx.TimeoutException:
        base_meta["reason"] = "Hosted AI request timed out; showing case-record analysis."
        return None, base_meta
    except Exception:
        base_meta["reason"] = "Hosted AI service temporarily unreachable; showing case-record analysis."
        return None, base_meta
