"""Private server-managed evidence storage abstraction (Stage 2)."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

from fastapi import HTTPException, status

ALLOWED_UPLOAD_EXTENSIONS = frozenset(
    {
        ".csv",
        ".tsv",
        ".txt",
        ".xlsx",
        ".xls",
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".tif",
        ".tiff",
        ".bmp",
    }
)

BLOCKED_EXECUTABLE_EXTENSIONS = frozenset(
    {
        ".exe",
        ".dll",
        ".bat",
        ".cmd",
        ".ps1",
        ".vbs",
        ".js",
        ".jse",
        ".msi",
        ".scr",
        ".com",
        ".sh",
        ".py",
        ".jar",
        ".elf",
    }
)

_MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF-",),
    ".xlsx": (b"PK\x03\x04",),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".tif": (b"II*\x00", b"MM\x00*"),
    ".tiff": (b"II*\x00", b"MM\x00*"),
    ".bmp": (b"BM",),
}

_EXECUTABLE_MAGIC_PREFIXES = (
    b"MZ",        # Windows PE/EXE/DLL
    b"\x7fELF",   # Linux ELF
    b"#!",        # Script shebang
)


@dataclass(frozen=True)
class StoredEvidenceObject:
    storage_backend: str
    storage_key: str
    sanitized_filename: str
    file_extension: str
    file_size_bytes: int
    sha256_hash: str


class EvidenceStorageBackend(Protocol):
    """Storage interface designed to allow future encrypted object storage backends."""

    backend_name: str

    def save_stream(
        self,
        *,
        case_id: uuid.UUID,
        original_filename: str,
        stream: BinaryIO,
        max_bytes: int,
    ) -> StoredEvidenceObject: ...

    def resolve_local_path(self, *, case_id: uuid.UUID, storage_key: str) -> Path: ...

    def delete_object(self, *, case_id: uuid.UUID, storage_key: str) -> None: ...


def sanitize_upload_filename(raw_filename: str | None) -> tuple[str, str]:
    """Sanitize client filename, reject path traversal/symlinks/executables, return (clean_name, ext)."""
    raw = (raw_filename or "").strip()
    if not raw or "\x00" in raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload filename.",
        )
    if "/" in raw or "\\" in raw or ".." in raw:
        # Check for explicit path traversal attempts before basename extraction
        if ".." in raw.replace("\\", "/").split("/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Path traversal characters are not permitted in upload filenames.",
            )
    base = Path(raw.replace("\\", "/")).name
    if not base or base in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload filename.",
        )
    ext = Path(base).suffix.lower()
    if ext in BLOCKED_EXECUTABLE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Executable or script file type '{ext}' is strictly prohibited.",
        )
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported evidence file extension '{ext or '(none)'}'.",
        )
    stem = Path(base).stem
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-") or "evidence"
    clean_name = f"{safe_stem[:120]}{ext}"
    return clean_name, ext


def _validate_file_header(ext: str, header: bytes) -> None:
    if not header:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    for exe_magic in _EXECUTABLE_MAGIC_PREFIXES:
        if header.startswith(exe_magic):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Executable binary or script content is not permitted.",
            )
    expected_sigs = _MAGIC_SIGNATURES.get(ext)
    if expected_sigs and not any(header.startswith(sig) for sig in expected_sigs):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content signature does not match declared '{ext}' evidence format.",
        )


class LocalPrivateEvidenceStorage:
    """Private per-case filesystem storage isolated outside public web directories."""

    backend_name = "private_local"

    def __init__(self, workspaces_root: Path) -> None:
        self.workspaces_root = Path(workspaces_root).resolve()

    def _case_evidence_dir(self, case_id: uuid.UUID) -> Path:
        self.workspaces_root.mkdir(parents=True, exist_ok=True)
        target = (self.workspaces_root / str(case_id) / "evidence").resolve()
        target.relative_to(self.workspaces_root)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def save_stream(
        self,
        *,
        case_id: uuid.UUID,
        original_filename: str,
        stream: BinaryIO,
        max_bytes: int,
    ) -> StoredEvidenceObject:
        clean_name, ext = sanitize_upload_filename(original_filename)
        ev_dir = self._case_evidence_dir(case_id)
        tmp_path = ev_dir / f".tmp_{uuid.uuid4().hex}"
        storage_key = f"{uuid.uuid4().hex}_{clean_name}"
        final_path = (ev_dir / storage_key).resolve()
        final_path.relative_to(ev_dir)

        hasher = hashlib.sha256()
        total_bytes = 0
        header_buf = bytearray()
        chunk_size = 64 * 1024

        try:
            with tmp_path.open("wb") as out:
                while True:
                    chunk = stream.read(chunk_size)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail=f"Uploaded file '{clean_name}' exceeds maximum permitted size ({max_bytes} bytes).",
                        )
                    if len(header_buf) < 32:
                        needed = 32 - len(header_buf)
                        header_buf.extend(chunk[:needed])
                    hasher.update(chunk)
                    out.write(chunk)

            _validate_file_header(ext, bytes(header_buf))
            os.replace(tmp_path, final_path)
            try:
                os.chmod(final_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            except OSError:
                pass
            return StoredEvidenceObject(
                storage_backend=self.backend_name,
                storage_key=storage_key,
                sanitized_filename=clean_name,
                file_extension=ext,
                file_size_bytes=total_bytes,
                sha256_hash=hasher.hexdigest(),
            )
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def resolve_local_path(self, *, case_id: uuid.UUID, storage_key: str) -> Path:
        if not storage_key or "/" in storage_key or "\\" in storage_key or ".." in storage_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid evidence storage key.",
            )
        ev_dir = self._case_evidence_dir(case_id)
        raw_target = ev_dir / storage_key
        if raw_target.is_symlink():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Symlinked storage object rejected.",
            )
        resolved = raw_target.resolve()
        resolved.relative_to(ev_dir)
        return resolved

    def delete_object(self, *, case_id: uuid.UUID, storage_key: str) -> None:
        try:
            target = self.resolve_local_path(case_id=case_id, storage_key=storage_key)
            if target.exists():
                try:
                    os.chmod(target, stat.S_IWUSR | stat.S_IRUSR)
                except OSError:
                    pass
                target.unlink(missing_ok=True)
        except Exception:
            pass


class S3CompatibleEvidenceStorage:
    """Private S3-compatible object storage backend with streaming SHA-256 verification and SSE."""

    backend_name = "s3_compatible"

    def __init__(
        self,
        *,
        bucket_name: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        endpoint_url: str = "",
        kms_key_id: str = "",
        local_cache_root: Path = Path("./storage/cases"),
        client: Any | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.kms_key_id = kms_key_id.strip()
        self.local_cache_root = Path(local_cache_root).resolve()
        if client is not None:
            self._client = client
        else:
            try:
                import boto3
            except ImportError as exc:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="boto3 package is required for s3_compatible evidence storage.",
                ) from exc
            kwargs: dict[str, Any] = {
                "region_name": region,
                "aws_access_key_id": access_key_id,
                "aws_secret_access_key": secret_access_key,
            }
            if endpoint_url.strip():
                kwargs["endpoint_url"] = endpoint_url.strip()
            self._client = boto3.client("s3", **kwargs)

    def _object_key(self, case_id: uuid.UUID, storage_key: str) -> str:
        return f"cases/{case_id}/evidence/{storage_key}"

    def save_stream(
        self,
        *,
        case_id: uuid.UUID,
        original_filename: str,
        stream: BinaryIO,
        max_bytes: int,
    ) -> StoredEvidenceObject:
        clean_name, ext = sanitize_upload_filename(original_filename)
        storage_key = f"{uuid.uuid4().hex}_{clean_name}"
        cache_dir = (self.local_cache_root / str(case_id) / "evidence").resolve()
        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = cache_dir / f".tmp_s3_{uuid.uuid4().hex}"

        hasher = hashlib.sha256()
        total_bytes = 0
        header_buf = bytearray()
        chunk_size = 64 * 1024

        try:
            with tmp_path.open("wb") as out:
                while True:
                    chunk = stream.read(chunk_size)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail=f"Uploaded file '{clean_name}' exceeds maximum permitted size ({max_bytes} bytes).",
                        )
                    if len(header_buf) < 32:
                        header_buf.extend(chunk[: 32 - len(header_buf)])
                    hasher.update(chunk)
                    out.write(chunk)

            _validate_file_header(ext, bytes(header_buf))
            put_kwargs: dict[str, Any] = {
                "Bucket": self.bucket_name,
                "Key": self._object_key(case_id, storage_key),
                "ServerSideEncryption": "aws:kms" if self.kms_key_id else "AES256",
            }
            if self.kms_key_id:
                put_kwargs["SSEKMSKeyId"] = self.kms_key_id
            with tmp_path.open("rb") as body_fh:
                put_kwargs["Body"] = body_fh
                self._client.put_object(**put_kwargs)

            return StoredEvidenceObject(
                storage_backend=self.backend_name,
                storage_key=storage_key,
                sanitized_filename=clean_name,
                file_extension=ext,
                file_size_bytes=total_bytes,
                sha256_hash=hasher.hexdigest(),
            )
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def resolve_local_path(self, *, case_id: uuid.UUID, storage_key: str) -> Path:
        if not storage_key or "/" in storage_key or "\\" in storage_key or ".." in storage_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid evidence storage key.",
            )
        cache_dir = (self.local_cache_root / str(case_id) / "evidence").resolve()
        cache_dir.mkdir(parents=True, exist_ok=True)
        local_path = (cache_dir / storage_key).resolve()
        local_path.relative_to(cache_dir)
        if not local_path.exists():
            tmp_dl = cache_dir / f".tmp_dl_{uuid.uuid4().hex}"
            try:
                resp = self._client.get_object(
                    Bucket=self.bucket_name,
                    Key=self._object_key(case_id, storage_key),
                )
                with tmp_dl.open("wb") as fh:
                    fh.write(resp["Body"].read())
                os.replace(tmp_dl, local_path)
            finally:
                if tmp_dl.exists():
                    tmp_dl.unlink(missing_ok=True)
        return local_path

    def delete_object(self, *, case_id: uuid.UUID, storage_key: str) -> None:
        try:
            self._client.delete_object(
                Bucket=self.bucket_name,
                Key=self._object_key(case_id, storage_key),
            )
        except Exception:
            pass


class PostgresByteaEvidenceStorage:
    """Persistent evidence storage backed by PostgreSQL BYTEA (evidence_blobs) with local read cache."""

    backend_name = "postgres_bytea"

    def __init__(self, *, database_url: str, local_cache_root: Path) -> None:
        self.database_url = database_url
        self.local_cache_root = Path(local_cache_root)

    def save_stream(
        self,
        *,
        case_id: uuid.UUID,
        original_filename: str,
        stream: BinaryIO,
        max_bytes: int,
    ) -> StoredEvidenceObject:
        from app.db.session import get_session_factory
        from app.models.evidence import EvidenceBlob

        clean_name, ext = sanitize_upload_filename(original_filename)
        storage_key = f"{uuid.uuid4().hex}_{clean_name}"
        hasher = hashlib.sha256()
        total_bytes = 0
        header_buf = bytearray()
        chunks: list[bytes] = []
        chunk_size = 64 * 1024

        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Uploaded file '{clean_name}' exceeds maximum permitted size ({max_bytes} bytes).",
                )
            if len(header_buf) < 32:
                header_buf.extend(chunk[: 32 - len(header_buf)])
            hasher.update(chunk)
            chunks.append(chunk)

        _validate_file_header(ext, bytes(header_buf))
        payload_bytes = b"".join(chunks)
        sha256_hex = hasher.hexdigest()

        session_factory = get_session_factory(self.database_url)
        with session_factory() as db:
            db.add(
                EvidenceBlob(
                    case_id=case_id,
                    storage_key=storage_key,
                    content_bytes=payload_bytes,
                    file_size_bytes=total_bytes,
                    sha256_hash=sha256_hex,
                )
            )
            db.commit()

        # Populate local cache for immediate parsing/download without extra DB round-trip.
        cache_dir = (self.local_cache_root / str(case_id) / "evidence").resolve()
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = (cache_dir / storage_key).resolve()
        cache_path.relative_to(cache_dir)
        tmp_path = cache_dir / f".tmp_pg_{uuid.uuid4().hex}"
        try:
            with tmp_path.open("wb") as fh:
                fh.write(payload_bytes)
            os.replace(tmp_path, cache_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

        return StoredEvidenceObject(
            storage_backend=self.backend_name,
            storage_key=storage_key,
            sanitized_filename=clean_name,
            file_extension=ext,
            file_size_bytes=total_bytes,
            sha256_hash=sha256_hex,
        )

    def resolve_local_path(self, *, case_id: uuid.UUID, storage_key: str) -> Path:
        from sqlalchemy import select
        from app.db.session import get_session_factory
        from app.models.evidence import EvidenceBlob

        if not storage_key or "/" in storage_key or "\\" in storage_key or ".." in storage_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid evidence storage key.",
            )
        cache_dir = (self.local_cache_root / str(case_id) / "evidence").resolve()
        cache_dir.mkdir(parents=True, exist_ok=True)
        local_path = (cache_dir / storage_key).resolve()
        local_path.relative_to(cache_dir)
        if not local_path.exists():
            session_factory = get_session_factory(self.database_url)
            with session_factory() as db:
                blob = db.execute(
                    select(EvidenceBlob).where(
                        EvidenceBlob.case_id == case_id,
                        EvidenceBlob.storage_key == storage_key,
                    )
                ).scalar_one_or_none()
            if blob is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Evidence content not found in PostgreSQL storage.",
                )
            tmp_dl = cache_dir / f".tmp_pg_dl_{uuid.uuid4().hex}"
            try:
                with tmp_dl.open("wb") as fh:
                    fh.write(blob.content_bytes)
                os.replace(tmp_dl, local_path)
            finally:
                if tmp_dl.exists():
                    tmp_dl.unlink(missing_ok=True)
        return local_path

    def delete_object(self, *, case_id: uuid.UUID, storage_key: str) -> None:
        from sqlalchemy import delete
        from app.db.session import get_session_factory
        from app.models.evidence import EvidenceBlob

        session_factory = get_session_factory(self.database_url)
        with session_factory() as db:
            db.execute(
                delete(EvidenceBlob).where(
                    EvidenceBlob.case_id == case_id,
                    EvidenceBlob.storage_key == storage_key,
                )
            )
            db.commit()
        try:
            cache_dir = (self.local_cache_root / str(case_id) / "evidence").resolve()
            local_path = (cache_dir / storage_key).resolve()
            local_path.relative_to(cache_dir)
            if local_path.exists():
                local_path.unlink(missing_ok=True)
        except Exception:
            pass


def get_evidence_storage(settings: Any) -> EvidenceStorageBackend:
    """Factory returning the configured private evidence storage backend."""
    backend_type = getattr(settings, "storage_backend_type", "private_local")
    if backend_type == "postgres_bytea":
        return PostgresByteaEvidenceStorage(
            database_url=settings.database_url,
            local_cache_root=settings.case_workspaces_root,
        )
    if backend_type == "s3_compatible":
        return S3CompatibleEvidenceStorage(
            bucket_name=settings.s3_bucket_name,
            region=settings.s3_region,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
            endpoint_url=settings.s3_endpoint_url,
            kms_key_id=getattr(settings, "s3_kms_key_id", ""),
            local_cache_root=settings.case_workspaces_root,
        )
    return LocalPrivateEvidenceStorage(settings.case_workspaces_root)
