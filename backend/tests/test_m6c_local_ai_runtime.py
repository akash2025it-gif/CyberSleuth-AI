"""Milestone 6C tests: GGUF binary validation, discovery, SHA-256 verification, llama.cpp runtime & RBAC."""

from __future__ import annotations

import hashlib
import struct
import sys
import types
import uuid
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.local_llm import clear_loaded_model_cache, inspect_gguf_header, inspect_local_model_status
from app.core.config import Settings, get_settings
from app.core.rbac import UserRole
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import AuditLog, User


def _build_valid_gguf_bytes(
    *,
    version: int = 3,
    architecture: str = "qwen2",
    name: str = "Qwen2.5-7B-Instruct-Q4_K_M",
    license_name: str = "Apache-2.0",
    context_length: int = 32768,
) -> bytes:
    """Build a minimal binary GGUF v1-v3 header with embedded KV metadata (synthetic test fixture)."""
    kvs: list[tuple[str, int, bytes]] = [
        ("general.architecture", 8, architecture.encode("utf-8")),
        ("general.name", 8, name.encode("utf-8")),
        ("general.license", 8, license_name.encode("utf-8")),
        (f"{architecture}.context_length", 4, struct.pack("<I", context_length)),
    ]
    buf = bytearray(struct.pack("<4sIQQ", b"GGUF", version, 0, len(kvs)))
    for key, vtype, payload in kvs:
        kb = key.encode("utf-8")
        buf.extend(struct.pack("<Q", len(kb)))
        buf.extend(kb)
        buf.extend(struct.pack("<I", vtype))
        if vtype == 8:
            buf.extend(struct.pack("<Q", len(payload)))
        buf.extend(payload)
    buf.extend(b"\x00" * 16)
    return bytes(buf)


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_m6c_env(tmp_path: Path, monkeypatch, **settings_overrides):
    clear_loaded_model_cache()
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

    models_dir = tmp_path / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    defaults: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "sqlite+pysqlite:///:memory:",
        "session_secret_key": "m6c-local-gguf-runtime-test-secret-32chars!!",
        "bcrypt_rounds": 10,
        "case_workspaces_root": tmp_path / "storage_cases",
        "reports_output_root": tmp_path / "generated_reports",
        "audit_export_root": tmp_path / "audit_exports",
        "local_models_dir": models_dir,
        "active_model_filename": "qwen2.5-7b-instruct-q4_k_m.gguf",
        "local_ai_context_tokens": 4096,
        "local_ai_max_tokens": 384,
        "local_ai_temperature": 0.05,
        "local_ai_threads": 6,
        "local_ai_gpu_layers": 4,
    }
    defaults.update(settings_overrides)
    test_settings = Settings(**defaults)  # type: ignore[arg-type]

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.services.case_service.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.evidence_service.get_settings", lambda: test_settings)

    with TestingSession() as db:
        admin = User(
            username="admin_m6c",
            full_name="Admin M6C",
            role=UserRole.ADMINISTRATOR.value,
            password_hash=hash_password("AdminM6C#2026!", rounds=10),
        )
        io1 = User(
            username="io1_m6c",
            full_name="Inspector Alpha M6C",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoOneM6C#2026!", rounds=10),
        )
        io2 = User(
            username="io2_m6c",
            full_name="Inspector Beta M6C",
            role=UserRole.INVESTIGATING_OFFICER.value,
            password_hash=hash_password("IoTwoM6C#2026!", rounds=10),
        )
        db.add_all([admin, io1, io2])
        db.commit()

    client = TestClient(app)
    return (
        client,
        TestingSession,
        engine,
        test_settings,
        models_dir,
        _login(client, "admin_m6c", "AdminM6C#2026!"),
        _login(client, "io1_m6c", "IoOneM6C#2026!"),
        _login(client, "io2_m6c", "IoTwoM6C#2026!"),
    )


