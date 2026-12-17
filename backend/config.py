"""Application settings, loaded from environment variables (see ../.env.example)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).parent / ".env", extra="ignore")

    upload_dir: str = str(Path(__file__).parent / "uploads")
    demo_simple_logins: bool = False  # short demo logins; ignored in production
    ai_enabled: bool = False  # sends aggregated figures to Anthropic
    ai_model: str = "claude-opus-5-5"
    accounting_webhook_url: str | None = None
    accounting_webhook_secret: str | None = None
    accounting_organization: str | None = None  # slug of the only organization that may send
    smtp_starttls: bool = True
    smtp_ca_file: str | None = None  # private CA for the mail server
    environment: Literal["development", "demo", "production", "test"] = "development"
    database_url: str
    redis_url: str | None = None

    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    cookie_secure: bool = True

    login_max_attempts: int = 5
    lockout_minutes: int = 15
    rate_limit_login_per_minute: int = 20
    password_reset_minutes: int = 30

    frontend_url: str = "http://localhost:5173"
    cors_origins: str = ""

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _production_safety(self) -> "Settings":
        if self.environment == "production":
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if not self.redis_url:
                raise ValueError("REDIS_URL is required in production (shared rate limiting)")
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS origin is not allowed")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
