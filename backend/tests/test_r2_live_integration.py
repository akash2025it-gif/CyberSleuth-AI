"""Live Cloudflare R2 / S3-compatible private evidence storage verification.

Skipped cleanly unless CYBERSLEUTH_TEST_R2_ENDPOINT, CYBERSLEUTH_TEST_R2_BUCKET,
CYBERSLEUTH_TEST_R2_ACCESS_KEY_ID, and CYBERSLEUTH_TEST_R2_SECRET_ACCESS_KEY are set.
"""

from __future__ import annotations

import hashlib
import io
import os
import uuid
from pathlib import Path

import pytest

from app.storage.evidence_storage import S3CompatibleEvidenceStorage


def _r2_env() -> dict[str, str] | None:
    endpoint = os.environ.get("CYBERSLEUTH_TEST_R2_ENDPOINT", "").strip()
    bucket = os.environ.get("CYBERSLEUTH_TEST_R2_BUCKET", "").strip()
    access_key = os.environ.get("CYBERSLEUTH_TEST_R2_ACCESS_KEY_ID", "").strip()
    secret_key = os.environ.get("CYBERSLEUTH_TEST_R2_SECRET_ACCESS_KEY", "").strip()
    region = os.environ.get("CYBERSLEUTH_TEST_R2_REGION", "auto").strip() or "auto"
    if not (endpoint and bucket and access_key and secret_key):
        return None
    return {
        "endpoint": endpoint,
        "bucket": bucket,
        "access_key": access_key,
        "secret_key": secret_key,
        "region": region,
    }


def test_live_r2_upload_sha256_roundtrip_and_cleanup(tmp_path: Path) -> None:
    cfg = _r2_env()
    if cfg is None:
        pytest.skip(
            "Cloudflare R2 credentials not configured (set CYBERSLEUTH_TEST_R2_* env vars to run)."
        )

    storage = S3CompatibleEvidenceStorage(
        bucket_name=cfg["bucket"],
        region=cfg["region"],
        access_key_id=cfg["access_key"],
        secret_access_key=cfg["secret_key"],
        endpoint_url=cfg["endpoint"],
        local_cache_root=tmp_path / "cache",
    )
    case_id = uuid.uuid4()
    payload = b"calling_number,called_number\n919884455667,919840011223\n"
    expected_sha256 = hashlib.sha256(payload).hexdigest()

    stored = storage.save_stream(
        case_id=case_id,
        original_filename="synthetic_r2_probe.csv",
        stream=io.BytesIO(payload),
        max_bytes=1024 * 1024,
    )
    try:
        assert stored.sha256_hash == expected_sha256
        # Force fresh download by clearing local cache
        cached = tmp_path / "cache" / str(case_id) / "evidence" / stored.storage_key
        if cached.exists():
            cached.unlink()
        downloaded_path = storage.resolve_local_path(case_id=case_id, storage_key=stored.storage_key)
        assert downloaded_path.exists()
        assert hashlib.sha256(downloaded_path.read_bytes()).hexdigest() == expected_sha256
    finally:
        storage.delete_object(case_id=case_id, storage_key=stored.storage_key)