def _seed_case_with_cdr(client: TestClient, headers: dict[str, str], ev_dir: Path, crime_no: str) -> str:
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / "cdr_sample.csv").write_text(
        "\n".join(
            [
                "Calling Number,Called Number,Call Date Time,Duration,Call Type,IMEI,IMSI,Tower Location",
                "9876543210,9123456789,2026-12-01 23:10:00,145,CALL-OUT,356789012345678,404450011122334,Anna Nagar Tower",
                "9876543210,9123456789,2026-12-02 01:25:00,80,CALL-OUT,356789012345678,404450011122334,Anna Nagar Tower",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    c = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "crime_number": crime_no,
            "incident_date": date(2026, 12, 1).isoformat(),
            "police_station": "Central Cyber PS",
            "district": "Chennai",
            "title": f"Local AI Case {crime_no}",
            "description": "Synthetic M6C local GGUF verification case.",
        },
    )
    assert c.status_code == 201
    cid = c.json()["id"]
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


def test_gguf_discovery_binary_validation_hash_verification_and_admin_rbac(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, engine, settings, models_dir, admin_h, io1_h, io2_h = _setup_m6c_env(
        tmp_path, monkeypatch
    )
    try:
        case_a = _seed_case_with_cdr(client, io1_h, tmp_path / "ev_a", "FIR-2026-M6C-1")

        valid_bytes = _build_valid_gguf_bytes(
            version=3,
            architecture="qwen2",
            name="Qwen2.5-7B-Instruct-Q4_K_M",
            license_name="Apache-2.0",
            context_length=32768,
        )
        expected_sha = hashlib.sha256(valid_bytes).hexdigest()
        (models_dir / "qwen2.5-7b-instruct-q4_k_m.gguf").write_bytes(valid_bytes)
        (models_dir / "corrupt_text.gguf").write_bytes(b"NOT_A_REAL_GGUF_BINARY_HEADER_AT_ALL")
        (models_dir / "bad_version.gguf").write_bytes(struct.pack("<4sIQQ", b"GGUF", 99, 0, 0))
        (models_dir / "empty.gguf").write_bytes(b"")
        (models_dir / "notes.txt").write_text("ignored non-gguf doc", encoding="utf-8")

        # Corrupt GGUF header checks
        assert inspect_gguf_header(models_dir / "corrupt_text.gguf").is_valid_gguf is False
        assert inspect_gguf_header(models_dir / "bad_version.gguf").is_valid_gguf is False
        assert inspect_gguf_header(models_dir / "empty.gguf").is_valid_gguf is False

        # RBAC separation: IO cannot access /admin/models; Admin cannot access /intelligence/model-status
        assert client.get("/api/v1/admin/models", headers=io1_h).status_code == 403
        assert (
            client.post(
                "/api/v1/admin/models/select",
                headers=io1_h,
                json={"filename": "qwen2.5-7b-instruct-q4_k_m.gguf"},
            ).status_code
            == 403
        )
        assert (
            client.get(f"/api/v1/cases/{case_a}/intelligence/model-status", headers=admin_h).status_code
            == 403
        )
        assert (
            client.get(f"/api/v1/cases/{case_a}/intelligence/model-status", headers=io2_h).status_code
            == 403
        )

        # Admin discovers all 4 .gguf artifacts (ignores notes.txt) with exact metadata & validity
        adm_res = client.get("/api/v1/admin/models", headers=admin_h)
        assert adm_res.status_code == 200, adm_res.text
        m_list = {m["filename"]: m for m in adm_res.json()["models"]}
        assert set(m_list.keys()) == {
            "qwen2.5-7b-instruct-q4_k_m.gguf",
            "corrupt_text.gguf",
            "bad_version.gguf",
            "empty.gguf",
        }
        assert m_list["qwen2.5-7b-instruct-q4_k_m.gguf"]["is_valid_gguf"] is True
        assert m_list["qwen2.5-7b-instruct-q4_k_m.gguf"]["sha256"] == expected_sha
        assert m_list["qwen2.5-7b-instruct-q4_k_m.gguf"]["architecture"] == "qwen2"
        assert m_list["qwen2.5-7b-instruct-q4_k_m.gguf"]["license_name"] == "Apache-2.0"
        assert m_list["qwen2.5-7b-instruct-q4_k_m.gguf"]["context_length"] == 32768
        assert m_list["corrupt_text.gguf"]["is_valid_gguf"] is False
        assert m_list["bad_version.gguf"]["is_valid_gguf"] is False
        assert m_list["empty.gguf"]["is_valid_gguf"] is False

        # When llama_cpp runtime is absent on workstation, report runtime_installed=False cleanly
        st = adm_res.json()["status"]
        assert st["model_file_present"] is True
        assert st["active_model_valid_gguf"] is True
        assert st["runtime_installed"] is False
        assert st["llm_available"] is False
        assert "llama_cpp" in st["status_message"]

        # Admin model selection security checks: reject traversal, corrupt file, and mismatched SHA-256
        assert (
            client.post(
                "/api/v1/admin/models/select",
                headers=admin_h,
                json={"filename": "../secret.gguf"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/admin/models/select",
                headers=admin_h,
                json={"filename": "corrupt_text.gguf"},
            ).status_code
            == 422
        )
        bad_sha_res = client.post(
            "/api/v1/admin/models/select",
            headers=admin_h,
            json={
                "filename": "qwen2.5-7b-instruct-q4_k_m.gguf",
                "expected_sha256": "f" * 64,
            },
        )
        assert bad_sha_res.status_code == 422
        assert "SHA-256" in bad_sha_res.json()["detail"]

        # Pinning exact SHA-256 succeeds and persists effective selection
        ok_sel = client.post(
            "/api/v1/admin/models/select",
            headers=admin_h,
            json={
                "filename": "qwen2.5-7b-instruct-q4_k_m.gguf",
                "expected_sha256": expected_sha,
            },
        )
        assert ok_sel.status_code == 200, ok_sel.text
        assert ok_sel.json()["status"]["hash_verified"] is True

        # Detect binary tampering against pinned SHA-256 immediately
        (models_dir / "qwen2.5-7b-instruct-q4_k_m.gguf").write_bytes(valid_bytes + b"TAMPER")
        io_ms = client.get(f"/api/v1/cases/{case_a}/intelligence/model-status", headers=io1_h)
        assert io_ms.status_code == 200
        assert io_ms.json()["hash_verified"] is False
        assert io_ms.json()["llm_available"] is False
        assert "SHA-256 verification failed" in io_ms.json()["status_message"]

        with SessionLocal() as db:
            actions = [
                a.action
                for a in db.execute(select(AuditLog).order_by(AuditLog.sequence_no.asc())).scalars().all()
            ]
            assert "ADMIN_MODEL_ACTIVATION_REJECTED" in actions
            assert "ADMIN_MODEL_ACTIVATED" in actions
    finally:
        clear_loaded_model_cache()
        engine.dispose()


def test_local_llama_inference_config_bilingual_citations_refusal_and_error_recovery(
    tmp_path: Path, monkeypatch
) -> None:
    client, _SessionLocal, engine, settings, models_dir, _admin_h, io1_h, io2_h = _setup_m6c_env(
        tmp_path, monkeypatch
    )
    try:
        case_a = _seed_case_with_cdr(client, io1_h, tmp_path / "ev_llm", "FIR-2026-M6C-2")
        case_b = _seed_case_with_cdr(client, io2_h, tmp_path / "ev_other", "FIR-2026-M6C-3")

        valid_bytes = _build_valid_gguf_bytes(
            version=3,
            architecture="qwen2",
            name="Qwen2.5-7B-Instruct-Q4_K_M",
            license_name="Apache-2.0",
            context_length=32768,
        )
        expected_sha = hashlib.sha256(valid_bytes).hexdigest()
        (models_dir / "qwen2.5-7b-instruct-q4_k_m.gguf").write_bytes(valid_bytes)

        recorded_init_kwargs: list[dict] = []
        recorded_chat_calls: list[dict] = []
        fake_llama_mod = types.ModuleType("llama_cpp")

        class _FakeLlama:
            def __init__(self, **kwargs):
                recorded_init_kwargs.append(kwargs)

            def create_chat_completion(self, **kwargs):
                recorded_chat_calls.append(kwargs)
                user_blob = kwargs["messages"][1]["content"]
                sys_blob = kwargs["messages"][0]["content"]
                # Return language-appropriate narrative referencing the cited file
                if "Tamil" in sys_blob or "தமிழ்" in sys_blob:
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": "நேரடி சான்று அடிப்படையில் 9876543210 அழைப்புகள் cdr_sample.csv:row:2-ல் உள்ளன."
                                }
                            }
                        ]
                    }
                assert "cdr_sample.csv:row:2" in user_blob
                return {
                    "choices": [
                        {
                            "message": {
                                "content": "Grounded analysis citing [cdr_sample.csv:row:2] for caller 9876543210."
                            }
                        }
                    ]
                }

        fake_llama_mod.Llama = _FakeLlama  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "llama_cpp", fake_llama_mod)
        monkeypatch.setattr(
            "importlib.util.find_spec",
            lambda name: object() if name == "llama_cpp" else None,
        )

        # 1. Grounded English query -> instantiates cached Llama with configured limits
        r_en = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={
                "question": "Show night calls between 10 pm and 5 am for 9876543210.",
                "language": "en",
                "require_llm_narrative": True,
            },
        )
        assert r_en.status_code == 200, r_en.text
        b_en = r_en.json()
        assert b_en["model_metadata"]["llm_used"] is True
        assert b_en["model_metadata"]["mode"] == "llama_cpp_local_gguf"
        assert b_en["model_metadata"]["model_sha256"] == expected_sha
        assert b_en["model_metadata"]["model_license"] == "Apache-2.0"
        assert b_en["model_metadata"]["context_tokens"] == 4096
        assert b_en["model_metadata"]["max_tokens"] == 384
        assert b_en["model_metadata"]["temperature"] == 0.05
        assert len(recorded_init_kwargs) == 1
        assert recorded_init_kwargs[0]["n_ctx"] == 4096
        assert recorded_init_kwargs[0]["n_threads"] == 6
        assert recorded_init_kwargs[0]["n_gpu_layers"] == 4
        assert recorded_chat_calls[0]["max_tokens"] == 384
        assert recorded_chat_calls[0]["temperature"] == 0.05
        assert any(c["raw_reference"] == "cdr_sample.csv:row:2" for c in b_en["citations"])

        # 2. Grounded pure Tamil query & mixed Tamil-English query -> reuse cached Llama instance
        r_ta = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={
                "question": "இந்த வழக்கில் அதிகமாக யார் அழைப்பு செய்த நம்பர்கள்?",
                "language": "auto",
            },
        )
        assert r_ta.status_code == 200, r_ta.text
        b_ta = r_ta.json()
        assert b_ta["detected_language"] == "ta"
        assert b_ta["model_metadata"]["llm_used"] is True
        assert len(recorded_init_kwargs) == 1  # cached instance reused cleanly
        assert "தமிழ்" in recorded_chat_calls[1]["messages"][0]["content"]
        assert "cdr_sample.csv" in b_ta["answer"]

        r_mix = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={
                "question": "இந்த வழக்கில் அதிகமாக call செய்த நம்பர்கள் யாவை?",
                "language": "auto",
            },
        )
        assert r_mix.status_code == 200, r_mix.text
        assert r_mix.json()["detected_language"] == "mixed"
        assert r_mix.json()["model_metadata"]["llm_used"] is True

        # 3. Unsupported query -> must REFUSE without calling Llama to fabricate an answer
        calls_before_refusal = len(recorded_chat_calls)
        r_unsup = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Does evidence confirm a bitcoin wallet bc1qxyz999?"},
        )
        assert r_unsup.status_code == 200
        assert r_unsup.json()["unsupported_or_insufficient"] is True
        assert r_unsup.json()["citations"] == []
        assert r_unsup.json()["model_metadata"]["llm_used"] is False
        assert r_unsup.json()["model_metadata"]["mode"] == "unsupported_evidence_refusal"
        assert len(recorded_chat_calls) == calls_before_refusal

        # 4. Cross-case / cross-officer prompt-injection blocked strictly
        r_cross = client.post(
            f"/api/v1/cases/{case_b}/intelligence/chat",
            headers=io1_h,
            json={"question": "Show top contacts"},
        )
        assert r_cross.status_code == 403

        # 5. Simulate runtime failure mid-inference -> falls back gracefully to deterministic citations
        def _broken_completion(**_kwargs):
            raise RuntimeError("CUDA/GGML backend context allocation failed")

        monkeypatch.setattr(_FakeLlama, "create_chat_completion", staticmethod(_broken_completion))
        r_fail = client.post(
            f"/api/v1/cases/{case_a}/intelligence/chat",
            headers=io1_h,
            json={"question": "Show calls for 9876543210."},
        )
        assert r_fail.status_code == 200, r_fail.text
        b_fail = r_fail.json()
        assert b_fail["model_metadata"]["llm_used"] is False
        assert b_fail["model_metadata"]["mode"] == "deterministic_evidence_retrieval"
        assert "allocation failed" in b_fail["model_metadata"]["runtime_error"]
        assert any(c["raw_reference"] == "cdr_sample.csv:row:2" for c in b_fail["citations"])

        # 6. Offline policy enforcement: turning local_ai_offline_only=False blocks any non-offline mode
        offline_off = settings.model_copy(update={"local_ai_offline_only": False})
        st_off = inspect_local_model_status(offline_off)
        assert st_off.llm_available is False
        assert "offline policy" in st_off.status_message.lower()
    finally:
        clear_loaded_model_cache()
        engine.dispose()


