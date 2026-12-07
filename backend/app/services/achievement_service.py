"""Achievements, XP ranks, and milestone evaluation service."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.learner import (
    ActivityEvent,
    LearnerAchievement,
    LearnerProfile,
    QuestionHistory,
    QuizAttempt,
)

BADGE_CATALOG = [
    {
        "badge_key": "first_reaction",
        "title": "First Reaction",
        "description": "Complete your first persisted chemistry quiz session.",
        "xp_bonus": 25,
        "criteria": "1+ completed quiz",
    },
    {
        "badge_key": "precision_chemist",
        "title": "Precision Chemist",
        "description": "Score 80% or higher on any recorded quiz attempt.",
        "xp_bonus": 40,
        "criteria": ">= 80% quiz score",
    },
    {
        "badge_key": "adaptive_climber",
        "title": "Adaptive Climber",
        "description": "Answer an Advanced-tier chemistry question correctly.",
        "xp_bonus": 35,
        "criteria": "1+ correct Advanced answer",
    },
    {
        "badge_key": "periodic_scholar",
        "title": "Periodic Scholar",
        "description": "Answer at least 25 chemistry questions across sessions.",
        "xp_bonus": 50,
        "criteria": "25+ answered questions",
    },
    {
        "badge_key": "ml_calibrator",
        "title": "ML Calibrator",
        "description": "Provide 10+ real question responses to unlock Random Forest personalization.",
        "xp_bonus": 45,
        "criteria": "10+ real question logs",
    },
    {
        "badge_key": "streak_catalyst",
        "title": "Streak Catalyst",
        "description": "Maintain a 3-day active learning streak.",
        "xp_bonus": 60,
        "criteria": "3+ day streak",
    },
]


def compute_rank_from_xp(xp: int) -> dict:
    """Return scientific rank title and progress toward next tier based on real XP."""
    tiers = [
        (0, "Lab Apprentice"),
        (100, "Atomic Analyst"),
        (250, "Orbital Specialist"),
        (500, "Periodic Theorist"),
        (1000, "Quantum Laureate"),
    ]
    current_title = tiers[0][1]
    next_threshold = tiers[1][0]
    for idx, (threshold, title) in enumerate(tiers):
        if xp >= threshold:
            current_title = title
            next_threshold = tiers[idx + 1][0] if idx + 1 < len(tiers) else None
    return {
        "title": current_title,
        "xp": xp,
        "next_tier_xp": next_threshold,
    }


def evaluate_achievements(db: Session, learner: LearnerProfile) -> list[dict]:
    """Check real learner progress and unlock newly earned milestone badges."""
    existing_keys = set(
        db.scalars(
            select(LearnerAchievement.badge_key).where(
                LearnerAchievement.learner_id == learner.id
            )
        ).all()
    )

    quiz_count = int(
        db.scalar(
            select(func.count(QuizAttempt.id)).where(
                QuizAttempt.learner_id == learner.id
            )
        )
        or 0
    )
    max_score = float(
        db.scalar(
            select(func.max(QuizAttempt.score_pct)).where(
                QuizAttempt.learner_id == learner.id
            )
        )
        or 0.0
    )
    total_questions = int(
        db.scalar(
            select(func.count(QuestionHistory.id)).where(
                QuestionHistory.learner_id == learner.id
            )
        )
        or 0
    )
    advanced_correct = int(
        db.scalar(
            select(func.count(QuestionHistory.id)).where(
                QuestionHistory.learner_id == learner.id,
                QuestionHistory.difficulty == "advanced",
                QuestionHistory.is_correct.is_(True),
            )
        )
        or 0
    )

    qualifies = {
        "first_reaction": quiz_count >= 1,
        "precision_chemist": max_score >= 80.0,
        "adaptive_climber": advanced_correct >= 1,
        "periodic_scholar": total_questions >= 25,
        "ml_calibrator": total_questions >= 10,
        "streak_catalyst": learner.streak_days >= 3,
    }

    newly_unlocked: list[dict] = []
    for badge in BADGE_CATALOG:
        key = badge["badge_key"]
        if qualifies.get(key) and key not in existing_keys:
            row = LearnerAchievement(
                learner_id=learner.id,
                badge_key=key,
                title=badge["title"],
                description=badge["description"],
                xp_bonus=badge["xp_bonus"],
            )
            db.add(row)
            learner.xp += badge["xp_bonus"]
            db.add(
                ActivityEvent(
                    learner_id=learner.id,
                    event_type="achievement_unlocked",
                    title=f"Badge Unlocked: {badge['title']}",
                    description=f"{badge['description']} (+{badge['xp_bonus']} XP)",
                    xp_delta=badge["xp_bonus"],
                )
            )
            newly_unlocked.append(badge)

    return newly_unlocked


def get_achievements_overview(db: Session, learner: LearnerProfile) -> dict:
    """Return full badge catalog with authentic earned/locked state."""
    earned_rows = db.scalars(
        select(LearnerAchievement)
        .where(LearnerAchievement.learner_id == learner.id)
        .order_by(LearnerAchievement.unlocked_at.desc())
    ).all()
    earned_by_key = {row.badge_key: row for row in earned_rows}

    badges = []
    for item in BADGE_CATALOG:
        earned = earned_by_key.get(item["badge_key"])
        badges.append(
            {
                **item,
                "unlocked": earned is not None,
                "unlocked_at": earned.unlocked_at.isoformat() if earned else None,
            }
        )

    return {
        "rank": compute_rank_from_xp(learner.xp),
        "streak_days": learner.streak_days,
        "unlocked_count": len(earned_by_key),
        "total_badges": len(BADGE_CATALOG),
        "badges": badges,
    }
