"""FastAPI endpoints for PYQ Examination Bank, Multi-Format Quizzes, Flagging, and Attempt History."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.learner import LearnerProfile
from app.services.auth_service import get_current_learner
from app.services.quiz_service import (
    flag_question_for_review,
    get_quiz_history,
    get_quiz_metadata,
    list_pyq_questions,
    start_quiz_session,
    submit_quiz_answer,
)

router = APIRouter(prefix="/api/quiz", tags=["quiz"])


class QuizStartRequest(BaseModel):
    topic: str = Field(default="Mixed")
    difficulty: str = Field(default="easy")
    mode: str = Field(default="adaptive")
    num_questions: int = Field(default=5, ge=1, le=30)
    examination_code: str = Field(default="all")
    board_code: str = Field(default="all")
    class_code: str = Field(default="all")
    state_board: str | None = Field(default=None)
    exam_year: int | None = Field(default=None)
    chapter: str = Field(default="all")
    question_type: str = Field(default="all")
    source_category: str = Field(default="all")
    practice_mode: str | None = Field(default=None)
    custom_exam_name: str | None = Field(default=None, max_length=120)


class QuizAnswerRequest(BaseModel):
    session_id: str
    question_id: str
    selected_option: str | None = None
    selected_options: list[str] | None = None
    numerical_answer: float | str | None = None
    match_mapping: dict[str, str] | None = None
    descriptive_answer: str | None = None
    response_time_ms: float = Field(..., ge=0.0, le=120000.0)
    timed_out: bool = False


class FlagQuestionRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


@router.get("/meta")
def read_quiz_meta(db: Session = Depends(get_db)) -> dict:
    """Return examination boards, classes, states, chapters, formats, and PYQ verification report."""
    return get_quiz_metadata(db)


@router.get("/questions")
def browse_pyq_questions(
    examination_code: str = Query(default="all"),
    board_code: str = Query(default="all"),
    class_code: str = Query(default="all"),
    state_board: str | None = Query(default=None),
    exam_year: int | None = Query(default=None),
    chapter: str = Query(default="all"),
    topic: str = Query(default="Mixed"),
    difficulty: str = Query(default="all"),
    question_type: str = Query(default="all"),
    source_category: str = Query(default="all"),
    include_disputed: bool = Query(default=False),
    summary_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    """Browse and filter verified PYQs and PYQ-style practice questions."""
    return list_pyq_questions(
        db,
        examination_code=examination_code,
        board_code=board_code,
        class_code=class_code,
        state_board=state_board,
        exam_year=exam_year,
        chapter=chapter,
        topic=topic,
        difficulty=difficulty,
        question_type=question_type,
        source_category=source_category,
        include_disputed=include_disputed,
        summary_only=summary_only,
    )


@router.post("/questions/{question_id}/flag")
def flag_question(
    question_id: str,
    payload: FlagQuestionRequest,
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Flag a question answer key as disputed/incomplete for manual review."""
    try:
        return flag_question_for_review(db, current_learner, question_id, payload.reason)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/start")
def start_quiz(
    payload: QuizStartRequest,
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Start a persistent PYQ/adaptive quiz session for the authenticated learner."""
    try:
        return start_quiz_session(
            db=db,
            learner=current_learner,
            topic=payload.topic,
            difficulty=payload.difficulty,
            mode=payload.mode,
            num_questions=payload.num_questions,
            examination_code=payload.examination_code,
            board_code=payload.board_code,
            class_code=payload.class_code,
            state_board=payload.state_board,
            exam_year=payload.exam_year,
            chapter=payload.chapter,
            question_type=payload.question_type,
            source_category=payload.source_category,
            practice_mode=payload.practice_mode,
            custom_exam_name=payload.custom_exam_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/answer")
def answer_quiz(
    payload: QuizAnswerRequest,
    current_learner: LearnerProfile = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> dict:
    """Evaluate answer across all supported formats, enforce session ownership, and adapt difficulty."""
    try:
        return submit_quiz_answer(
            db=db,
            learner=current_learner,
            session_id=payload.session_id,
            question_id=payload.question_id,
            selected_option=payload.selected_option,
            selected_options=payload.selected_options,
            numerical_answer=payload.numerical_answer,
            match_mapping=payload.match_mapping,
            descriptive_answer=payload.descriptive_answer,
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
    """Return persisted quiz and PYQ attempts for the authenticated learner."""
    items = get_quiz_history(db=db, learner=current_learner, limit=limit)
    return {"count": len(items), "attempts": items}
