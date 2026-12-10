"""Milestone 6A tests: FR-2.4 parsed cross-case matching & FR-8 unified chronological evidence timeline."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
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
    BankTransaction,
    CAFRecord,
    CDRRecord,
    Case,
    EvidenceFile,
    IPDRRecord,
    User,
)


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_m6a_env(tmp_path: Path, monkeypatch):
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
        session_secret_key="m6a-crosscase-timeline-secret-key-32-chars!!",
        bcrypt_rounds=10,
        case_workspaces_root=tmp_path / "storage_cases",
        reports_output_root=tmp_path / "generated_reports",
        audit_export_root=tmp_path / "audit_exports",
    )
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)

    with TestingSession() as db:
        admin = User(
            username="admin_m6a",
            full_name="Admin M6A",
            role=UserRole.ADMINISTRATOR.value,
            password_hash=hash_password("AdminM6A#2026!", rounds=10),
        )
        io1 = User(
            username="io1_m6a",
            full_name="Inspector Alpha",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoOneM6A#2026!", rounds=10),
        )
        io2 = User(
            username="io2_m6a",
            full_name="Inspector Beta",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoTwoM6A#2026!", rounds=10),
        )
        db.add_all([admin, io1, io2])
        db.commit()

    client = TestClient(app)
    return (
        client,
        TestingSession,
        _login(client, "admin_m6a", "AdminM6A#2026!"),
        _login(client, "io1_m6a", "IoOneM6A#2026!"),
        _login(client, "io2_m6a", "IoTwoM6A#2026!"),
    )


def _create_case(client: TestClient, headers: dict[str, str], crime_number: str, title: str) -> str:
    res = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "crime_number": crime_number,
            "incident_date": date(2026, 12, 1).isoformat(),
            "police_station": "Central Cyber PS",
            "district": "Chennai",
            "title": title,
            "description": f"Synthetic M6A probe for {crime_number}.",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _add_file(db, case_id: uuid.UUID, filename: str, sha_char: str) -> EvidenceFile:
    ef = EvidenceFile(
        case_id=case_id,
        relative_path=filename,
        original_filename=filename,
        file_extension=Path(filename).suffix,
        file_size_bytes=512,
        sha256_hash=sha_char * 64,
    )
    db.add(ef)
    db.flush()
    return ef


def test_parsed_cross_case_matching_dedup_ambiguity_and_isolation(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, admin_h, io1_h, io2_h = _setup_m6a_env(tmp_path, monkeypatch)

    case_a = uuid.UUID(_create_case(client, io1_h, "FIR-2026-601", "Loan App Harassment"))
    case_b = uuid.UUID(_create_case(client, io1_h, "FIR-2026-602", "Telegram Investment Scam"))
    case_empty = uuid.UUID(_create_case(client, io1_h, "FIR-2026-603", "Fresh Empty Case"))
    case_other = uuid.UUID(_create_case(client, io2_h, "FIR-2026-604", "Isolated Officer Two Case"))

    with SessionLocal() as db:
        # Case A files & parsed records (include duplicate phone rows in SAME file to test dedup)
        a_cdr = _add_file(db, case_a, "caseA_cdr.csv", "1")
        a_ipdr = _add_file(db, case_a, "caseA_ipdr.csv", "2")
        a_caf = _add_file(db, case_a, "caseA_caf.csv", "3")
        a_bank = _add_file(db, case_a, "caseA_bank.csv", "4")

        db.add_all(
            [
                CDRRecord(
                    case_id=case_a,
                    evidence_file_id=a_cdr.id,
                    source_row_number=2,
                    source_sha256_hash=a_cdr.sha256_hash,
                    calling_number="+91 9876543210",
                    called_number="9000011111",
                    call_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
                    imei="356938035643809",
                    imsi="404450112233445",
                    raw_reference="caseA_cdr.csv:row:2",
                ),
                # Duplicate caller + IMEI inside the same file must NOT produce duplicate cross-case rows
                CDRRecord(
                    case_id=case_a,
                    evidence_file_id=a_cdr.id,
                    source_row_number=3,
                    source_sha256_hash=a_cdr.sha256_hash,
                    calling_number="9876543210",
                    called_number="9000022222",
                    call_datetime=datetime(2026, 12, 1, 11, 0, tzinfo=timezone.utc),
                    imei="356938035643809",
                    imsi="404450112233445",
                    raw_reference="caseA_cdr.csv:row:3",
                ),
                IPDRRecord(
                    case_id=case_a,
                    evidence_file_id=a_ipdr.id,
                    source_row_number=2,
                    source_sha256_hash=a_ipdr.sha256_hash,
                    source_ip="10.10.1.5",
                    destination_ip="198.51.100.77",
                    public_ip="203.0.113.88",
                    subscriber_id="9876543210",
                    session_start=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
                    raw_reference="caseA_ipdr.csv:row:2",
                ),
                CAFRecord(
                    case_id=case_a,
                    evidence_file_id=a_caf.id,
                    source_row_number=2,
                    source_sha256_hash=a_caf.sha256_hash,
                    msisdn="919876543210",
                    subscriber_name="Arjun Verma",
                    identity_type="AADHAAR",
                    identity_number="XXXX-9988-7766",
                    sim_iccid="8991000123456789012",
                    imei_at_activation="356938035643809",
                    raw_reference="caseA_caf.csv:row:2",
                ),
                BankTransaction(
                    case_id=case_a,
                    evidence_file_id=a_bank.id,
                    source_row_number=2,
                    source_sha256_hash=a_bank.sha256_hash,
                    account_number="SBIN00044556677",
                    transaction_date=datetime(2026, 12, 1, 13, 0, tzinfo=timezone.utc),
                    debit_amount=Decimal("15000.00"),
                    counterparty="Arjun Verma",
                    upi_reference="mule88@oksbi",
                    raw_reference="caseA_bank.csv:row:2",
                ),
            ]
        )

        # Case B (same officer io1) shares phone, IMEI, IMSI, public IP, bank account, UPI VPA, and name
        b_cdr = _add_file(db, case_b, "caseB_cdr.xlsx", "5")
        b_ipdr = _add_file(db, case_b, "caseB_ipdr.csv", "6")
        b_caf = _add_file(db, case_b, "caseB_caf.pdf", "7")
        b_bank = _add_file(db, case_b, "caseB_bank.xlsx", "8")

        db.add_all(
            [
                CDRRecord(
                    case_id=case_b,
                    evidence_file_id=b_cdr.id,
                    source_row_number=5,
                    source_sha256_hash=b_cdr.sha256_hash,
                    calling_number="09876543210",
                    called_number="9777788888",
                    call_datetime=datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc),
                    imei="356938035643809",
                    imsi="404450112233445",
                    raw_reference="caseB_cdr.xlsx:Sheet1:row:5",
                ),
                IPDRRecord(
                    case_id=case_b,
                    evidence_file_id=b_ipdr.id,
                    source_row_number=4,
                    source_sha256_hash=b_ipdr.sha256_hash,
                    source_ip="10.20.2.8",
                    destination_ip="198.51.100.77",
                    public_ip="203.0.113.88",
                    subscriber_id="9876543210",
                    session_start=datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc),
                    raw_reference="caseB_ipdr.csv:row:4",
                ),
                CAFRecord(
                    case_id=case_b,
                    evidence_file_id=b_caf.id,
                    source_row_number=1,
                    source_page_number=1,
                    source_sha256_hash=b_caf.sha256_hash,
                    msisdn="9876543210",
                    subscriber_name="  arjun   verma ",
                    identity_type="PAN",
                    identity_number="XXXX99887766",
                    raw_reference="caseB_caf.pdf:page:1",
                ),
                BankTransaction(
                    case_id=case_b,
                    evidence_file_id=b_bank.id,
                    source_row_number=8,
                    source_sha256_hash=b_bank.sha256_hash,
                    account_number="SBIN-0004455-6677",
                    transaction_date=datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
                    credit_amount=Decimal("25000.00"),
                    upi_reference="mule88@oksbi",
                    counterparty="Arjun Verma",
                    raw_reference="caseB_bank.xlsx:Stmt:row:8",
                ),
            ]
        )

        # Officer 2's isolated case has identical identifiers -> must NEVER appear in io1 response!
        other_cdr = _add_file(db, case_other, "other_officer_cdr.csv", "9")
        db.add(
            CDRRecord(
                case_id=case_other,
                evidence_file_id=other_cdr.id,
                source_row_number=2,
                source_sha256_hash=other_cdr.sha256_hash,
                calling_number="9876543210",
                called_number="9555544444",
                imei="356938035643809",
                raw_reference="other_officer_cdr.csv:row:2",
            )
        )
        db.commit()

    # Role & ownership guards
    assert client.get(f"/api/v1/cases/{case_a}/cross-case-matches", headers=admin_h).status_code == 403
    assert client.get(f"/api/v1/cases/{case_a}/cross-case-matches", headers=io2_h).status_code == 403

    # Empty case must return zero matches without fabrication
    empty_res = client.get(f"/api/v1/cases/{case_empty}/cross-case-matches", headers=io1_h)
    assert empty_res.status_code == 200
    assert empty_res.json()["parsed_evidence_available"] is True
    assert empty_res.json()["matches"] == []

    # Case A cross-case match response
    res = client.get(f"/api/v1/cases/{case_a}/cross-case-matches", headers=io1_h)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["parsed_evidence_available"] is True
    matches = body["matches"]
    assert len(matches) > 0

    # Strict cross-officer isolation check
    assert all(m["matched_crime_number"] == "FIR-2026-602" for m in matches)
    assert not any(m["matched_crime_number"] == "FIR-2026-604" for m in matches)

    matched_types = {m["indicator_type"] for m in matches}
    assert {
        "phone",
        "imei",
        "imsi",
        "ip_address",
        "bank_account",
        "upi_reference",
        "name",
        "identity_document",
    }.issubset(matched_types)

    # Grouped N x M deduplication check: (phone, 9876543210, FIR-2026-602) collapses into 1 match
    # while retaining every contributing file & raw_reference across CDR, IPDR, and CAF.
    phone_matches = [
        m
        for m in matches
        if m["indicator_type"] == "phone" and m["normalized_value"] == "9876543210"
    ]
    assert len(phone_matches) == 1
    pm = phone_matches[0]
    assert pm["current_case_source_reference"] == "caseA_cdr.csv:row:2"
    assert pm["current_evidence_filename"] == "caseA_cdr.csv"
    assert pm["matched_source_reference"] == "caseB_cdr.xlsx:Sheet1:row:5"
    assert pm["matched_evidence_filename"] == "caseB_cdr.xlsx"
    assert {s["source_reference"] for s in pm["current_case_sources"]} == {
        "caseA_cdr.csv:row:2",
        "caseA_caf.csv:row:2",
        "caseA_ipdr.csv:row:2",
    }
    assert {s["source_reference"] for s in pm["matched_case_sources"]} == {
        "caseB_cdr.xlsx:Sheet1:row:5",
        "caseB_caf.pdf:page:1",
        "caseB_ipdr.csv:row:4",
    }

    # Masked KYC & non-public IPs must carry ambiguity warnings
    masked_id_matches = [m for m in matches if m["indicator_type"] == "identity_document"]
    assert len(masked_id_matches) == 1
    assert masked_id_matches[0]["ambiguity_warning"] is not None
    assert "masked" in masked_id_matches[0]["ambiguity_warning"].lower()

    # Name-only matches MUST be flagged ambiguous
    name_matches = [m for m in matches if m["indicator_type"] == "name"]
    assert len(name_matches) >= 1
    assert all(m["ambiguity_warning"] is not None for m in name_matches)
    assert all("non-unique" in m["ambiguity_warning"].lower() for m in name_matches)


def test_unified_evidence_timeline_sorting_filters_and_undated_transparency(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, admin_h, io1_h, io2_h = _setup_m6a_env(tmp_path, monkeypatch)

    case_tl = uuid.UUID(_create_case(client, io1_h, "FIR-2026-701", "Unified Timeline Case"))
    case_empty = uuid.UUID(_create_case(client, io1_h, "FIR-2026-702", "Empty Timeline Case"))

    with SessionLocal() as db:
        f_cdr = _add_file(db, case_tl, "tl_cdr.csv", "a")
        f_ipdr = _add_file(db, case_tl, "tl_ipdr.csv", "b")
        f_bank = _add_file(db, case_tl, "tl_bank.csv", "c")

        db.add_all(
            [
                # Dated events out of insertion order so chronological sort is proven
                BankTransaction(
                    case_id=case_tl,
                    evidence_file_id=f_bank.id,
                    source_row_number=2,
                    source_sha256_hash=f_bank.sha256_hash,
                    account_number="HDFC000112233",
                    transaction_date=datetime(2026, 12, 1, 23, 25, 0, tzinfo=timezone.utc),
                    transaction_date_raw="2026-12-01 23:25:00",
                    debit_amount=Decimal("5000.00"),
                    payment_mode="UPI",
                    counterparty="Mule Receiver",
                    upi_reference="UPI/555/TEST",
                    narration="UPI transfer after call",
                    raw_reference="tl_bank.csv:row:2",
                ),
                CDRRecord(
                    case_id=case_tl,
                    evidence_file_id=f_cdr.id,
                    source_row_number=2,
                    source_sha256_hash=f_cdr.sha256_hash,
                    calling_number="9876543210",
                    called_number="9123456789",
                    call_datetime=datetime(2026, 12, 1, 23, 10, 0, tzinfo=timezone.utc),
                    call_datetime_raw="2026-12-01 23:10:00",
                    duration_seconds=95,
                    call_type="OUTGOING",
                    raw_reference="tl_cdr.csv:row:2",
                ),
                IPDRRecord(
                    case_id=case_tl,
                    evidence_file_id=f_ipdr.id,
                    source_row_number=2,
                    source_sha256_hash=f_ipdr.sha256_hash,
                    source_ip="10.0.0.12",
                    destination_ip="198.51.100.20",
                    public_ip="203.0.113.10",
                    protocol="TCP",
                    session_start=datetime(2026, 12, 1, 23, 18, 0, tzinfo=timezone.utc),
                    session_start_raw="2026-12-01 23:18:00",
                    data_volume_bytes=20480,
                    raw_reference="tl_ipdr.csv:row:2",
                ),
                # Undated / unparsed records across all three types (MUST NOT invent timestamps or drop!)
                CDRRecord(
                    case_id=case_tl,
                    evidence_file_id=f_cdr.id,
                    source_row_number=3,
                    source_sha256_hash=f_cdr.sha256_hash,
                    calling_number="9876543210",
                    called_number="9123456789",
                    call_datetime=None,
                    call_datetime_raw="NOT_A_VALID_DATE",
                    raw_reference="tl_cdr.csv:row:3",
                ),
                IPDRRecord(
                    case_id=case_tl,
                    evidence_file_id=f_ipdr.id,
                    source_row_number=3,
                    source_sha256_hash=f_ipdr.sha256_hash,
                    source_ip="10.0.0.12",
                    session_start=None,
                    session_start_raw="",
                    raw_reference="tl_ipdr.csv:row:3",
                ),
                BankTransaction(
                    case_id=case_tl,
                    evidence_file_id=f_bank.id,
                    source_row_number=3,
                    source_sha256_hash=f_bank.sha256_hash,
                    account_number="HDFC000112233",
                    transaction_date=None,
                    transaction_date_raw="31/02/2026",
                    credit_amount=Decimal("1000.00"),
                    raw_reference="tl_bank.csv:row:3",
                ),
            ]
        )
        db.commit()

    # RBAC & case isolation
    assert client.get(f"/api/v1/cases/{case_tl}/intelligence/timeline", headers=admin_h).status_code == 403
    assert client.get(f"/api/v1/cases/{case_tl}/intelligence/timeline", headers=io2_h).status_code == 403

    # Empty case timeline
    empty_tl = client.get(f"/api/v1/cases/{case_empty}/intelligence/timeline", headers=io1_h)
    assert empty_tl.status_code == 200
    assert empty_tl.json()["total_events"] == 0
    assert empty_tl.json()["events"] == []
    assert empty_tl.json()["undated_events"] == []

    # Default chronological ASC response
    tl_res = client.get(f"/api/v1/cases/{case_tl}/intelligence/timeline", headers=io1_h)
    assert tl_res.status_code == 200, tl_res.text
    tl = tl_res.json()
    assert tl["crime_number"] == "FIR-2026-701"
    assert tl["total_dated_events"] == 3
    assert tl["total_undated_events"] == 3
    assert tl["total_events"] == 6
    assert tl["missing_timestamp_notice"] is not None

    # Exact chronological ordering: CDR (23:10) -> IPDR (23:18) -> Bank (23:25)
    assert [e["evidence_type"] for e in tl["events"]] == ["cdr", "ipdr", "bank"]
    assert [e["raw_reference"] for e in tl["events"]] == [
        "tl_cdr.csv:row:2",
        "tl_ipdr.csv:row:2",
        "tl_bank.csv:row:2",
    ]
    assert [e["filename"] for e in tl["events"]] == [
        "tl_cdr.csv",
        "tl_ipdr.csv",
        "tl_bank.csv",
    ]
    assert all(e["crime_number"] == "FIR-2026-701" for e in tl["events"])
    assert all(e["timestamp_status"] == "valid" for e in tl["events"])

    # Undated events transparency (null event_timestamp, preserved raw timestamp string)
    assert len(tl["undated_events"]) == 3
    undated_by_ref = {u["raw_reference"]: u for u in tl["undated_events"]}
    assert undated_by_ref["tl_cdr.csv:row:3"]["event_timestamp"] is None
    assert undated_by_ref["tl_cdr.csv:row:3"]["timestamp_raw"] == "NOT_A_VALID_DATE"
    assert undated_by_ref["tl_cdr.csv:row:3"]["timestamp_status"] == "missing_or_unparsed"
    assert undated_by_ref["tl_bank.csv:row:3"]["timestamp_raw"] == "31/02/2026"

    # Descending order check
    desc_res = client.get(
        f"/api/v1/cases/{case_tl}/intelligence/timeline?sort_order=desc",
        headers=io1_h,
    )
    assert desc_res.status_code == 200
    assert [e["evidence_type"] for e in desc_res.json()["events"]] == ["bank", "ipdr", "cdr"]

    # Source filter check (`source_types=bank` & `include_undated=false`)
    bank_only = client.get(
        f"/api/v1/cases/{case_tl}/intelligence/timeline?source_types=bank&include_undated=false",
        headers=io1_h,
    )
    assert bank_only.status_code == 200
    assert bank_only.json()["active_source_filters"] == ["bank"]
    assert [e["raw_reference"] for e in bank_only.json()["events"]] == ["tl_bank.csv:row:2"]
    assert bank_only.json()["total_undated_events"] == 1
    assert bank_only.json()["undated_events"] == []

    # Invalid source_types rejected cleanly with 422
    bad_filter = client.get(
        f"/api/v1/cases/{case_tl}/intelligence/timeline?source_types=cdr,hack",
        headers=io1_h,
    )
    assert bad_filter.status_code == 422

    # Audit trail recorded timeline view
    with SessionLocal() as db:
        actions = {
            a.action
            for a in db.execute(select(AuditLog).where(AuditLog.case_id == case_tl)).scalars().all()
        }
        assert "UNIFIED_EVIDENCE_TIMELINE_VIEWED" in actions


def test_m6a_hardening_identifiers_masked_kyc_nonpublic_ips_fanout_and_pagination(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, _admin_h, io1_h, _io2_h = _setup_m6a_env(tmp_path, monkeypatch)

    case_1 = uuid.UUID(_create_case(client, io1_h, "FIR-2026-801", "Hardening Probe 1"))
    case_2 = uuid.UUID(_create_case(client, io1_h, "FIR-2026-802", "Hardening Probe 2"))

    with SessionLocal() as db:
        # Case 1 multiple files sharing phone 9988776655, alphanumeric subscriber_id ACT10023456,
        # masked KYC suffix XXXX-XXXX-1234, non-public IPs, and public IP 8.8.4.4.
        f1_cdr = _add_file(db, case_1, "c1_part1.csv", "d")
        f1_cdr2 = _add_file(db, case_1, "c1_part2.csv", "e")
        f1_caf = _add_file(db, case_1, "c1_caf.csv", "f")
        f1_ipdr = _add_file(db, case_1, "c1_ipdr.csv", "g")

        # Case 2 multiple files sharing phone 9988776655, ACT10023456, DIFFERENT subscriber w/ same masked ID,
        # CGNAT/private/loopback/link-local IPs, plus a numeric phone 10023456 that must NOT match ACT10023456!
        f2_cdr = _add_file(db, case_2, "c2_cdr.csv", "h")
        f2_caf = _add_file(db, case_2, "c2_caf.csv", "i")
        f2_ipdr = _add_file(db, case_2, "c2_ipdr.csv", "j")

        db.add_all(
            [
                CDRRecord(
                    case_id=case_1,
                    evidence_file_id=f1_cdr.id,
                    source_row_number=2,
                    source_sha256_hash=f1_cdr.sha256_hash,
                    calling_number="9988776655",
                    called_number="9111122222",
                    call_datetime=datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc),
                    raw_reference="c1_part1.csv:row:2",
                ),
                CDRRecord(
                    case_id=case_1,
                    evidence_file_id=f1_cdr2.id,
                    source_row_number=4,
                    source_sha256_hash=f1_cdr2.sha256_hash,
                    calling_number="9988776655",
                    called_number="9333344444",
                    call_datetime=datetime(2026, 12, 3, 11, 0, tzinfo=timezone.utc),
                    raw_reference="c1_part2.csv:row:4",
                ),
                CDRRecord(
                    case_id=case_1,
                    evidence_file_id=f1_cdr.id,
                    source_row_number=3,
                    source_sha256_hash=f1_cdr.sha256_hash,
                    calling_number="9988776655",
                    called_number="9555566666",
                    call_datetime=None,
                    call_datetime_raw="BAD_TS_1",
                    raw_reference="c1_part1.csv:row:3",
                ),
                CAFRecord(
                    case_id=case_1,
                    evidence_file_id=f1_caf.id,
                    source_row_number=2,
                    source_sha256_hash=f1_caf.sha256_hash,
                    msisdn="9988776655",
                    subscriber_name="Different Subscriber Alpha",
                    identity_type="AADHAAR",
                    identity_number="XXXX-XXXX-1234",
                    raw_reference="c1_caf.csv:row:2",
                ),
                IPDRRecord(
                    case_id=case_1,
                    evidence_file_id=f1_ipdr.id,
                    source_row_number=2,
                    source_sha256_hash=f1_ipdr.sha256_hash,
                    source_ip="192.168.1.10",
                    destination_ip="8.8.4.4",
                    public_ip="100.64.5.10",
                    subscriber_id="ACT10023456",
                    session_start=None,
                    session_start_raw="BAD_TS_2",
                    raw_reference="c1_ipdr.csv:row:2",
                ),
                IPDRRecord(
                    case_id=case_1,
                    evidence_file_id=f1_ipdr.id,
                    source_row_number=3,
                    source_sha256_hash=f1_ipdr.sha256_hash,
                    source_ip="127.0.0.1",
                    destination_ip="169.254.1.2",
                    session_start=None,
                    session_start_raw="BAD_TS_3",
                    raw_reference="c1_ipdr.csv:row:3",
                ),
                # Case 2 records
                CDRRecord(
                    case_id=case_2,
                    evidence_file_id=f2_cdr.id,
                    source_row_number=2,
                    source_sha256_hash=f2_cdr.sha256_hash,
                    calling_number="+91 9988776655",
                    called_number="10023456",
                    raw_reference="c2_cdr.csv:row:2",
                ),
                CAFRecord(
                    case_id=case_2,
                    evidence_file_id=f2_caf.id,
                    source_row_number=5,
                    source_sha256_hash=f2_caf.sha256_hash,
                    msisdn="9988776655",
                    subscriber_name="Unrelated Subscriber Beta",
                    identity_type="AADHAAR",
                    identity_number="XXXX-XXXX-1234",
                    raw_reference="c2_caf.csv:row:5",
                ),
                IPDRRecord(
                    case_id=case_2,
                    evidence_file_id=f2_ipdr.id,
                    source_row_number=2,
                    source_sha256_hash=f2_ipdr.sha256_hash,
                    source_ip="192.168.1.10",
                    destination_ip="8.8.4.4",
                    public_ip="100.64.5.10",
                    subscriber_id="ACT10023456",
                    raw_reference="c2_ipdr.csv:row:2",
                ),
                IPDRRecord(
                    case_id=case_2,
                    evidence_file_id=f2_ipdr.id,
                    source_row_number=3,
                    source_sha256_hash=f2_ipdr.sha256_hash,
                    source_ip="127.0.0.1",
                    destination_ip="169.254.1.2",
                    raw_reference="c2_ipdr.csv:row:3",
                ),
            ]
        )
        db.commit()

    cc_res = client.get(f"/api/v1/cases/{case_1}/cross-case-matches", headers=io1_h)
    assert cc_res.status_code == 200, cc_res.text
    matches = cc_res.json()["matches"]

    # 1. ACT10023456 must stay subscriber_id, NEVER misclassified as phone "10023456"
    assert not any(
        m["indicator_type"] == "phone" and m["normalized_value"] == "10023456" for m in matches
    )
    sub_matches = [
        m
        for m in matches
        if m["indicator_type"] == "subscriber_id" and m["normalized_value"] == "ACT10023456"
    ]
    assert len(sub_matches) == 1

    # 2. Masked KYC suffix XXXX-XXXX-1234 across different subscribers is explicitly marked ambiguous
    kyc_matches = [
        m
        for m in matches
        if m["indicator_type"] == "identity_document" and m["normalized_value"] == "XXXXXXXX1234"
    ]
    assert len(kyc_matches) == 1
    assert kyc_matches[0]["ambiguity_warning"] is not None
    assert "masked" in kyc_matches[0]["ambiguity_warning"].lower()

    # 3. Non-public / CGNAT / loopback / link-local IPs carry non-unique warnings; public 8.8.4.4 does not
    by_ip = {
        m["normalized_value"]: m for m in matches if m["indicator_type"] == "ip_address"
    }
    for non_pub in ("192.168.1.10", "100.64.5.10", "127.0.0.1", "169.254.1.2"):
        assert non_pub in by_ip
        assert by_ip[non_pub]["ambiguity_warning"] is not None
        assert "non-globally-routable" in by_ip[non_pub]["ambiguity_warning"].lower()
    assert by_ip["8.8.4.4"]["ambiguity_warning"] is None

    # 4. N x M multi-file fan-out elimination: 3 Case 1 files x 2 Case 2 files = 1 grouped match retaining all 5 files
    phone_9988 = [
        m
        for m in matches
        if m["indicator_type"] == "phone" and m["normalized_value"] == "9988776655"
    ]
    assert len(phone_9988) == 1
    assert {s["evidence_filename"] for s in phone_9988[0]["current_case_sources"]} == {
        "c1_part1.csv",
        "c1_part2.csv",
        "c1_caf.csv",
    }
    assert {s["evidence_filename"] for s in phone_9988[0]["matched_case_sources"]} == {
        "c2_cdr.csv",
        "c2_caf.csv",
    }

    # 5. Multi-page undated + dated timeline pagination: offset and limit apply cleanly with zero duplicates
    p1 = client.get(
        f"/api/v1/cases/{case_1}/intelligence/timeline?limit=1&offset=0", headers=io1_h
    ).json()
    p2 = client.get(
        f"/api/v1/cases/{case_1}/intelligence/timeline?limit=1&offset=1", headers=io1_h
    ).json()
    p3 = client.get(
        f"/api/v1/cases/{case_1}/intelligence/timeline?limit=1&offset=2", headers=io1_h
    ).json()
    p4 = client.get(
        f"/api/v1/cases/{case_1}/intelligence/timeline?limit=1&offset=3", headers=io1_h
    ).json()

    assert p1["total_dated_events"] == 2
    assert p1["total_undated_events"] == 3
    assert [e["raw_reference"] for e in p1["events"]] == ["c1_part1.csv:row:2"]
    assert [e["raw_reference"] for e in p2["events"]] == ["c1_part2.csv:row:4"]
    assert p3["events"] == []

    seen_undated_refs = [
        p["undated_events"][0]["raw_reference"] for p in (p1, p2, p3)
    ]
    assert len(seen_undated_refs) == 3
    assert set(seen_undated_refs) == {
        "c1_part1.csv:row:3",
        "c1_ipdr.csv:row:2",
        "c1_ipdr.csv:row:3",
    }
    assert p4["undated_events"] == []

