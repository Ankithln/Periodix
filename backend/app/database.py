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
    """Safely add newly introduced columns on existing SQLite and PostgreSQL databases."""
    dialect = str(target_engine.url)
    with target_engine.begin() as conn:
        if dialect.startswith("sqlite"):
            columns = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(learner_profiles)")).fetchall()
            }
            if not columns:
                return
            if "last_quiz_date" not in columns:
                conn.execute(text("ALTER TABLE learner_profiles ADD COLUMN last_quiz_date VARCHAR(16)"))
            if "email" not in columns:
                conn.execute(text("ALTER TABLE learner_profiles ADD COLUMN email VARCHAR(160)"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_learner_profiles_email ON learner_profiles (email)"))
            if "password_hash" not in columns:
                conn.execute(text("ALTER TABLE learner_profiles ADD COLUMN password_hash VARCHAR(255)"))
        else:
            conn.execute(text("ALTER TABLE learner_profiles ADD COLUMN IF NOT EXISTS last_quiz_date VARCHAR(16)"))
            conn.execute(text("ALTER TABLE learner_profiles ADD COLUMN IF NOT EXISTS email VARCHAR(160)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_learner_profiles_email ON learner_profiles (email)"))
            conn.execute(text("ALTER TABLE learner_profiles ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255)"))


def get_db():
    """Yield a scoped SQLAlchemy database session."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
