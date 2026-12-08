"""FastAPI endpoints for learner XP, rank tiers, and milestone badges."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.learner import LearnerProfile
from app.services.achievement_service import get_achievements_overview
from app.services.auth_service import get_current_learner

router = APIRouter(prefix="/api/achievements", tags=["achievements"])


@router.get("")
def read_achievements(
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Return earned/locked badges, XP rank progression, and active streak for the signed-in user."""
    return get_achievements_overview(db, current_learner)
