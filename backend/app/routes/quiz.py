"""FastAPI endpoints for Quiz Arena, adaptive sessions, and quiz attempt history."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.learner import LearnerProfile
from app.services.auth_service import get_current_learner
from app.services.quiz_service import (
    get_quiz_history,
    get_quiz_metadata,
    start_quiz_session,
    submit_quiz_answer,
)

router = APIRouter(prefix="/api/quiz", tags=["quiz"])


class QuizStartRequest(BaseModel):
    topic: str = Field(default="Mixed")
    difficulty: str = Field(default="easy")
    mode: str = Field(default="adaptive")
    num_questions: int = Field(default=5, ge=3, le=15)


class QuizAnswerRequest(BaseModel):
    session_id: str
    question_id: str
    selected_option: str | None = None
    response_time_ms: float = Field(..., ge=0.0, le=120000.0)
    timed_out: bool = False


@router.get("/meta")
def read_quiz_meta() -> dict:
    """Return supported quiz topics, difficulty levels, and bank size."""
    return get_quiz_metadata()


@router.post("/start")
def start_quiz(
    payload: QuizStartRequest,
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Start a persistent quiz session for the authenticated learner."""
    return start_quiz_session(
        db=db,
        learner=current_learner,
        topic=payload.topic,
        difficulty=payload.difficulty,
        mode=payload.mode,
        num_questions=payload.num_questions,
    )


@router.post("/answer")
def answer_quiz(
    payload: QuizAnswerRequest,
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Evaluate answer, enforce session ownership, log response time, and adapt difficulty."""
    try:
        return submit_quiz_answer(
            db=db,
            learner=current_learner,
            session_id=payload.session_id,
            question_id=payload.question_id,
            selected_option=payload.selected_option,
            response_time_ms=payload.response_time_ms,
            timed_out=payload.timed_out,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history")
def read_quiz_history(
    limit: int = Query(default=20, ge=1, le=100),
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Return persisted quiz attempts for the authenticated learner."""
    items = get_quiz_history(db=db, learner=current_learner, limit=limit)
    return {"count": len(items), "attempts": items}
