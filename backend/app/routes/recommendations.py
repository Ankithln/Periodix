"""FastAPI endpoints for the RandomForestClassifier ML recommendation engine."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.ml.recommender import get_ml_recommendations
from app.models.learner import LearnerProfile
from app.services.auth_service import get_current_learner

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


@router.get("")
def read_recommendations(
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Return cold-start fallback or live RandomForestClassifier predictions for the signed-in user."""
    return get_ml_recommendations(db, current_learner)
