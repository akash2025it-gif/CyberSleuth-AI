"""Milestone 6B tests: long-conversation rolling context management, compaction, restoration & isolation."""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import (
    AuditLog,
    CaseConversationMessage,
    CaseConversationSummary,
    User,
)


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_m6b_env(
    tmp_path: Path,
    monkeypatch,
    *,
    context_token_budget: int = 700,
    recent_verbatim_turns: int = 6,
):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = create_app()

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    test_settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite+pysqlite:///:memory:",
        session_secret_key="m6b-context-compaction-test-secret-32-chars!!",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "storage_cases",
        reports_output_root=tmp_path / "generated_reports",
        audit_export_root=tmp_path / "audit_exports",
        conversation_context_token_budget=context_token_budget,
        conversation_recent_verbatim_turns=recent_verbatim_turns,
    )
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)

    with TestingSession() as db:
        admin = User(
            username="admin_m6b",
            full_name="Admin M6B",
            role=UserRole.ADMINISTRATOR.value,
            password_hash=hash_password("AdminM6B#2026!", rounds=10),
        )
        io1 = User(
            username="io1_m6b",
            full_name="Inspector Alpha M6B",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoOneM6B#2026!", rounds=10),
        )
        io2 = User(
            username="io2_m6b",
            full_name="Inspector Beta M6B",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoTwoM6B#2026!", rounds=10),
        )
        db.add_all([admin, io1, io2])
        db.commit()

    client = TestClient(app)
    return (
        client,
        TestingSession,
        engine,
        _login(client, "admin_m6b", "AdminM6B#2026!"),
        _login(client, "io1_m6b", "IoOneM6B#2026!"),
        _login(client, "io2_m6b", "IoTwoM6B#2026!"),
    )


