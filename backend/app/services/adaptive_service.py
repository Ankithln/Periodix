"""Adaptive difficulty controller and non-repeating question selection engine (Phase 4)."""

import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.quiz_bank import DIFFICULTIES, QUESTION_BANK, QuizQuestion
from app.models.learner import QuestionHistory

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
    transition_reason: str | None = None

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
    """Select a random question matching topic and difficulty while avoiding recently answered items."""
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

    # Progressive fallback while preserving non-repetition first
    candidate_tiers = [
        (True, True, True),
        (True, False, True),
        (False, True, True),
        (True, True, False),
        (False, False, False),
    ]

    for enforce_topic, enforce_diff, use_blocked in candidate_tiers:
        pool = [
            q for q in QUESTION_BANK
            if _matches(q, enforce_topic, enforce_diff, use_blocked)
        ]
        # Avoid repeating anything inside the current session if at all possible
        if exclude_ids:
            session_filtered = [q for q in pool if q.id not in exclude_ids]
            if session_filtered:
                pool = session_filtered
        if pool:
            return random.choice(pool)

    return random.choice(QUESTION_BANK)
