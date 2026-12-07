"""Health and system telemetry endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    """Verify API availability and live SQLite database connectivity."""
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        db_status = f"error: {exc.__class__.__name__}"

    return {
        "status": "online" if db_status == "connected" else "degraded",
        "app_name": settings.app_name,
        "version": settings.version,
        "current_phase": settings.current_phase,
        "database": db_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
