"""Adaptive difficulty controller and non-repeating PYQ/practice selection engine."""

import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.quiz_bank import DIFFICULTIES, QUESTION_BANK, QuizQuestion
from app.models.learner import QuestionHistory
from app.models.pyq import AnswerKey, ExamBoard, ExamClassLevel, Examination, QuestionBankItem

DIFFICULTY_INDEX = {name: idx for idx, name in enumerate(DIFFICULTIES)}


def compute_next_difficulty(
    current_difficulty: str,
    is_correct: bool,
    consecutive_correct: int,
    consecutive_incorrect: int,
    mode: str = "adaptive",
) -> tuple[str, int, int, str | None]:
    """Update streak counters and scale difficulty in adaptive mode.

    Rules:
    - 2 consecutive correct answers -> step up one difficulty tier (easy -> medium -> advanced)
    - 2 consecutive incorrect answers -> step down one difficulty tier (advanced -> medium -> easy)
    - Fixed mode preserves current_difficulty unchanged.
    """
    if is_correct:
        new_correct_streak = consecutive_correct + 1
        new_incorrect_streak = 0
    else:
        new_correct_streak = 0
        new_incorrect_streak = consecutive_incorrect + 1

    if mode != "adaptive":
        return current_difficulty, new_correct_streak, new_incorrect_streak, None

    idx = DIFFICULTY_INDEX.get(current_difficulty, 0)

    if new_correct_streak >= 2 and idx < len(DIFFICULTIES) - 1:
        next_diff = DIFFICULTIES[idx + 1]
        transition_reason = (
            f"Escalated difficulty from {current_difficulty} to {next_diff} "
            f"after {new_correct_streak} consecutive correct answers."
        )
        return next_diff, 0, 0, transition_reason

    if new_incorrect_streak >= 2 and idx > 0:
        next_diff = DIFFICULTIES[idx - 1]
        transition_reason = (
            f"Reduced difficulty from {current_difficulty} to {next_diff} "
            f"after {new_incorrect_streak} consecutive incorrect answers."
        )
        return next_diff, 0, 0, transition_reason

    return current_difficulty, new_correct_streak, new_incorrect_streak, None


def get_recent_question_ids(db: Session, learner_id: int, limit: int = 30) -> set[str]:
    """Return recently answered question IDs to avoid immediate repetition."""
    rows = db.scalars(
        select(QuestionHistory.question_id)
        .where(QuestionHistory.learner_id == learner_id)
        .order_by(QuestionHistory.id.desc())
        .limit(limit)
    ).all()
    return set(rows)


def select_next_question(
    db: Session,
    learner_id: int,
    topic: str,
    difficulty: str,
    exclude_ids: set[str] | None = None,
) -> QuizQuestion:
    """Legacy selector over core chemistry QUESTION_BANK (kept for backward unit-test compatibility)."""
    recent_ids = get_recent_question_ids(db, learner_id, limit=30)
    blocked = set(exclude_ids or set()) | recent_ids

    def _matches(q: QuizQuestion, enforce_topic: bool, enforce_diff: bool, use_blocked: bool) -> bool:
        if enforce_topic and topic != "Mixed" and q.topic != topic:
            return False
        if enforce_diff and q.difficulty != difficulty:
            return False
        if use_blocked and q.id in blocked:
            return False
        return True

    candidate_tiers = [
        (True, True, True),
        (True, False, True),
        (False, True, True),
        (True, True, False),
        (False, False, False),
    ]

    for enforce_topic, enforce_diff, use_blocked in candidate_tiers:
        pool = [
            q
            for q in QUESTION_BANK
            if _matches(q, enforce_topic, enforce_diff, use_blocked)
        ]
        if exclude_ids:
            session_filtered = [q for q in pool if q.id not in exclude_ids]
            if session_filtered:
                pool = session_filtered
        if pool:
            return random.choice(pool)

    return random.choice(QUESTION_BANK)


