"""FastAPI endpoints for learner XP, rank tiers, and milestone badges."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.achievement_service import get_achievements_overview
from app.services.dashboard_service import ensure_default_learner

router = APIRouter(prefix="/api/achievements", tags=["achievements"])


@router.get("")
def read_achievements(db: Session = Depends(get_db)) -> dict:
    """Return earned/locked badges, XP rank progression, and active streak."""
    learner = ensure_default_learner(db)
    return get_achievements_overview(db, learner)
