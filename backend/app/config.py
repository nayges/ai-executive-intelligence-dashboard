"""Application configuration loaded from environment variables (never from source code)."""
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Executive Intelligence Dashboard"
    # demo: open access on localhost, deterministic template narrator, synthetic data.
    # production: every /api route except health/meta requires X-API-Key (role-scoped).
    app_mode: Literal["demo", "production"] = "demo"
    database_url: str = "postgresql+psycopg://execdash:execdash_local_dev@localhost:5432/execdash"
    sample_data_dir: str = "../sample-data"

    # Business calendar: every order timestamp is converted to this zone before it gets a business date.
    reporting_timezone: str = "America/Toronto"
    # Freshness SLA per source (hours since the newest record).
    freshness_sla_hours_sales: int = Field(default=36, ge=1)
    freshness_sla_hours_operations: int = Field(default=48, ge=1)

    max_upload_bytes: int = Field(default=10_000_000, ge=1024)
    max_upload_rows: int = Field(default=200_000, ge=10)

    # Optional LLM narrator (OpenAI-compatible). Disabled unless a key is set. Its output is
    # validated by the same grounding checker; ungrounded output is rejected (template fallback).
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_api_key: SecretStr | None = None
    llm_timeout_s: float = Field(default=20.0, gt=0, le=120)
    llm_max_retries: int = Field(default=1, ge=0, le=3)

    # Optional report delivery webhook (e.g. an n8n or Slack incoming webhook). An external write:
    # disabled unless configured AND the report was approved by a named human AND confirm=true.
    report_webhook_url: SecretStr | None = None
    webhook_timeout_s: float = Field(default=10.0, gt=0, le=60)

    admin_api_key: SecretStr | None = None
    viewer_api_key: SecretStr | None = None

    cors_origins: str = "http://localhost:5320,http://127.0.0.1:5320,http://localhost:8080"
    rate_limit_per_minute: int = Field(default=600, ge=1)
    max_request_bytes: int = Field(default=12_000_000, ge=1024)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def openai_enabled(self) -> bool:
        return self.openai_api_key is not None and bool(self.openai_api_key.get_secret_value().strip())

    @property
    def webhook_enabled(self) -> bool:
        return self.report_webhook_url is not None and bool(self.report_webhook_url.get_secret_value().strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