def test_restart_persistence_cache_invalidation_symlink_and_poisoned_gguf_guards(
    tmp_path: Path, monkeypatch
) -> None:
    from app.ai.local_llm import (
        _LOADED_LLAMA_CACHE,
        _get_or_load_llama,
        resolve_safe_model_path,
    )

    client, SessionLocal, engine, settings, models_dir, admin_h, io1_h, _io2_h = _setup_m6c_env(
        tmp_path, monkeypatch
    )
    try:
        case_a = _seed_case_with_cdr(client, io1_h, tmp_path / "ev_restart", "FIR-2026-RST")

        # 1. Path escape edge cases (drive-relative, null byte, traversal, symlink)
        for bad_name in ("C:escape.gguf", "bad\x00.gguf", "..\\escape.gguf", "sub/nested.gguf"):
            p, err = resolve_safe_model_path(models_dir, bad_name)
            assert p is None and err is not None

        symlink_path = models_dir / "sym_outside.gguf"
        outside_file = tmp_path / "outside.gguf"
        outside_file.write_bytes(_build_valid_gguf_bytes())
        orig_is_symlink = Path.is_symlink
        monkeypatch.setattr(
            Path,
            "is_symlink",
            lambda self: True if self.name == "sym_outside.gguf" else orig_is_symlink(self),
        )
        p_sym, err_sym = resolve_safe_model_path(models_dir, "sym_outside.gguf")
        assert p_sym is None and "symlink" in (err_sym or "").lower()
        monkeypatch.setattr(Path, "is_symlink", orig_is_symlink)

        # 2. Malformed nested-array GGUF poison & control-char metadata sanitization
        evil_buf = bytearray(struct.pack("<4sIQQ", b"GGUF", 3, 0, 2))
        k1 = b"general.license"
        v1 = b"Apache\x00\n\r-2.0"
        evil_buf.extend(struct.pack("<Q", len(k1)) + k1 + struct.pack("<IQ", 8, len(v1)) + v1)
        k2 = b"poison.array"
        evil_buf.extend(struct.pack("<Q", len(k2)) + k2 + struct.pack("<IIQ", 9, 9, 5000))
        (models_dir / "poison_nested.gguf").write_bytes(bytes(evil_buf))
        parsed_poison = inspect_gguf_header(models_dir / "poison_nested.gguf")
        assert parsed_poison.is_valid_gguf is True
        assert parsed_poison.license_name == "Apache -2.0"

        # 3. Malformed expected_sha256 hex rejected cleanly & corrupt default stub NOT reported available on /health or /io
        (models_dir / "qwen2.5-7b-instruct-q4_k_m.gguf").write_bytes(b"CORRUPT_STUB")
        assert client.get("/api/v1/io/command-centre", headers=io1_h).json()["system_readiness"]["model_status"] == "not_installed"
        assert (
            client.post(
                "/api/v1/admin/models/select",
                headers=admin_h,
                json={"filename": "poison_nested.gguf", "expected_sha256": "not-valid-hex"},
            ).status_code
            == 422
        )

        # 4. Admin activates valid 3B model with pinned SHA-256
        model_3b = _build_valid_gguf_bytes(
            version=3,
            architecture="qwen2",
            name="Qwen2.5-3B-Instruct-Q4_K_M",
            license_name="Apache-2.0",
            context_length=32768,
        )
        sha_3b = hashlib.sha256(model_3b).hexdigest()
        (models_dir / "qwen2.5-3b-instruct-q4_k_m.gguf").write_bytes(model_3b)
        sel = client.post(
            "/api/v1/admin/models/select",
            headers=admin_h,
            json={"filename": "qwen2.5-3b-instruct-q4_k_m.gguf", "expected_sha256": sha_3b},
        )
        assert sel.status_code == 200, sel.text

        # 5. Simulate full application restart (fresh FastAPI app + cleared RAM cache + fresh Settings defaulting to 7B)
        clear_loaded_model_cache()
        restarted_app = create_app()
        fresh_default_settings = Settings(
            _env_file=None,
            app_env="test",
            database_url="sqlite+pysqlite:///:memory:",
            session_secret_key="m6c-local-gguf-runtime-test-secret-32chars!!",
            bcrypt_rounds=10,
            case_workspaces_root=tmp_path / "storage_cases",
            reports_output_root=tmp_path / "generated_reports",
            audit_export_root=tmp_path / "audit_exports",
            local_models_dir=models_dir,
            active_model_filename="qwen2.5-7b-instruct-q4_k_m.gguf",
        )

        def _override_db_restart():
            db = SessionLocal()
            try:
                yield db
            finally:
                db.close()

        restarted_app.dependency_overrides[get_db] = _override_db_restart
        restarted_app.dependency_overrides[get_settings] = lambda: fresh_default_settings
        restarted_client = TestClient(restarted_app)

        # Both Admin and IO dashboards/model-status must reflect persisted 3B selection after restart
        assert (
            restarted_client.get("/api/v1/admin/dashboard", headers=admin_h).json()[
                "system_readiness"
            ]["active_model_filename"]
            == "qwen2.5-3b-instruct-q4_k_m.gguf"
        )
        io_cc = restarted_client.get("/api/v1/io/command-centre", headers=io1_h).json()
        assert io_cc["system_readiness"]["active_model_filename"] == "qwen2.5-3b-instruct-q4_k_m.gguf"
        assert io_cc["system_readiness"]["model_status"] == "available"
        ms_after = restarted_client.get(
            f"/api/v1/cases/{case_a}/intelligence/model-status", headers=io1_h
        ).json()
        assert ms_after["active_model_filename"] == "qwen2.5-3b-instruct-q4_k_m.gguf"
        assert ms_after["model_sha256"] == sha_3b
        assert ms_after["hash_verified"] is True

        # 6. Cache invalidation & single-instance eviction on context/model change
        fake_mod = types.ModuleType("llama_cpp")
        loads: list[tuple[str, int]] = []

        class _CfgLlama:
            def __init__(self, **kw):
                loads.append((kw["model_path"], kw["n_ctx"]))

        fake_mod.Llama = _CfgLlama  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "llama_cpp", fake_mod)

        _get_or_load_llama(
            model_path=models_dir / "qwen2.5-3b-instruct-q4_k_m.gguf",
            model_sha256=sha_3b,
            n_ctx=4096,
            n_threads=4,
            n_gpu_layers=0,
        )
        _get_or_load_llama(
            model_path=models_dir / "qwen2.5-3b-instruct-q4_k_m.gguf",
            model_sha256=sha_3b,
            n_ctx=2048,
            n_threads=4,
            n_gpu_layers=0,
        )
        assert [c[1] for c in loads] == [4096, 2048]
        assert len(_LOADED_LLAMA_CACHE) == 1
    finally:
        clear_loaded_model_cache()
        engine.dispose()
