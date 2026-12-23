"""Tests for free-tier Groq hosted LLM integration (synthetic Judge Demo only)."""

from __future__ import annotations

import uuid
from datetime import date
from unittest.mock import patch

from sqlalchemy.orm import sessionmaker

from app.ai.chat_service import ask_investigation_chat
from app.ai.hosted_llm import is_synthetic_demo_case
from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_cached_engine
from app.models.case import Case, CaseStatus
from app.models.evidence import EvidenceCategory, EvidenceFile, EvidenceProcessingStatus
from app.models.evidence_records import CDRRecord
from app.models.user import User, UserRole


def _setup_case_and_user(tmp_path, *, crime_number: str, username: str):
    db_url = f"sqlite:///{tmp_path / 'groq_test.db'}"
    engine = get_cached_engine(db_url)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    officer = User(
        username=username,
        full_name="Test Officer",
        role=UserRole.INVESTIGATING_OFFICER,
        password_hash=hash_password("TestPass@2026"),
        is_active=True,
    )
    db.add(officer)
    db.flush()

    case = Case(
        crime_number=crime_number,
        title="Synthetic Test Case",
        description="Test description",
        police_station="Cyber PS",
        district="Chennai",
        incident_date=date(2026, 12, 1),
        status=CaseStatus.IN_PROGRESS,
        assigned_officer_id=officer.id,
        created_by_id=officer.id,
    )
    db.add(case)
    db.flush()

    ev = EvidenceFile(
        case_id=case.id,
        original_filename="cdr.csv",
        relative_path="cdr.csv",
        file_extension=".csv",
        file_size_bytes=128,
        sha256_hash="a" * 64,
        detected_category=EvidenceCategory.CDR,
        confirmed_category=EvidenceCategory.CDR,
        processing_status=EvidenceProcessingStatus.PARSED,
    )
    db.add(ev)
    db.flush()

    cdr = CDRRecord(
        case_id=case.id,
        evidence_file_id=ev.id,
        source_row_number=2,
        source_sha256_hash="a" * 64,
        calling_number="9884455667",
        called_number="9840011223",
        call_type="INCOMING",
        duration_seconds=245,
        raw_reference="uploads/cdr.csv:row:2",
    )
    db.add(cdr)
    db.commit()
    return db, case, officer


class _FakeResponse:
    def __init__(self, status_code: int, body: dict):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


def test_groq_only_transmits_for_synthetic_demo_and_never_leaks_key(tmp_path):
    db, demo_case, demo_user = _setup_case_and_user(
        tmp_path, crime_number="FIR-UPI-2026-DEMO-123456", username="judge@cybersleuth.ai"
    )
    real_case = Case(
        crime_number="FIR-2026-REAL-999",
        title="Real Case",
        description="Real",
        police_station="Cyber PS",
        district="Chennai",
        incident_date=date(2026, 12, 1),
        status=CaseStatus.IN_PROGRESS,
        assigned_officer_id=demo_user.id,
    )
    assert is_synthetic_demo_case(demo_case, demo_user) is True
    assert is_synthetic_demo_case(real_case, demo_user) is False

    secret_key = "gsk_test_super_secret_do_not_leak"
    cfg = Settings(
        groq_api_key=secret_key,
        groq_model="qwen/qwen3.8-27b",
        local_models_dir=tmp_path / "no_models",
    )

    class _MockClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, json=None):
            assert "api.groq.com" in url
            assert headers["Authorization"] == f"Bearer {secret_key}"
            return _FakeResponse(
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "content": "Based on [uploads/cdr.csv:row:2], caller 9884455667 contacted 9840011223 for 245s."
                            }
                        }
                    ]
                },
            )

    with patch("app.ai.hosted_llm.httpx.Client", _MockClient):
        res = ask_investigation_chat(
            db,
            case_id=demo_case.id,
            officer=demo_user,
            question="Who is the most frequent contact?",
            settings=cfg,
        )

    assert res.model_metadata["llm_used"] is True
    assert res.model_metadata["provider"] == "groq_free"
    assert res.model_metadata["mode"] == "hosted_free_llm"
    assert secret_key not in str(res.model_metadata)
    assert secret_key not in res.answer
    assert "9884455667" in res.answer
    db.close()


def test_groq_quota_429_falls_back_to_deterministic_and_never_claims_llm(tmp_path):
    db, demo_case, demo_user = _setup_case_and_user(
        tmp_path, crime_number="FIR-UPI-2026-DEMO-777777", username="judge_demo_1"
    )
    cfg = Settings(
        groq_api_key="gsk_test_key",
        groq_model="qwen/qwen3.8-27b",
        local_models_dir=tmp_path / "no_models",
    )

    class _Mock429Client:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **kw):
            return _FakeResponse(429, {"error": {"message": "Rate limit exceeded"}})

    with patch("app.ai.hosted_llm.httpx.Client", _Mock429Client):
        res = ask_investigation_chat(
            db,
            case_id=demo_case.id,
            officer=demo_user,
            question="Show frequent contacts",
            settings=cfg,
        )

    assert res.model_metadata["llm_used"] is False
    assert res.model_metadata["quota_exhausted"] is True
    assert res.model_metadata["mode"] == "deterministic_evidence_retrieval"
    assert "9884455667" in res.answer
    db.close()
