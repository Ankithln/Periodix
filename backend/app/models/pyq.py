"""SQLAlchemy ORM models for examination boards, classes, chapters, verified PYQ bank, sources, and answer keys."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class ExamBoard(Base):
    """Examination board metadata (CBSE, State Boards, NTA, IIT, Custom)."""

    __tablename__ = "exam_boards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    official_url: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    supports_state_selection: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    examinations: Mapped[list["Examination"]] = relationship(back_populates="board")


class ExamClassLevel(Base):
    """Academic class level for school and entrance chemistry examinations."""

    __tablename__ = "exam_classes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)

    examinations: Mapped[list["Examination"]] = relationship(back_populates="exam_class")


class Examination(Base):
    """Selectable examination category (CBSE, State Boards, JEE, NEET, CUET, Configurable)."""

    __tablename__ = "examinations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    board_id: Mapped[int] = mapped_column(ForeignKey("exam_boards.id"), nullable=False)
    class_id: Mapped[int] = mapped_column(ForeignKey("exam_classes.id"), nullable=False)
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    default_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    supports_descriptive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_configurable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    official_portal_url: Mapped[str] = mapped_column(String(255), nullable=False, default="")

    board: Mapped["ExamBoard"] = relationship(back_populates="examinations")
    exam_class: Mapped["ExamClassLevel"] = relationship(back_populates="examinations")


class ChapterTopic(Base):
    """Chemistry chapter and topic taxonomy mapped to ML prediction domains."""

    __tablename__ = "chapters_topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    chapter: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    ml_domain: Mapped[str] = mapped_column(String(120), nullable=False)


class QuestionSource(Base):
    """Official examination paper or archive reference metadata."""

    __tablename__ = "question_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    board_name: Mapped[str] = mapped_column(String(120), nullable=False)
    official_url: Mapped[str] = mapped_column(String(300), nullable=False)
    paper_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    exam_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_official_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class QuestionBankItem(Base):
    """Persisted examination question supporting verified PYQs and labeled PYQ-style practice items."""

    __tablename__ = "question_bank"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    examination_id: Mapped[int] = mapped_column(ForeignKey("examinations.id"), nullable=False, index=True)
    board_id: Mapped[int] = mapped_column(ForeignKey("exam_boards.id"), nullable=False, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("exam_classes.id"), nullable=False, index=True)
    state_board: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    chapter: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    ml_domain: Mapped[str] = mapped_column(String(120), nullable=False)
    exam_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    question_number_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    question_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("question_sources.id"), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_reference: Mapped[str] = mapped_column(String(200), nullable=False)
    is_verified_pyq: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pyq_style_practice", index=True)
    time_limit_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=45)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    answer_key: Mapped["AnswerKey"] = relationship(
        back_populates="question", uselist=False, cascade="all, delete-orphan"
    )


class AnswerKey(Base):
    """Verified answer key and scientific validation metadata per question."""

    __tablename__ = "answer_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    question_id: Mapped[str] = mapped_column(
        ForeignKey("question_bank.id"), unique=True, nullable=False, index=True
    )
    key_payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    display_answer: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(String(48), nullable=True)
    verified_by: Mapped[str] = mapped_column(String(120), nullable=False)
    disputed_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dispute_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    question: Mapped["QuestionBankItem"] = relationship(back_populates="answer_key")
