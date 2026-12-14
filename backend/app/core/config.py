"""Application configuration loaded strictly from environment variables / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    session_inactivity_timeout_minutes: int = Field(default=30, ge=1, le=480)
    session_absolute_timeout_hours: int = Field(default=12, ge=1, le=72)
    max_failed_login_attempts: int = Field(default=5, ge=3, le=10)
    account_lockout_minutes: int = Field(default=15, ge=1, le=120)
    bcrypt_rounds: int = Field(default=12, ge=10, le=16)

    # Local storage boundaries
    case_workspaces_root: Path = Path("./storage/cases")
    reports_output_root: Path = Path("./generated_reports")
    audit_export_root: Path = Path("./storage/audit_exports")

    # Local AI settings (offline-only)
    local_ai_backend: str = "llama_cpp"
    local_models_dir: Path = Path("./models")
    active_model_filename: str = "qwen2.5-7b-instruct-q4_k_m.gguf"
    active_model_license: str = "Apache-2.0"
    expected_model_sha256: str = Field(
        default="",
        description="Optional pinned SHA-256 hex digest for the active GGUF file",
    )
    local_ai_context_tokens: int = Field(default=4096, ge=512, le=32768)
    local_ai_max_tokens: int = Field(default=512, ge=64, le=4096)
    local_ai_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    local_ai_threads: int = Field(default=4, ge=1, le=64)
    local_ai_gpu_layers: int = Field(default=0, ge=0, le=256)
    local_ai_offline_only: bool = True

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
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
