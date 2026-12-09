"""Main FastAPI entry point for the PERIODIX backend."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import Base, SessionLocal, engine, run_sqlite_migrations
from app.ml.recommender import evaluate_synthetic_benchmark
from app.models import learner  # noqa: F401 - register ORM models before create_all
from app.models import pyq  # noqa: F401 - register PYQ & exam metadata ORM models
from app.routes.achievements import router as achievements_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.elements import router as elements_router
from app.routes.health import router as health_router
from app.routes.quiz import router as quiz_router
from app.routes.recommendations import router as recommendations_router
from app.routes.trends import router as trends_router
from app.services.pyq_seed_service import ensure_pyq_database_seeded


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema, apply migrations, seed PYQ bank, and pre-warm ML on startup."""
    Base.metadata.create_all(bind=engine)
    run_sqlite_migrations(engine)
    db = SessionLocal()
    try:
        ensure_pyq_database_seeded(db)
    finally:
        db.close()
    # Pre-warm deterministic ML benchmark evaluation so /api/recommendations stays instant.
    evaluate_synthetic_benchmark()
    yield


app = FastAPI(
    title=settings.app_name,
    description=settings.app_full_name,
    version=settings.version,
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(elements_router)
app.include_router(quiz_router)
app.include_router(recommendations_router)
app.include_router(trends_router)
app.include_router(achievements_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Return structured 500 JSON inside CORSMiddleware so browsers see detail instead of opaque network failures."""
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {type(exc).__name__}"},
    )


@app.get("/")
def root() -> dict:
    """Provide basic API metadata at the root endpoint."""
    return {
        "name": settings.app_name,
        "full_name": settings.app_full_name,
        "version": settings.version,
        "current_phase": settings.current_phase,
        "docs_url": "/docs",
    }
