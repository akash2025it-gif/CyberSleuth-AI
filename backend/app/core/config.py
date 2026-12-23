"""Application configuration loaded strictly from environment variables / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration for the local CyberSleuth AI backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "CyberSleuth AI"
    app_env: Literal["development", "test", "production"] = "development"
    deployment_mode: Literal["desktop", "web"] = "desktop"
    app_host: str = "127.0.0.1"
    app_port: int = 8741
    log_level: str = "INFO"

    # Database: empty by default so credentials are never hardcoded.
    database_url: str = Field(
        default="",
        description="SQLAlchemy PostgreSQL connection string from .env",
    )

    # Security & sessions
    session_secret_key: str = Field(
        default="",
        description="Random secret key configured in .env",
    )
    initial_setup_token: str = Field(
        default="",
        description="Required one-time setup token for initial admin provisioning in web mode",
    )
    session_inactivity_timeout_minutes: int = Field(default=30, ge=1, le=480)
    session_absolute_timeout_hours: int = Field(default=12, ge=1, le=72)
    max_failed_login_attempts: int = Field(default=5, ge=3, le=10)
    account_lockout_minutes: int = Field(default=15, ge=1, le=120)
    login_rate_limit_max_attempts: int = Field(default=10, ge=3, le=100)
    login_rate_limit_window_seconds: int = Field(default=300, ge=30, le=3600)
    bcrypt_rounds: int = Field(default=12, ge=10, le=16)

    # Browser cookie / CSRF settings (used in web mode & optional cookie clients)
    auth_cookie_name: str = "cs_session"
    csrf_cookie_name: str = "cs_csrf"
    cookie_secure: bool | None = None
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Local / Private Storage Boundaries
    case_workspaces_root: Path = Path("./storage/cases")
    reports_output_root: Path = Path("./generated_reports")
    audit_export_root: Path = Path("./storage/audit_exports")
    storage_backend_type: Literal["private_local", "s3_compatible", "postgres_bytea"] = "private_local"
    persistent_storage_configured: bool = False
    s3_endpoint_url: str = ""
    s3_bucket_name: str = ""
    s3_region: str = "ap-south-1"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_kms_key_id: str = ""
    max_evidence_upload_bytes: int = Field(default=100 * 1024 * 1024, ge=1024, le=2 * 1024 * 1024 * 1024)
    evidence_worker_max_workers: int = Field(default=2, ge=1, le=8)

    # Local AI settings (offline-only)
    local_ai_backend: str = "llama_cpp"
    local_models_dir: Path = Path("./models")
    active_model_filename: str = "qwen2.5-7b-instruct-q4_k_m.gguf"
    active_model_license: str = "Apache-2.0"
    expected_model_sha256: str = Field(
        default="",
        description="Optional pinned SHA-256 hex digest for the active GGUF file",
    )
    local_ai_context_tokens: int = Field(default=2048, ge=512, le=32768)
    local_ai_max_tokens: int = Field(default=140, ge=64, le=4096)
    local_ai_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    local_ai_threads: int = Field(default=4, ge=1, le=64)
    local_ai_gpu_layers: int = Field(default=0, ge=0, le=256)
    local_ai_timeout_seconds: float = Field(default=90.0, ge=5.0, le=300.0)
    llama_server_url: str = Field(
        default="",
        description="Optional loopback-only llama.cpp llama-server URL (e.g. http://127.0.0.1:8742)",
    )
    local_ai_offline_only: bool = True

    # Optional Free Hosted LLM for Synthetic Judge Demo Only (₹0 Groq Free Tier)
    groq_api_key: str = Field(
        default="",
        repr=False,
        description="Optional Groq free-tier API key; never transmitted for real officer cases.",
    )
    groq_model: str = Field(
        default="qwen/qwen3.8-27b",
        description="Active Groq free-tier model ID.",
    )
    groq_timeout_seconds: float = Field(default=20.0, ge=3.0, le=60.0)

    # Long conversation context management (M6B)
    conversation_context_token_budget: int = Field(default=1600, ge=256, le=32768)
    conversation_recent_verbatim_turns: int = Field(default=8, ge=2, le=50)

    # Optional Local OCR (Tesseract, investigator-triggered only — FR-6.1 to FR-6.5)
    tesseract_cmd_path: Path | None = Field(
        default=None,
        description="Optional explicit path to local Tesseract executable",
    )
    ocr_low_confidence_threshold: float = Field(default=70.0, ge=0.0, le=100.0)

    # Allowed local origins (Vite dev server & Electron file/custom origin)
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                import json

                parsed = json.loads(raw)
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [part.strip() for part in raw.split(",") if part.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    @property
    def effective_cookie_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.deployment_mode == "web" and self.app_env == "production"


def validate_runtime_configuration(settings: Settings) -> None:
    """Validate startup configuration, failing fast when web mode uses insecure defaults."""
    if settings.deployment_mode != "web":
        return

    errors: list[str] = []
    if settings.app_env != "production":
        errors.append("DEPLOYMENT_MODE='web' requires APP_ENV='production'.")
    if len((settings.session_secret_key or "").strip()) < 32:
        errors.append("DEPLOYMENT_MODE='web' requires SESSION_SECRET_KEY of at least 32 characters.")
    db_url = (settings.database_url or "").strip().lower()
    if not db_url or db_url.startswith("sqlite"):
        errors.append("DEPLOYMENT_MODE='web' requires a PostgreSQL DATABASE_URL (SQLite is disallowed).")
    if len((settings.initial_setup_token or "").strip()) < 16:
        errors.append(
            "DEPLOYMENT_MODE='web' requires INITIAL_SETUP_TOKEN of at least 16 characters."
        )
    if not settings.cors_origins:
        errors.append("DEPLOYMENT_MODE='web' requires explicit CORS_ORIGINS.")
    elif any(origin == "*" for origin in settings.cors_origins):
        errors.append("DEPLOYMENT_MODE='web' forbids wildcard '*' in CORS_ORIGINS.")
    if settings.storage_backend_type == "private_local" and not settings.persistent_storage_configured:
        errors.append(
            "DEPLOYMENT_MODE='web' with private_local storage requires PERSISTENT_STORAGE_CONFIGURED=true (mounted persistent volume)."
        )
    if settings.storage_backend_type == "s3_compatible" and not (
        settings.s3_bucket_name.strip() and settings.s3_access_key_id.strip() and settings.s3_secret_access_key.strip()
    ):
        errors.append(
            "DEPLOYMENT_MODE='web' with s3_compatible storage requires S3_BUCKET_NAME, S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY."
        )
    import os

    web_concurrency = int(os.environ.get("WEB_CONCURRENCY", "1") or "1")
    if web_concurrency > 1:
        errors.append(
            "In-process EvidenceJobWorker and SlidingWindowRateLimiter require single-worker execution (WEB_CONCURRENCY=1)."
        )

    if errors:
        raise RuntimeError("Invalid web production configuration: " + " ".join(errors))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
