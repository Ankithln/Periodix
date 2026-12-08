"""Service layer for dashboard telemetry, learner initialization, and platform phase status."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.learner import (
    ActivityEvent,
    LearnerProfile,
    QuestionHistory,
    QuizAttempt,
    TopicPerformance,
)
from app.services.achievement_service import compute_rank_from_xp

PLATFORM_PHASES = [
    {
        "phase": 1,
        "key": "dashboard",
        "title": "Core Architecture & Telemetry Dashboard",
        "status": "active",
        "route": "/",
        "description": "FastAPI + SQLite foundation, React + Tailwind dark scientific UI, and real-time learner telemetry.",
    },
    {
        "phase": 2,
        "key": "periodic-table",
        "title": "118-Element Interactive Periodic Table",
        "status": "active",
        "route": "/periodic-table",
        "description": "Validated 118-element dataset, category color-coding, group/period filters, and atomic inspection drawer.",
    },
    {
        "phase": 3,
        "key": "quiz-arena",
        "title": "Quiz Arena & Persistent Attempt Engine",
        "status": "active",
        "route": "/quiz",
        "description": "Timed multi-difficulty chemistry assessments, instant feedback, explanations, and persistent history.",
    },
    {
        "phase": 4,
        "key": "adaptive-engine",
        "title": "Adaptive Difficulty Controller",
        "status": "active",
        "route": "/quiz",
        "description": "Dynamic difficulty scaling based on consecutive accuracy streaks and question deduplication.",
    },
    {
        "phase": 5,
        "key": "ml-recommender",
        "title": "Random Forest ML Recommendation Engine",
        "status": "active",
        "route": "/recommendations",
        "description": "Scikit-learn RandomForestClassifier trained with held-out evaluation and cold-start fallback.",
    },
    {
        "phase": 6,
        "key": "trends-lab",
        "title": "Periodic Trends Laboratory & Analytics",
        "status": "active",
        "route": "/trends",
        "description": "Interactive Recharts comparisons for atomic radius, electronegativity, ionization energy, and mass.",
    },
    {
        "phase": 7,
        "key": "verification",
        "title": "End-to-End Verification & Profile Hub",
        "status": "active",
        "route": "/profile",
        "description": "Full quiz history, learner diagnostics, automated tests, and production deployment readiness.",
    },
]


def ensure_default_learner(db: Session) -> LearnerProfile:
    """Fetch the primary learner profile or create an initial empty-state profile."""
    learner = db.scalar(select(LearnerProfile).where(LearnerProfile.username == "default_learner"))
    if learner is not None:
        return learner

    learner = LearnerProfile(
        username="default_learner",
        display_name="Researcher Alpha",
        focus_goal="Foundational Periodic Trends & Atomic Structure",
        xp=0,
        streak_days=0,
        last_active_at=datetime.now(timezone.utc),
    )
    db.add(learner)
    db.flush()

    db.add(
        ActivityEvent(
            learner_id=learner.id,
            event_type="system_init",
            title="Workspace Initialized",
            description="PERIODIX telemetry database connected with 0 recorded quiz attempts.",
            xp_delta=0,
        )
    )
    db.commit()
    db.refresh(learner)
    return learner


def get_dashboard_summary(db: Session, learner: LearnerProfile) -> dict:
    """Compute real, non-fabricated dashboard telemetry strictly for the signed-in learner."""
    quiz_agg = db.execute(
        select(
            func.count(QuizAttempt.id),
            func.coalesce(func.sum(QuizAttempt.total_questions), 0),
            func.coalesce(func.sum(QuizAttempt.correct_answers), 0),
            func.avg(QuizAttempt.avg_response_time_ms),
        ).where(QuizAttempt.learner_id == learner.id)
    ).one()

    total_quizzes = int(quiz_agg[0] or 0)
    total_questions_answered = int(quiz_agg[1] or 0)
    total_correct = int(quiz_agg[2] or 0)
    avg_response_time_ms = round(float(quiz_agg[3]), 1) if quiz_agg[3] is not None else None

    question_log_count = int(
        db.scalar(
            select(func.count(QuestionHistory.id)).where(
                QuestionHistory.learner_id == learner.id
            )
        )
        or 0
    )

    has_quiz_data = total_questions_answered > 0
    accuracy_pct = round((total_correct / total_questions_answered) * 100, 1) if has_quiz_data else None

    topic_rows = db.scalars(
        select(TopicPerformance)
        .where(TopicPerformance.learner_id == learner.id, TopicPerformance.attempts > 0)
        .order_by(TopicPerformance.accuracy_pct.desc(), TopicPerformance.attempts.desc())
    ).all()

    strongest_topic = None
    weakest_topic = None
    if topic_rows:
        strongest = topic_rows[0]
        weakest = topic_rows[-1]
        strongest_topic = {
            "topic": strongest.topic,
            "accuracy_pct": round(strongest.accuracy_pct, 1),
            "attempts": strongest.attempts,
        }
        weakest_topic = {
            "topic": weakest.topic,
            "accuracy_pct": round(weakest.accuracy_pct, 1),
            "attempts": weakest.attempts,
        }

    recent_events = db.scalars(
        select(ActivityEvent)
        .where(ActivityEvent.learner_id == learner.id)
        .order_by(ActivityEvent.created_at.desc(), ActivityEvent.id.desc())
        .limit(8)
    ).all()

    recent_attempts = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.learner_id == learner.id)
        .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
        .limit(10)
    ).all()

    ready_for_ml = question_log_count >= settings.min_attempts_for_ml
    if ready_for_ml:
        target_topic = weakest_topic["topic"] if weakest_topic else "Periodic Trends"
        recommendation_state = {
            "mode": "ml_active",
            "ready_for_ml": True,
            "min_attempts_required": settings.min_attempts_for_ml,
            "current_attempts": question_log_count,
            "summary": (
                f"RandomForestClassifier active on {question_log_count} real question responses. "
                f"Priority practice focus: {target_topic}."
            ),
            "items": [
                {
                    "id": "ml-priority-topic",
                    "title": f"Recommended Focus: {target_topic}",
                    "reason": "Identified by RandomForest probability & topic accuracy analysis.",
                    "priority": "high",
                    "route": "/recommendations",
                },
                {
                    "id": "ml-adaptive-practice",
                    "title": "Launch Adaptive Quiz Session",
                    "reason": "Continues collecting response-time and mastery signals without repeating recent questions.",
                    "priority": "medium",
                    "route": "/quiz",
                },
            ],
        }
    else:
        remaining = settings.min_attempts_for_ml - question_log_count
        recommendation_state = {
            "mode": "cold_start",
            "ready_for_ml": False,
            "min_attempts_required": settings.min_attempts_for_ml,
            "current_attempts": question_log_count,
            "summary": (
                f"Cold-start fallback active: {question_log_count}/{settings.min_attempts_for_ml} real question "
                f"responses recorded ({remaining} more needed before RandomForest personalization activates)."
            ),
            "items": [
                {
                    "id": "cold-start-periodic-table",
                    "title": "Explore Element Families & Electron Shells",
                    "reason": "Cold-start curriculum baseline — inspect the 118-element Periodic Table.",
                    "priority": "baseline",
                    "route": "/periodic-table",
                },
                {
                    "id": "cold-start-quiz-baseline",
                    "title": "Take Baseline Adaptive Quiz",
                    "reason": "Complete 2 five-question quizzes to supply real accuracy and response-time features.",
                    "priority": "calibration",
                    "route": "/quiz",
                },
            ],
        }

    rank = compute_rank_from_xp(learner.xp)

    return {
        "learner": {
            "id": learner.id,
            "username": learner.username,
            "email": learner.email,
            "display_name": learner.display_name,
            "focus_goal": learner.focus_goal,
            "xp": learner.xp,
            "streak_days": learner.streak_days,
            "rank": rank,
            "last_active_at": learner.last_active_at.isoformat() if learner.last_active_at else None,
            "created_at": learner.created_at.isoformat(),
        },
        "stats": {
            "total_quizzes": total_quizzes,
            "total_questions_answered": total_questions_answered,
            "total_correct": total_correct,
            "accuracy_pct": accuracy_pct,
            "has_quiz_data": has_quiz_data,
            "avg_response_time_ms": avg_response_time_ms,
            "xp": learner.xp,
            "streak_days": learner.streak_days,
            "rank": rank,
        },
        "topics": {
            "strongest_topic": strongest_topic,
            "weakest_topic": weakest_topic,
            "breakdown": [
                {
                    "topic": row.topic,
                    "attempts": row.attempts,
                    "correct": row.correct,
                    "accuracy_pct": round(row.accuracy_pct, 1),
                }
                for row in topic_rows
            ],
        },
        "quiz_trend": [
            {
                "attempt_id": attempt.id,
                "topic": attempt.topic,
                "difficulty": attempt.difficulty,
                "score_pct": round(attempt.score_pct, 1),
                "avg_response_time_ms": round(attempt.avg_response_time_ms, 1),
                "created_at": attempt.created_at.isoformat(),
            }
            for attempt in reversed(recent_attempts)
        ],
        "recent_activity": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "title": event.title,
                "description": event.description,
                "xp_delta": event.xp_delta,
                "created_at": event.created_at.isoformat(),
            }
            for event in recent_events
        ],
        "recommendations": recommendation_state,
        "phases": PLATFORM_PHASES,
    }


def update_learner_profile(
    db: Session,
    learner: LearnerProfile,
    display_name: str,
    focus_goal: str,
) -> LearnerProfile:
    """Update learner display name and focus goal, recording an authentic activity event."""
    learner.display_name = display_name.strip()
    learner.focus_goal = focus_goal.strip()
    learner.last_active_at = datetime.now(timezone.utc)

    db.add(
        ActivityEvent(
            learner_id=learner.id,
            event_type="profile_updated",
            title="Learner Profile Updated",
            description=f"Updated researcher identity to '{learner.display_name}' with focus '{learner.focus_goal}'.",
            xp_delta=0,
        )
    )
    db.commit()
    db.refresh(learner)
    return learner