def query_filtered_pyq_items(
    db: Session,
    *,
    examination_code: str = "all",
    board_code: str = "all",
    class_code: str = "all",
    state_board: str | None = None,
    exam_year: int | None = None,
    chapter: str = "all",
    topic: str = "Mixed",
    difficulty: str = "all",
    question_type: str = "all",
    source_category: str = "all",
    include_disputed: bool = False,
) -> list[QuestionBankItem]:
    """Return QuestionBankItem records matching exact examination, board, year, chapter, type, and verification filters."""
    stmt = (
        select(QuestionBankItem)
        .join(Examination, QuestionBankItem.examination_id == Examination.id)
        .join(ExamBoard, QuestionBankItem.board_id == ExamBoard.id)
        .join(ExamClassLevel, QuestionBankItem.class_id == ExamClassLevel.id)
        .join(AnswerKey, AnswerKey.question_id == QuestionBankItem.id)
    )

    if not include_disputed:
        stmt = stmt.where(
            QuestionBankItem.verification_status != "disputed_review",
            AnswerKey.disputed_flag.is_(False),
        )

    if examination_code and examination_code != "all":
        stmt = stmt.where(Examination.code == examination_code)
    if board_code and board_code != "all":
        stmt = stmt.where(ExamBoard.code == board_code)
    if class_code and class_code != "all":
        stmt = stmt.where(ExamClassLevel.code == class_code)
    if exam_year is not None:
        stmt = stmt.where(QuestionBankItem.exam_year == exam_year)
    if chapter and chapter not in ("all", "All Chapters"):
        stmt = stmt.where(QuestionBankItem.chapter == chapter)
    if topic and topic not in ("Mixed", "all", "All Topics"):
        stmt = stmt.where(
            (QuestionBankItem.topic == topic) | (QuestionBankItem.ml_domain == topic)
        )
    if difficulty and difficulty != "all":
        stmt = stmt.where(QuestionBankItem.difficulty == difficulty)
    if question_type and question_type != "all":
        stmt = stmt.where(QuestionBankItem.question_type == question_type)
    if source_category == "verified_pyq":
        stmt = stmt.where(
            QuestionBankItem.is_verified_pyq.is_(True),
            QuestionBankItem.verification_status == "verified_pyq",
        )
    elif source_category == "pyq_style_practice":
        stmt = stmt.where(QuestionBankItem.verification_status == "pyq_style_practice")
    elif source_category == "core_bank":
        stmt = stmt.where(
            QuestionBankItem.source_reference
            == "PYQ-Style Practice Question (PERIODIX Validated 118-Element Bank)"
        )

    items = list(db.scalars(stmt.order_by(QuestionBankItem.is_verified_pyq.desc(), QuestionBankItem.id.asc())).all())

    # For State Board selections, filter to chosen state when available, otherwise keep matching class-level items
    if state_board and state_board not in ("all", "All States"):
        exact_state = [q for q in items if q.state_board == state_board]
        if exact_state:
            return exact_state
    return items


def select_next_pyq_question(
    db: Session,
    learner_id: int,
    *,
    examination_code: str = "all",
    board_code: str = "all",
    class_code: str = "all",
    state_board: str | None = None,
    exam_year: int | None = None,
    chapter: str = "all",
    topic: str = "Mixed",
    difficulty: str = "easy",
    question_type: str = "all",
    source_category: str = "all",
    mode: str = "adaptive",
    exclude_ids: set[str] | None = None,
) -> QuestionBankItem:
    """Select the next non-repeating QuestionBankItem respecting strict exam/year/source filters."""
    recent_ids = get_recent_question_ids(db, learner_id, limit=30)
    session_excluded = set(exclude_ids or set())

    # Strict filters must always be honored first (examination, board, class, year, source, question_type)
    strict_pool = query_filtered_pyq_items(
        db,
        examination_code=examination_code,
        board_code=board_code,
        class_code=class_code,
        state_board=state_board,
        exam_year=exam_year,
        chapter=chapter,
        topic=topic,
        difficulty="all",
        question_type=question_type,
        source_category=source_category,
    )

    # Relax chapter/topic only if user didn't lock a specific exam/year/source and strict_pool is empty
    if not strict_pool and examination_code == "all" and exam_year is None and source_category in ("all", "core_bank"):
        strict_pool = query_filtered_pyq_items(
            db,
            examination_code="all",
            board_code=board_code,
            class_code=class_code,
            topic=topic,
            difficulty="all",
            question_type=question_type,
            source_category=source_category,
        )

    if not strict_pool:
        raise ValueError(
            "No questions match the selected examination, year, topic, format, or verification filters."
        )

    # Prefer unseen questions outside current session & recent history, matching target difficulty
    unseen_session = [q for q in strict_pool if q.id not in session_excluded] or strict_pool
    unseen_recent = [q for q in unseen_session if q.id not in recent_ids] or unseen_session

    if mode == "adaptive" or difficulty != "all":
        target_diff = difficulty if difficulty in DIFFICULTIES else "easy"
        diff_matches = [q for q in unseen_recent if q.difficulty == target_diff]
        if diff_matches:
            # Slightly prefer verified PYQs when available at target difficulty
            verified = [q for q in diff_matches if q.is_verified_pyq]
            if verified and source_category != "pyq_style_practice" and random.random() < 0.7:
                return random.choice(verified)
            return random.choice(diff_matches)

    return random.choice(unseen_recent)
