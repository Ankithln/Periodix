"""FastAPI endpoints for the RandomForestClassifier ML recommendation engine."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.ml.recommender import get_ml_recommendations

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


@router.get("")
def read_recommendations(db: Session = Depends(get_db)) -> dict:
    """Return cold-start fallback or live RandomForestClassifier topic recommendations."""
    return get_ml_recommendations(db)
