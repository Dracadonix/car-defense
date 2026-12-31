"""Environment-based configuration. Secrets are only ever read from the environment."""

from __future__ import annotations

import base64
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEV_KEY = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DD_", env_file=".env", extra="ignore", env_ignore_empty=True)

    environment: Literal["development", "test", "production"] = "development"
    app_url: str = "http://localhost:3000"
    allowed_hosts: str = "localhost,127.0.0.1,api,testserver"
    trusted_proxy_hops: int = Field(0, ge=0, le=5)
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://dealerdefense:dealerdefense@localhost:5432/dealerdefense"
    redis_url: str | None = None

    secret_key: SecretStr = SecretStr(INSECURE_DEV_KEY)
    # Comma-separated Fernet keys; the first encrypts, all decrypt (rotation).
    encryption_keys: SecretStr | None = None
    session_ttl_hours: int = 24 * 14
    session_idle_hours: int = 72
    require_email_verification: bool = True

    storage_dir: str = "./var/storage"
    max_upload_mb: int = 15
    max_document_pages: int = 60
    clamav_host: str | None = None
    clamav_port: int = 3310
    require_malware_scan: bool = False

    anthropic_api_key: SecretStr | None = None
    ai_enabled: bool = True
    ai_model: str = "claude-opus-5-6"
    ai_model_analyst: str | None = None
    ai_model_negotiator: str | None = None
    ai_model_auditor: str | None = None
    ai_model_researcher: str | None = None
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ai_refusal_fallbacks: bool = True
    ai_max_agent_turns: int = 12
    ai_send_document_images: bool = False

    nhtsa_enabled: bool = True
    marketcheck_api_key: SecretStr | None = None

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    email_from: str = "DealerDefense <no-reply@localhost>"
    # Dealer replies go to negotiate+<token>@<inbound_email_domain> and come back through the signed webhook.
    inbound_email_domain: str | None = None
    inbound_webhook_secret: SecretStr | None = None

    stripe_secret_key: SecretStr | None = None
    stripe_webhook_secret: SecretStr | None = None

    demo_data: bool = False
    sentry_dsn: SecretStr | None = None
    metrics_token: SecretStr | None = None
    rate_limit_enabled: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def ai_configured(self) -> bool:
        return self.ai_enabled and self.anthropic_api_key is not None

    @property
    def email_configured(self) -> bool:
        return self.smtp_host is not None

    @property
    def inbound_email_configured(self) -> bool:
        return bool(self.inbound_email_domain and self.inbound_webhook_secret)

    @property
    def stripe_configured(self) -> bool:
        return bool(self.stripe_secret_key and self.stripe_webhook_secret)

    @model_validator(mode="after")
    def _production_guards(self) -> Settings:
        if self.database_url.startswith("postgresql://"):
            self.database_url = self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        if not self.is_production:
            return self
        problems = []
        key = self.secret_key.get_secret_value()
        if key == INSECURE_DEV_KEY or len(key) < 32:
            problems.append("DD_SECRET_KEY must be a random value of at least 32 characters")
        if self.encryption_keys is None:
            problems.append("DD_ENCRYPTION_KEYS must be set")
        else:
            for k in self.encryption_keys.get_secret_value().split(","):
                try:
                    if len(base64.urlsafe_b64decode(k.strip())) != 32:
                        raise ValueError
                except ValueError:
                    problems.append("DD_ENCRYPTION_KEYS must hold url-safe base64 32-byte Fernet keys")
                    break
        if not self.app_url.startswith("https://"):
            problems.append("DD_APP_URL must use https://")
        if self.demo_data:
            problems.append("DD_DEMO_DATA must be false")
        if self.require_email_verification and not self.email_configured:
            problems.append("DD_SMTP_HOST is required while DD_REQUIRE_EMAIL_VERIFICATION is true")
        if self.redis_url is None:
            problems.append("DD_REDIS_URL is required so rate limits hold across processes")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
