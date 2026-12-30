"""Environment-driven application configuration."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_name: str = "OpsPilot"
    app_env: str = "development"
    log_level: str = "INFO"
    backend_url: str = "http://localhost:8000"

    database_url: str = "sqlite:///./opspilot.db"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_timeout_seconds: int = 30
    groq_max_retries: int = 2
    groq_max_tokens: int = 2000
    groq_reasoning_effort: str = "low"

    payment_service_url: str = "http://127.0.0.1:8001"
    remediation_admin_token: str = ""
    approver_tokens: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