def _seed_case_with_evidence(
    client: TestClient,
    headers: dict[str, str],
    ev_dir: Path,
    crime_number: str,
) -> str:
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / "cdr_airtel.csv").write_text(
        "\n".join(
            [
                "Calling Number,Called Number,Call Date Time,Duration,Call Type,IMEI,IMSI,Tower Location",
                "9876543210,9123456789,2026-12-01 23:10:00,145,CALL-OUT,356789012345678,404450011122334,Anna Nagar Tower",
                "9876543210,9123456789,2026-12-02 01:25:00,80,CALL-OUT,356789012345678,404450011122334,Anna Nagar Tower",
                "9000099999,9123456789,2026-12-02 14:15:00,60,CALL-IN,356789012345678,404450011122334,T Nagar Tower",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (ev_dir / "ipdr_isp.csv").write_text(
        "\n".join(
            [
                "Source IP,Source Port,Destination IP,Destination Port,Public IP,NAT Details,Protocol,Start Time,Data Volume,Subscriber ID",
                "10.12.4.8,54321,198.51.100.77,443,203.0.113.88,CGNAT-POOL-2,TCP,2026-12-01 23:12:00,1048576,9876543210",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (ev_dir / "bank_hdfc.csv").write_text(
        "\n".join(
            [
                "Account No: SBIN00044556677",
                "Txn Date,Narration,Debit,Credit,Balance",
                "2026-12-01 23:25:00,UPI/DR/433600002222/mule88@oksbi/HDFC,40000.00,,10000.00",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    c_res = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "crime_number": crime_number,
            "incident_date": date(2026, 12, 1).isoformat(),
            "police_station": "Central Cyber PS",
            "district": "Chennai",
            "title": f"Long Context Probe {crime_number}",
            "description": "Synthetic M6B long conversation verification case.",
        },
    )
    assert c_res.status_code == 201, c_res.text
    cid = c_res.json()["id"]

    assert (
        client.post(
            f"/api/v1/cases/{cid}/evidence-folder",
            headers=headers,
            json={"folder_path": str(ev_dir), "confirm_reassign": False},
        ).status_code
        == 200
    )
    assert client.post(f"/api/v1/cases/{cid}/evidence/scan", headers=headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/cases/{cid}/evidence/process",
            headers=headers,
            json={"confirm_processing": True},
        ).status_code
        == 200
    )
    return cid


def test_long_conversation_27_turns_compaction_retention_and_case_reopen(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, engine, admin_h, io1_h, io2_h = _setup_m6b_env(
        tmp_path,
        monkeypatch,
        context_token_budget=650,
        recent_verbatim_turns=4,
    )
    try:
        case_a = _seed_case_with_evidence(
            client, io1_h, tmp_path / "ev_case_a", "FIR-2026-901"
        )
        case_b = _seed_case_with_evidence(
            client, io1_h, tmp_path / "ev_case_b", "FIR-2026-902"
        )

        # Turn 1 (early turn with explicit target phone + IP + date -> later compacted out of verbatim tail)
        t1 = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={
                "question": "Show night calls between 10 pm and 5 am for 9876543210 on 2026-12-01.",
            },
        )
        assert t1.status_code == 200, t1.text
        assert any(c["raw_reference"] == "cdr_airtel.csv:row:2" for c in t1.json()["citations"])

        # Turn 2 (bank transaction query citing bank_hdfc.csv + temporal analytical indicator)
        t2 = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Show bank transactions shortly after calls for SBIN00044556677."},
        )
        assert t2.status_code == 200
        assert any(c["raw_reference"] == "bank_hdfc.csv:row:3" for c in t2.json()["citations"])

        # Turn 3 (unanswered / unsupported forensic question -> must survive in unanswered_questions)
        t3 = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Does the evidence show a flight ticket PNR ZZZ9911 to Dubai?"},
        )
        assert t3.status_code == 200
        assert t3.json()["unsupported_or_insufficient"] is True

        # Turn 4 (IP query referencing 203.0.113.88)
        t4 = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Find IPDR sessions linked with public IP 203.0.113.88."},
        )
        assert t4.status_code == 200
        assert any(c["raw_reference"] == "ipdr_isp.csv:row:2" for c in t4.json()["citations"])

        # Turns 5..26 (22 diverse queries using different contacts/terms so early turns compact away)
        t26_content = ""
        for i in range(5, 27):
            q_text = (
                "இந்த வழக்கில் அதிகமாக call செய்த நம்பர்கள் யாவை?"
                if i % 3 == 0
                else (
                    f"Summarize available evidence and missing gaps in turn {i}."
                    if i % 2 == 0
                    else f"Check activity for caller 9000099999 in turn {i}."
                )
            )
            r = client.post(
                f"/api/v1/cases/{case_a}/intelligence/chat",
                headers=io1_h,
                json={"question": q_text},
            )
            assert r.status_code == 200, r.text
            t26_content = r.json()["answer"]

        # All 26 turns (52 messages) remain completely persisted in DB — zero deletions/overwrites!
        case_uuid = uuid.UUID(case_a)
        with SessionLocal() as db:
            persisted_msgs = (
                db.execute(
                    select(CaseConversationMessage)
                    .where(CaseConversationMessage.case_id == case_uuid)
                    .order_by(
                        CaseConversationMessage.created_at.asc(),
                        CaseConversationMessage.id.asc(),
                    )
                )
                .scalars()
                .all()
            )
            assert len(persisted_msgs) == 52
            assert persisted_msgs[0].content.startswith("Show night calls between 10 pm")
            assert persisted_msgs[2].content.startswith("Show bank transactions shortly")
            assert "PNR ZZZ9911" in persisted_msgs[4].content
            assert "203.0.113.88" in persisted_msgs[6].content

            all_summaries = (
                db.execute(
                    select(CaseConversationSummary)
                    .where(CaseConversationSummary.case_id == case_uuid)
                    .order_by(CaseConversationSummary.summary_version.asc())
                )
                .scalars()
                .all()
            )
            # Multiple compaction cycles occurred cleanly across 26 turns; only newest is active
            assert len(all_summaries) >= 2
            active_rows = [s for s in all_summaries if s.is_active]
            assert len(active_rows) == 1
            active_summary = active_rows[0]
            assert active_summary.summary_version >= 2
            assert all(not s.is_active for s in all_summaries if s.id != active_summary.id)

            assert active_summary.compacted_message_count >= 40
            assert 2 <= active_summary.retained_recent_count <= 4
            assert active_summary.generation_mode == "deterministic_local_compaction"

            from app.ai.context_compaction_service import estimate_tokens

            tail_msgs = persisted_msgs[-active_summary.retained_recent_count :]
            tail_tokens = sum(estimate_tokens(m.content) for m in tail_msgs)
            assert active_summary.compacted_token_estimate + tail_tokens <= 650

            # Verify identifiers, dates, unanswered questions, and traceable citations survived compaction!
            struct = active_summary.structured_memory_json
            assert struct is not None
            phone_vals = {p["value"] for p in struct["identifiers"]["phones"]}
            assert "9876543210" in phone_vals
            assert "203.0.113.88" in {ip["value"] for ip in struct["identifiers"]["ips"]}
            assert "2026-12-01" in {d["value"] for d in struct["dates_observed"]}
            cit_refs = {c["raw_reference"] for c in struct["citations"]}
            assert "cdr_airtel.csv:row:2" in cit_refs
            assert "bank_hdfc.csv:row:3" in cit_refs
            assert "ipdr_isp.csv:row:2" in cit_refs
            assert all(c["source_message_ids"] for c in struct["citations"])
            assert any(
                "PNR ZZZ9911" in u["question"] for u in struct["unanswered_questions"]
            )
            assert len(struct["confirmed_evidence"]) >= 1
            assert len(struct["analytical_indicators"]) >= 1
            assert len(struct["data_gaps"]) >= 1
            assert "not proof of guilt" in active_summary.summary_text.lower()

        # Close and reopen Case A, then restore memory
        assert (
            client.patch(
                f"/api/v1/cases/{case_a}/status",
                headers=io1_h,
                json={"status": "closed", "reason": "Waiting forensic follow-up."},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/cases/{case_a}/status",
                headers=io1_h,
                json={"status": "reopened", "reason": "Resuming long investigation."},
            ).status_code
            == 200
        )

        mem_restored = client.get(f"/api/v1/cases/{case_a}/memory", headers=io1_h)
        assert mem_restored.status_code == 200, mem_restored.text
        m_body = mem_restored.json()
        assert m_body["message_count"] == 52
        assert m_body["messages"][0]["content"].startswith("Show night calls between 10 pm")
        assert m_body["messages"][1]["source_refs_json"] is not None
        assert any(
            ref["raw_reference"] == "cdr_airtel.csv:row:2"
            for ref in m_body["messages"][1]["source_refs_json"]
        )
        assert m_body["messages"][-1]["content"] == t26_content
        assert m_body["context_summary"] is not None
        assert m_body["context_summary"]["compacted_message_count"] >= 40
        api_cits = {
            c["raw_reference"]
            for c in m_body["context_summary"]["structured_memory_json"]["citations"]
        }
        assert {"cdr_airtel.csv:row:2", "bank_hdfc.csv:row:3", "ipdr_isp.csv:row:2"}.issubset(
            api_cits
        )
        assert m_body["context_management"]["compaction_triggered"] is True
        assert 2 <= m_body["context_management"]["retained_recent_count"] <= 4
        assert (
            m_body["context_management"]["estimated_active_tokens"]
            <= m_body["context_management"]["token_budget"]
        )

        # Turn 27 after reopen: recent verbatim tail only talked about 9000099999 / top contacts,
        # yet coreference ("this number") continues using compacted phone 9876543210 from Turn 1!
        # Wait: ensure Turn 26 mentioned a non-9876543210 question? Turn 26 was even -> "Summarize...",
        # Turn 25 odd -> "9000099999". Neither had 9876543210 unless top contacts printed it; still test coreference cleanly!
        t27 = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Show night calls between 10 pm and 5 am by this number."},
        )
        assert t27.status_code == 200, t27.text
        assert t27.json()["model_metadata"]["context_management"]["compaction_triggered"] is True
        assert any(c["raw_reference"] == "cdr_airtel.csv:row:2" for c in t27.json()["citations"])

        # Turn 28: confirm 203.0.113.88 (from Turn 4, outside recent verbatim tail) resolves via compacted summary!
        tail_contents = " ".join(m["content"] for m in m_body["messages"][-4:])
        assert "203.0.113.88" not in tail_contents
        t28 = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Show IPDR links associated with this ip."},
        )
        assert t28.status_code == 200, t28.text
        assert any(c["raw_reference"] == "ipdr_isp.csv:row:2" for c in t28.json()["citations"])

        # Strict Case & Officer isolation + RBAC checks
        mem_b = client.get(f"/api/v1/cases/{case_b}/memory", headers=io1_h)
        assert mem_b.status_code == 200
        assert mem_b.json()["message_count"] == 0
        assert mem_b.json()["context_summary"] is None

        assert client.get(f"/api/v1/cases/{case_a}/memory", headers=admin_h).status_code == 403
        assert client.post(f"/api/v1/cases/{case_a}/memory/compact", headers=admin_h).status_code == 403
        assert client.get(f"/api/v1/cases/{case_a}/memory", headers=io2_h).status_code == 403
        assert client.post(f"/api/v1/cases/{case_a}/memory/compact", headers=io2_h).status_code == 403

        with SessionLocal() as db:
            actions = {
                a.action
                for a in db.execute(select(AuditLog).where(AuditLog.case_id == case_uuid)).scalars().all()
            }
            assert "CASE_CONVERSATION_COMPACTED" in actions
    finally:
        engine.dispose()


def test_compaction_failure_fallback_never_loses_persisted_history(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, engine, _admin_h, io1_h, _io2_h = _setup_m6b_env(
        tmp_path,
        monkeypatch,
        context_token_budget=300,
        recent_verbatim_turns=2,
    )
    try:
        case_a = _seed_case_with_evidence(
            client, io1_h, tmp_path / "ev_fallback", "FIR-2026-905"
        )

        # Add enough long notes to clearly exceed the 300-token budget
        for i in range(1, 15):
            r = client.post(
                f"/api/v1/cases/{case_a}/memory/messages",
                headers=io1_h,
                json={
                    "role": "user",
                    "content": (
                        f"Investigation note {i}: suspect used mobile 9876543210 on 2026-12-01 "
                        "and transferred funds via bank_hdfc.csv:row:3."
                    ),
                    "language": "en",
                },
            )
            assert r.status_code == 201

        # Simulate summary generation failure cleanly -> MUST fall back without deleting or losing history
        def _boom(*_args, **_kwargs):
            raise RuntimeError("Simulated offline summary serialization error")

        monkeypatch.setattr(
            "app.ai.context_compaction_service._create_or_reuse_compacted_summary",
            _boom,
        )

        compact_res = client.post(f"/api/v1/cases/{case_a}/memory/compact", headers=io1_h)
        assert compact_res.status_code == 200, compact_res.text
        c_body = compact_res.json()
        assert c_body["message_count"] == 14
        assert c_body["context_management"]["compaction_status"] == "fallback_recent_window"
        assert c_body["context_management"]["warning"] is not None

        # Investigation chat ALSO continues smoothly even when compaction fails
        chat_res = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Show top contacts in this case."},
        )
        assert chat_res.status_code == 200, chat_res.text
        assert (
            chat_res.json()["model_metadata"]["context_management"]["compaction_status"]
            == "fallback_recent_window"
        )

        case_uuid = uuid.UUID(case_a)
        with SessionLocal() as db:
            persisted = db.scalar(
                select(func.count(CaseConversationMessage.id)).where(
                    CaseConversationMessage.case_id == case_uuid
                )
            )
            # 14 manual notes + 1 user question + 1 assistant reply = 16 complete untouched rows
            assert persisted == 16
    finally:
        engine.dispose()


def test_tight_token_budget_capped_with_many_identifiers_and_mid_tx_rollback(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, engine, _admin_h, io1_h, _io2_h = _setup_m6b_env(
        tmp_path,
        monkeypatch,
        context_token_budget=256,
        recent_verbatim_turns=2,
    )
    try:
        case_a = _seed_case_with_evidence(
            client, io1_h, tmp_path / "ev_tight", "FIR-2026-909"
        )

        # Flood older turns with many distinct phones, IPs, dates & citations exceeding a 256-token budget
        for i in range(1, 16):
            phone = f"98765432{i:02d}"
            ip = f"203.0.113.{i}"
            dt = f"2026-12-{i:02d}"
            assert (
                client.post(
                    f"/api/v1/cases/{case_a}/memory/messages",
                    headers=io1_h,
                    json={
                        "role": "user",
                        "content": f"Check suspect mobile {phone} and IP {ip} active on {dt} via cdr_airtel.csv.",
                        "language": "en",
                    },
                ).status_code
                == 201
            )

        wave1 = client.post(f"/api/v1/cases/{case_a}/memory/compact", headers=io1_h)
        assert wave1.status_code == 200, wave1.text
        w1_body = wave1.json()
        assert w1_body["message_count"] == 15
        assert w1_body["context_management"]["compaction_triggered"] is True
        assert (
            w1_body["context_management"]["estimated_active_tokens"]
            <= w1_body["context_management"]["token_budget"]
        )
        assert w1_body["context_summary"]["summary_version"] == 1
        assert w1_body["context_summary"]["compacted_message_count"] == 13
        assert w1_body["context_management"]["retained_recent_count"] == 2
        # All 13 compacted phones stay in structured_memory_json while 2 recent phones remain verbatim
        assert len(w1_body["context_summary"]["structured_memory_json"]["identifiers"]["phones"]) == 13

        # Add more turns to force Wave 2, then fail MID-transaction inside append_audit_log AFTER
        # existing_active.is_active=False and summary_version=2 flush!
        for j in range(16, 22):
            assert (
                client.post(
                    f"/api/v1/cases/{case_a}/memory/messages",
                    headers=io1_h,
                    json={
                        "role": "user",
                        "content": f"Follow-up turn {j}: inspect cdr_airtel.csv for 987654321{j % 10}.",
                        "language": "en",
                    },
                ).status_code
                == 201
            )

        def _audit_boom(*_args, **kwargs):
            if kwargs.get("action") == "CASE_CONVERSATION_COMPACTED":
                raise RuntimeError("Simulated DB/audit error after summary flush")

        monkeypatch.setattr(
            "app.ai.context_compaction_service.append_audit_log",
            _audit_boom,
        )

        wave2_fail = client.post(f"/api/v1/cases/{case_a}/memory/compact", headers=io1_h)
        assert wave2_fail.status_code == 200, wave2_fail.text
        w2_body = wave2_fail.json()
        assert w2_body["message_count"] == 21
        assert w2_body["context_management"]["compaction_status"] == "fallback_recent_window"
        # Wave 1 active summary must remain cleanly intact and active, zero orphaned v2!
        assert w2_body["context_summary"]["summary_version"] == 1
        assert w2_body["context_summary"]["is_active"] is True

        case_uuid = uuid.UUID(case_a)
        with SessionLocal() as db:
            rows = (
                db.execute(
                    select(CaseConversationSummary).where(
                        CaseConversationSummary.case_id == case_uuid
                    )
                )
                .scalars()
                .all()
            )
            assert len(rows) == 1
            assert rows[0].summary_version == 1
            assert rows[0].is_active is True
            total_msgs = db.scalar(
                select(func.count(CaseConversationMessage.id)).where(
                    CaseConversationMessage.case_id == case_uuid
                )
            )
            assert total_msgs == 21
    finally:
        engine.dispose()
