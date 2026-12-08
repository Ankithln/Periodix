"""Application configuration settings for PERIODIX backend."""

import json
import os

from pydantic import BaseModel

DEFAULT_LOCAL_CORS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


def _normalize_database_url(raw_url: str) -> str:
    """Normalize Render/cloud Postgres URLs to SQLAlchemy psycopg3 dialect."""
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def _parse_cors_origins(raw_origins: str | None) -> list[str]:
    """Parse CORS_ORIGINS from comma-separated string or JSON list, preserving local defaults if unset."""
    if not raw_origins or not raw_origins.strip():
        return list(DEFAULT_LOCAL_CORS)

    stripped = raw_origins.strip()
    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
        except json.JSONDecodeError:
            pass

    origins = [
        origin.strip().rstrip("/")
        for origin in stripped.split(",")
        if origin.strip()
    ]
    return origins or list(DEFAULT_LOCAL_CORS)


class Settings(BaseModel):
    """Runtime settings for the PERIODIX FastAPI service."""

    app_name: str = "PERIODIX API"
    app_full_name: str = "PERIODIX: Intelligent Periodic Table & Chemistry Learning Platform"
    version: str = "1.0.0"
    current_phase: int = 7
    database_url: str = _normalize_database_url(
        os.getenv("DATABASE_URL", "sqlite:///./periodix.db")
    )
    cors_origins: list[str] = _parse_cors_origins(os.getenv("CORS_ORIGINS"))
    cors_origin_regex: str | None = os.getenv("CORS_ORIGIN_REGEX") or None
    min_attempts_for_ml: int = int(os.getenv("MIN_ATTEMPTS_FOR_ML", "10"))
    auth_secret_key: str = os.getenv(
        "AUTH_SECRET_KEY",
        "periodix-dev-auth-signing-key-change-in-production",
    )
    auth_token_ttl_seconds: int = int(os.getenv("AUTH_TOKEN_TTL_SECONDS", str(7 * 24 * 3600)))


settings = Settings()
