"""Unit tests for production environment variable parsing and database URL normalization."""

from app.config import DEFAULT_LOCAL_CORS, _normalize_database_url, _parse_cors_origins


def test_database_url_normalization():
    """Verify postgres:// and postgresql:// normalize to postgresql+psycopg:// while SQLite stays intact."""
    assert (
        _normalize_database_url("postgres://user:pass@host:5432/periodix")
        == "postgresql+psycopg://user:pass@host:5432/periodix"
    )
    assert (
        _normalize_database_url("postgresql://user:pass@host:5432/periodix")
        == "postgresql+psycopg://user:pass@host:5432/periodix"
    )
    assert (
        _normalize_database_url("sqlite:///./periodix.db")
        == "sqlite:///./periodix.db"
    )


def test_cors_origins_parsing():
    """Verify comma-separated, JSON array, and fallback local CORS origin parsing."""
    assert _parse_cors_origins(None) == DEFAULT_LOCAL_CORS
    assert _parse_cors_origins("") == DEFAULT_LOCAL_CORS
    assert _parse_cors_origins(
        "https://periodix.vercel.app/, http://localhost:5173"
    ) == ["https://periodix.vercel.app", "http://localhost:5173"]
    assert _parse_cors_origins(
        '["https://periodix.vercel.app/", "https://custom.example.org"]'
    ) == ["https://periodix.vercel.app", "https://custom.example.org"]
