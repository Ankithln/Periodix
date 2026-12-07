"""Dashboard telemetry and learner profile API routes."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.dashboard_service import get_dashboard_summary, update_learner_profile

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


class ProfileUpdateRequest(BaseModel):
    """Validated payload for updating the learner profile."""

    display_name: str = Field(..., min_length=2, max_length=100)
    focus_goal: str = Field(..., min_length=3, max_length=160)

    @field_validator("display_name", "focus_goal")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace only.")
        return stripped


@router.get("/summary")
def read_dashboard_summary(db: Session = Depends(get_db)) -> dict:
    """Return real dashboard statistics, activity log, cold-start state, and phase roadmap."""
    return get_dashboard_summary(db)


@router.patch("/profile")
def patch_learner_profile(payload: ProfileUpdateRequest, db: Session = Depends(get_db)) -> dict:
    """Persist updated learner display name and study focus to SQLite."""
    learner = update_learner_profile(db, payload.display_name, payload.focus_goal)
    return {
        "id": learner.id,
        "username": learner.username,
        "display_name": learner.display_name,
        "focus_goal": learner.focus_goal,
        "xp": learner.xp,
        "streak_days": learner.streak_days,
        "last_active_at": learner.last_active_at.isoformat() if learner.last_active_at else None,
        "created_at": learner.created_at.isoformat(),
    }
