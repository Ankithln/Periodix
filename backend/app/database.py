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


def run_sqlite_migrations(target_engine=engine) -> None:
    """Safely add newly introduced columns on existing SQLite databases."""
    if not str(target_engine.url).startswith("sqlite"):
        return
    with target_engine.begin() as conn:
        columns = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(learner_profiles)")).fetchall()
        }
        if columns and "last_quiz_date" not in columns:
            conn.execute(text("ALTER TABLE learner_profiles ADD COLUMN last_quiz_date VARCHAR(16)"))


def get_db():
    """Yield a scoped SQLAlchemy database session."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
