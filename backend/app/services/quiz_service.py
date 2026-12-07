"""Quiz session orchestration, answer scoring, streak tracking, and history service (Phases 3 & 4)."""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.quiz_bank import DIFFICULTIES, QUESTION_BANK, QUESTION_BY_ID, TOPICS, QuizQuestion
from app.models.learner import (
    ActivityEvent,
    LearnerProfile,
    QuestionHistory,
    QuizAttempt,
    QuizSession,
    TopicPerformance,
)
from app.services.achievement_service import evaluate_achievements
from app.services.adaptive_service import compute_next_difficulty, select_next_question
from app.services.dashboard_service import ensure_default_learner

XP_PER_CORRECT = {
    "easy": 10,
    "medium": 15,
    "advanced": 25,
}


def _serialize_question_for_client(question: QuizQuestion) -> dict:
    """Return question fields safe for client display (without leaking answer key before submission)."""
    return {
        "id": question.id,
        "topic": question.topic,
        "difficulty": question.difficulty,
        "prompt": question.prompt,
        "options": question.options,
        "time_limit_sec": question.time_limit_sec,
    }


def get_quiz_metadata() -> dict:
    """Return available quiz topics, difficulties, and bank counts."""
    return {
        "topics": ["Mixed", *TOPICS],
        "difficulties": list(DIFFICULTIES),
        "total_questions_in_bank": len(QUESTION_BANK),
    }


def start_quiz_session(
    db: Session,
    topic: str = "Mixed",
    difficulty: str = "easy",
    mode: str = "adaptive",
    num_questions: int = 5,
) -> dict:
    """Create a persisted QuizSession and return the first non-repeating question."""
    learner = ensure_default_learner(db)
    valid_topic = topic if topic in ["Mixed", *TOPICS] else "Mixed"
    valid_diff = difficulty if difficulty in DIFFICULTIES else "easy"
    valid_mode = mode if mode in ("adaptive", "fixed") else "adaptive"
    target = max(3, min(15, num_questions))

    first_question = select_next_question(
        db=db,
        learner_id=learner.id,
        topic=valid_topic,
        difficulty=valid_diff,
    )

    session = QuizSession(
        id=str(uuid.uuid4()),
        learner_id=learner.id,
        mode=valid_mode,
        topic=valid_topic,
        initial_difficulty=valid_diff,
        current_difficulty=valid_diff,
        target_questions=target,
        answered_count=0,
        correct_count=0,
        consecutive_correct=0,
        consecutive_incorrect=0,
        total_response_time_ms=0.0,
        current_question_id=first_question.id,
        status="active",
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "session_id": session.id,
        "mode": session.mode,
        "topic": session.topic,
        "current_difficulty": session.current_difficulty,
        "target_questions": session.target_questions,
        "answered_count": session.answered_count,
        "question": _serialize_question_for_client(first_question),
    }


def _update_topic_performance(
    db: Session,
    learner_id: int,
    topic: str,
    is_correct: bool,
) -> None:
    row = db.scalar(
        select(TopicPerformance).where(
            TopicPerformance.learner_id == learner_id,
            TopicPerformance.topic == topic,
        )
    )
    if row is None:
        row = TopicPerformance(
            learner_id=learner_id,
            topic=topic,
            attempts=0,
            correct=0,
            accuracy_pct=0.0,
        )
        db.add(row)

    row.attempts += 1
    if is_correct:
        row.correct += 1
    row.accuracy_pct = round((row.correct / row.attempts) * 100.0, 1)
    row.updated_at = datetime.now(timezone.utc)


def _update_learning_streak(learner: LearnerProfile) -> None:
    today = datetime.now(timezone.utc).date()
    today_str = today.isoformat()
    yesterday_str = (today - timedelta(days=1)).isoformat()

    if learner.last_quiz_date == today_str:
        if learner.streak_days == 0:
            learner.streak_days = 1
    elif learner.last_quiz_date == yesterday_str:
        learner.streak_days += 1
    else:
        learner.streak_days = 1

    learner.last_quiz_date = today_str
    learner.last_active_at = datetime.now(timezone.utc)


