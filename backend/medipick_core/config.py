"""
MediPick Core — Shared settings.

Every value that shared core code needs lives here. Backends subclass
`CoreSettings` (adding app-only fields) and call `configure_core(settings)`, so
core code and the app read exactly the same values from env vars / `.env`.

Core modules must never call os.getenv directly — use `get_core_settings()`.
"""
from __future__ import annotations

import json
from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_ENVS = ("development", "dev", "test")
INSECURE_JWT_SECRETS = ("change-me-in-production", "secret", "")
INSECURE_WEBHOOK_SECRETS = ("dev-payment-webhook-secret", "dev-webhook-secret", "")


class CoreSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Environment ───────────────────────────────────────────────────────────
    APP_ENV: str = "development"
    APP_UTC_OFFSET_MINUTES: int = 330  # Sri Lanka, UTC+05:30 (no DST)

    # ── Database (shared by both backends) ───────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://medipick:password@localhost:5433/medipick_db"
    DATABASE_SSL: str = ""  # "true"/"require" to force TLS (Cloud SQL public IP, Supabase)

    # ── JWT (one secret: staff tokens are accepted by the customer backend) ──
    JWT_SECRET_KEY: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # ── Order lifecycle (statutory / business rules) ──────────────────────────
    PICKUP_WINDOW_HOURS: int = 48
    PICKUP_EXTENSION_HOURS: int = 24
    STRIKE_LIMIT: int = 3
    LOCKOUT_HOURS: int = 2
    LOCKOUT_ESCALATED_HOURS: int = 24
    STRIKE_ROLLING_WINDOW_DAYS: int = 30
    STRIKE_RECOVERY_PICKUPS: int = 3

    # ── Storage ───────────────────────────────────────────────────────────────
    PUBLIC_BASE_URL: str = "http://localhost:8000"
    STORAGE_BACKEND: str = "local"  # "local" or "gcs"
    STORAGE_SIGNING_KEY: str = ""
    GCS_BUCKET_NAME: str = "medipick-dev-513302-app-data"
    UPLOAD_DIR: str = "uploads"
    UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024
    UPLOAD_URL_EXPIRE_SECONDS: int = 300
    DOWNLOAD_URL_EXPIRE_SECONDS: int = 900  # prescriptions: 15 minutes max

    # ── Payments (Pay at Counter is live; online payment is built but switched off) ──
    ONLINE_PAYMENTS_ENABLED: bool = False
    PAYMENT_GATEWAY: str = "mock"
    PAYMENT_WEBHOOK_SECRET: str = "dev-payment-webhook-secret"
    STRIPE_WEBHOOK_SECRET: str = ""

    # ── Rate limiting (in-process memory; no Redis — zero-cost rule) ─────────
    RATE_LIMIT_STORAGE_URI: str = "memory://"

    # ── Notifications ─────────────────────────────────────────────────────────
    EXPO_PUSH_ENABLED: bool = False

    # ── CORS ──────────────────────────────────────────────────────────────────
    CORS_ORIGINS: list[str] = [
        "http://localhost:19006",
        "http://localhost:8081",
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:8000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @property
    def is_development(self) -> bool:
        return self.APP_ENV.lower() in ("development", "dev")

    @property
    def is_production_like(self) -> bool:
        return self.APP_ENV.lower() not in DEV_ENVS

    @property
    def webhook_secret(self) -> str:
        return self.STRIPE_WEBHOOK_SECRET or self.PAYMENT_WEBHOOK_SECRET

    @model_validator(mode="after")
    def validate_security(self):
        if not self.STORAGE_SIGNING_KEY:
            self.STORAGE_SIGNING_KEY = self.JWT_SECRET_KEY
        if self.is_production_like:
            if self.JWT_SECRET_KEY in INSECURE_JWT_SECRETS:
                raise ValueError("SECURITY ALERT: JWT_SECRET_KEY must be configured in production.")
            if self.ONLINE_PAYMENTS_ENABLED and self.webhook_secret in INSECURE_WEBHOOK_SECRETS:
                raise ValueError("SECURITY ALERT: PAYMENT_WEBHOOK_SECRET must be configured in production.")
        return self


_configured: CoreSettings | None = None


def configure_core(settings: CoreSettings) -> None:
    """Called once by each backend's config module with its Settings instance."""
    global _configured
    _configured = settings
    _default_settings.cache_clear()


@lru_cache(maxsize=1)
def _default_settings() -> CoreSettings:
    return CoreSettings()


def get_core_settings() -> CoreSettings:
    """The active settings: the backend's instance if configured, else env / .env."""
    return _configured if _configured is not None else _default_settings()
