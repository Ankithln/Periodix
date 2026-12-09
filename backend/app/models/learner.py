"""SQLAlchemy ORM models for learner profiles, quiz sessions, adaptive history, achievements, and activity logs."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class LearnerProfile(Base):
    """Represents a learner account and cumulative progress metrics."""

    __tablename__ = "learner_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    focus_goal: Mapped[str] = mapped_column(String(160), nullable=False, default="General Chemistry Mastery")
    xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    streak_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_quiz_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    quiz_attempts: Mapped[list["QuizAttempt"]] = relationship(
        back_populates="learner", cascade="all, delete-orphan"
    )
    topic_performances: Mapped[list["TopicPerformance"]] = relationship(
        back_populates="learner", cascade="all, delete-orphan"
    )
    activity_events: Mapped[list["ActivityEvent"]] = relationship(
        back_populates="learner", cascade="all, delete-orphan"
    )
    quiz_sessions: Mapped[list["QuizSession"]] = relationship(
        back_populates="learner", cascade="all, delete-orphan"
    )
    question_history: Mapped[list["QuestionHistory"]] = relationship(
        back_populates="learner", cascade="all, delete-orphan"
    )
    achievements: Mapped[list["LearnerAchievement"]] = relationship(
        back_populates="learner", cascade="all, delete-orphan"
    )


class QuizSession(Base):
    """Tracks an in-progress or completed interactive quiz session with adaptive state."""

    __tablename__ = "quiz_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learner_profiles.id"), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(24), nullable=False, default="adaptive")
    topic: Mapped[str] = mapped_column(String(100), nullable=False, default="Mixed")
    initial_difficulty: Mapped[str] = mapped_column(String(24), nullable=False, default="easy")
    current_difficulty: Mapped[str] = mapped_column(String(24), nullable=False, default="easy")
    target_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    answered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_correct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_incorrect: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_response_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    current_question_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    practice_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="mixed_pyq")
    examination_code: Mapped[str] = mapped_column(String(48), nullable=False, default="all")
    board_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    class_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    state_board: Mapped[str | None] = mapped_column(String(80), nullable=True)
    exam_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chapter: Mapped[str | None] = mapped_column(String(120), nullable=True)
    question_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_category: Mapped[str] = mapped_column(String(32), nullable=False, default="all")
    time_limit_total_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    question_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    learner: Mapped["LearnerProfile"] = relationship(back_populates="quiz_sessions")


class QuestionHistory(Base):
    """Persists every answered question for non-repetition, adaptive analysis, and ML training."""

    __tablename__ = "question_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learner_profiles.id"), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("quiz_sessions.id"), nullable=False, index=True)
    question_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    examination_code: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    chapter: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    topic: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    question_type: Mapped[str] = mapped_column(String(32), nullable=False, default="single_mcq")
    is_verified_pyq: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    difficulty: Mapped[str] = mapped_column(String(24), nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    submitted_answer_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_time_ms: Mapped[float] = mapped_column(Float, nullable=False)
    timed_out: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    learner: Mapped["LearnerProfile"] = relationship(back_populates="question_history")


class QuizAttempt(Base):
    """Persists completed quiz sessions for accuracy, XP, and adaptive/ML analytics."""

    __tablename__ = "quiz_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learner_profiles.id"), nullable=False, index=True)
    examination_code: Mapped[str] = mapped_column(String(48), nullable=False, default="mixed_pyq")
    practice_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="mixed_pyq")
    exam_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verified_pyq_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pyq_style_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topic: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False)
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_answers: Mapped[int] = mapped_column(Integer, nullable=False)
    score_pct: Mapped[float] = mapped_column(Float, nullable=False)
    avg_response_time_ms: Mapped[float] = mapped_column(Float, nullable=False)
    xp_earned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    learner: Mapped["LearnerProfile"] = relationship(back_populates="quiz_attempts")


class TopicPerformance(Base):
    """Aggregated topic-level mastery statistics derived from real quiz attempts."""

    __tablename__ = "topic_performances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learner_profiles.id"), nullable=False, index=True)
    examination_code: Mapped[str] = mapped_column(String(48), nullable=False, default="mixed_pyq")
    practice_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="mixed_pyq")
    exam_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verified_pyq_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pyq_style_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    topic: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accuracy_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    learner: Mapped["LearnerProfile"] = relationship(back_populates="topic_performances")


class LearnerAchievement(Base):
    """Stores badges and milestones genuinely earned by the learner."""

    __tablename__ = "learner_achievements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learner_profiles.id"), nullable=False, index=True)
    badge_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    xp_bonus: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unlocked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    learner: Mapped["LearnerProfile"] = relationship(back_populates="achievements")


class ActivityEvent(Base):
    """Chronological audit trail of genuine learner actions and system milestones."""

    __tablename__ = "activity_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learner_profiles.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    xp_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    learner: Mapped["LearnerProfile"] = relationship(back_populates="activity_events")