def submit_quiz_answer(
    db: Session,
    session_id: str,
    question_id: str,
    selected_option: str | None,
    response_time_ms: float,
    timed_out: bool = False,
) -> dict:
    """Evaluate a submitted answer, persist QuestionHistory, scale difficulty, and finalize if done."""
    session = db.scalar(select(QuizSession).where(QuizSession.id == session_id))
    if session is None:
        raise ValueError("Quiz session not found.")
    if session.status != "active":
        raise ValueError("Quiz session is already completed.")

    question = QUESTION_BY_ID.get(question_id)
    if question is None:
        raise ValueError("Invalid question ID.")

    learner = db.scalar(select(LearnerProfile).where(LearnerProfile.id == session.learner_id))
    if learner is None:
        raise ValueError("Learner profile not found.")

    clamped_time = max(100.0, min(120000.0, float(response_time_ms)))
    is_correct = (not timed_out) and (selected_option == question.correct_answer)

    # Record question-level history
    history_row = QuestionHistory(
        learner_id=learner.id,
        session_id=session.id,
        question_id=question.id,
        topic=question.topic,
        difficulty=question.difficulty,
        is_correct=is_correct,
        response_time_ms=clamped_time,
        timed_out=timed_out,
    )
    db.add(history_row)

    _update_topic_performance(db, learner.id, question.topic, is_correct)

    # Update session counters & adaptive state
    session.answered_count += 1
    if is_correct:
        session.correct_count += 1
    session.total_response_time_ms += clamped_time

    next_diff, new_corr_streak, new_inc_streak, adaptive_note = compute_next_difficulty(
        current_difficulty=session.current_difficulty,
        is_correct=is_correct,
        consecutive_correct=session.consecutive_correct,
        consecutive_incorrect=session.consecutive_incorrect,
        mode=session.mode,
    )
    session.current_difficulty = next_diff
    session.consecutive_correct = new_corr_streak
    session.consecutive_incorrect = new_inc_streak

    xp_for_question = XP_PER_CORRECT.get(question.difficulty, 10) if is_correct else 0

    completed_summary = None
    next_question_payload = None

    if session.answered_count >= session.target_questions:
        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        session.current_question_id = None

        # Compute total XP from all answers in this session
        session_answers = db.scalars(
            select(QuestionHistory).where(QuestionHistory.session_id == session.id)
        ).all()
        base_xp = sum(
            XP_PER_CORRECT.get(ans.difficulty, 10) for ans in session_answers if ans.is_correct
        )
        # Ensure current answer is included even before flush if needed
        if history_row not in session_answers:
            base_xp += xp_for_question

        score_pct = round((session.correct_count / session.target_questions) * 100.0, 1)
        accuracy_bonus = 20 if score_pct >= 80.0 else 0
        total_xp = base_xp + accuracy_bonus
        avg_rt = round(session.total_response_time_ms / session.answered_count, 1)

        attempt = QuizAttempt(
            learner_id=learner.id,
            topic=session.topic,
            difficulty=f"{session.initial_difficulty}->{session.current_difficulty}"
            if session.mode == "adaptive" and session.initial_difficulty != session.current_difficulty
            else session.current_difficulty,
            total_questions=session.target_questions,
            correct_answers=session.correct_count,
            score_pct=score_pct,
            avg_response_time_ms=avg_rt,
            xp_earned=total_xp,
        )
        db.add(attempt)

        learner.xp += total_xp
        _update_learning_streak(learner)

        db.add(
            ActivityEvent(
                learner_id=learner.id,
                event_type="quiz_completed",
                title=f"Completed {session.topic} Quiz",
                description=(
                    f"Scored {session.correct_count}/{session.target_questions} ({score_pct}%) "
                    f"in {session.mode} mode · Earned +{total_xp} XP."
                ),
                xp_delta=total_xp,
            )
        )
        db.flush()
        newly_unlocked = evaluate_achievements(db, learner)

        completed_summary = {
            "total_questions": session.target_questions,
            "correct_answers": session.correct_count,
            "score_pct": score_pct,
            "avg_response_time_ms": avg_rt,
            "xp_earned": total_xp,
            "accuracy_bonus": accuracy_bonus,
            "newly_unlocked_badges": newly_unlocked,
            "total_learner_xp": learner.xp,
            "streak_days": learner.streak_days,
        }
    else:
        answered_in_session = set(
            db.scalars(
                select(QuestionHistory.question_id).where(
                    QuestionHistory.session_id == session.id
                )
            ).all()
        )
        answered_in_session.add(question.id)

        next_q = select_next_question(
            db=db,
            learner_id=learner.id,
            topic=session.topic,
            difficulty=session.current_difficulty,
            exclude_ids=answered_in_session,
        )
        session.current_question_id = next_q.id
        next_question_payload = _serialize_question_for_client(next_q)

    db.commit()

    return {
        "session_id": session.id,
        "status": session.status,
        "answered_count": session.answered_count,
        "target_questions": session.target_questions,
        "feedback": {
            "question_id": question.id,
            "is_correct": is_correct,
            "timed_out": timed_out,
            "correct_answer": question.correct_answer,
            "explanation": question.explanation,
            "xp_gained": xp_for_question,
            "next_difficulty": session.current_difficulty,
            "adaptive_transition": adaptive_note,
        },
        "next_question": next_question_payload,
        "summary": completed_summary,
    }


def get_quiz_history(db: Session, limit: int = 20) -> list[dict]:
    """Return persisted quiz attempts ordered newest first."""
    learner = ensure_default_learner(db)
    attempts = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.learner_id == learner.id)
        .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": a.id,
            "topic": a.topic,
            "difficulty": a.difficulty,
            "total_questions": a.total_questions,
            "correct_answers": a.correct_answers,
            "score_pct": round(a.score_pct, 1),
            "avg_response_time_ms": round(a.avg_response_time_ms, 1),
            "xp_earned": a.xp_earned,
            "created_at": a.created_at.isoformat(),
        }
        for a in attempts
    ]
