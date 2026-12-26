"""Configuration for the Payment Service."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class PaymentSettings(BaseSettings):
    """Environment-driven settings for Payment Service."""

    app_env: str = "development"
    log_level: str = "INFO"

    payment_database_url: str = "postgresql+psycopg2://opspilot:opspilot@localhost:5432/payments"
    payment_pool_size: int = 2
    payment_max_overflow: int = 0
    payment_pool_timeout: int = 2

    enable_fault_injection: bool = True
    fault_admin_token: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_payment_settings() -> PaymentSettings:
    """Return cached Payment Service settings."""
    return PaymentSettings()
