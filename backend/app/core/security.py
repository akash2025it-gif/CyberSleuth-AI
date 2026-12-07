"""Cryptographic helpers for password hashing, session tokens, and evidence integrity."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path

import bcrypt


def hash_password(plain_password: str, rounds: int = 12) -> str:
    """Hash a password using bcrypt with an explicit work factor."""
    if not plain_password:
        raise ValueError("Password must not be empty.")
    salt = bcrypt.gensalt(rounds=rounds)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash in constant time."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def generate_session_token() -> str:
    """Generate a high-entropy URL-safe session token."""
    return secrets.token_urlsafe(48)


def hash_session_token(raw_token: str, secret_key: str) -> str:
    """Compute an HMAC-SHA256 digest of a raw session token before DB storage."""
    if not secret_key:
        raise ValueError("SESSION_SECRET_KEY must be configured before hashing tokens.")
    return hmac.new(
        secret_key.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def compute_file_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 over original file bytes in read-only streaming mode."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def compute_audit_entry_hash(
    *,
    sequence_no: int,
    prev_entry_hash: str,
    actor_username: str,
    action: str,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    created_at_iso: str,
    details_canonical: str,
) -> str:
    """Compute deterministic chained SHA-256 hash for an append-only audit entry."""
    payload = "|".join(
        [
            str(sequence_no),
            prev_entry_hash,
            actor_username,
            action,
            resource_type,
            resource_id or "",
            outcome,
            created_at_iso,
            details_canonical,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
