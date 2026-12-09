"""SQLAlchemy database engine, session management, and lightweight SQLite schema migration helpers."""

from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Declarative base for all PERIODIX ORM models."""


def _create_engine(database_url: str):
    if database_url.startswith("sqlite"):
        # Ensure parent directory exists for file-backed SQLite (e.g. mounted persistent disk)
        raw_path = database_url.replace("sqlite:///", "", 1)
        if raw_path and raw_path != ":memory:" and not raw_path.startswith("file:"):
            db_path = Path(raw_path)
            if db_path.parent and str(db_path.parent) not in (".", ""):
                db_path.parent.mkdir(parents=True, exist_ok=True)
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

    # Production relational DB settings (e.g., PostgreSQL)
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=300,
        future=True,
    )


engine = _create_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def _add_column_if_missing(conn, dialect: str, table: str, column: str, ddl_type: str) -> None:
    """Safely add a column on SQLite or PostgreSQL if absent."""
    if dialect.startswith("sqlite"):
        cols = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()}
        if cols and column not in cols:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}"))
    else:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {ddl_type}"))


def run_sqlite_migrations(target_engine=engine) -> None:
    """Safely add newly introduced columns on existing SQLite and PostgreSQL databases."""
    dialect = str(target_engine.url)
    with target_engine.begin() as conn:
        _add_column_if_missing(conn, dialect, "learner_profiles", "last_quiz_date", "VARCHAR(16)")
        _add_column_if_missing(conn, dialect, "learner_profiles", "email", "VARCHAR(160)")
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_learner_profiles_email ON learner_profiles (email)"))
        _add_column_if_missing(conn, dialect, "learner_profiles", "password_hash", "VARCHAR(255)")

        for col, ddl in (
            ("practice_mode", "VARCHAR(32) DEFAULT 'mixed_pyq'"),
            ("examination_code", "VARCHAR(48) DEFAULT 'all'"),
            ("board_code", "VARCHAR(48)"),
            ("class_code", "VARCHAR(32)"),
            ("state_board", "VARCHAR(80)"),
            ("exam_year", "INTEGER"),
            ("chapter", "VARCHAR(120)"),
            ("question_type", "VARCHAR(32)"),
            ("source_category", "VARCHAR(32) DEFAULT 'all'"),
            ("time_limit_total_sec", "INTEGER"),
            ("question_ids_json", "TEXT"),
        ):
            _add_column_if_missing(conn, dialect, "quiz_sessions", col, ddl)

        for col, ddl in (
            ("examination_code", "VARCHAR(48)"),
            ("chapter", "VARCHAR(120)"),
            ("question_type", "VARCHAR(32) DEFAULT 'single_mcq'"),
            ("is_verified_pyq", "BOOLEAN DEFAULT FALSE"),
            ("submitted_answer_json", "TEXT"),
        ):
            _add_column_if_missing(conn, dialect, "question_history", col, ddl)

        for col, ddl in (
            ("examination_code", "VARCHAR(48) DEFAULT 'mixed_pyq'"),
            ("practice_mode", "VARCHAR(32) DEFAULT 'mixed_pyq'"),
            ("exam_year", "INTEGER"),
            ("verified_pyq_count", "INTEGER DEFAULT 0"),
            ("pyq_style_count", "INTEGER DEFAULT 0"),
        ):
            _add_column_if_missing(conn, dialect, "quiz_attempts", col, ddl)


def get_db():
    """Yield a scoped SQLAlchemy database session."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
