"""Phase 1 API and database persistence tests for PERIODIX."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    """Create an isolated SQLite database and FastAPI TestClient per test."""
    db_file = tmp_path / "test_periodix.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_health_endpoint(client):
    """Health check reports online status and active SQLite connection."""
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "online"
    assert payload["database"] == "connected"
    assert payload["current_phase"] == 7


def test_dashboard_summary_honest_empty_state(client):
    """Fresh database returns zeroed quiz counts and cold-start recommendation state without fake metrics."""
    response = client.get("/api/dashboard/summary")
    assert response.status_code == 200
    data = response.json()

    assert data["learner"]["username"] == "default_learner"
    assert data["stats"]["total_quizzes"] == 0
    assert data["stats"]["total_questions_answered"] == 0
    assert data["stats"]["has_quiz_data"] is False
    assert data["stats"]["accuracy_pct"] is None
    assert data["topics"]["strongest_topic"] is None
    assert data["topics"]["weakest_topic"] is None
    assert data["recommendations"]["mode"] == "cold_start"
    assert data["recommendations"]["ready_for_ml"] is False
    assert len(data["phases"]) == 7
    assert data["phases"][0]["status"] == "active"


def test_profile_update_persists_and_logs_activity(client):
    """Updating learner profile persists changes to SQLite and appends a real ActivityEvent."""
    patch_res = client.patch(
        "/api/dashboard/profile",
        json={
            "display_name": "Dr. Marie Curie",
            "focus_goal": "Ionization Energy & Actinide Series",
        },
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["display_name"] == "Dr. Marie Curie"
    assert updated["focus_goal"] == "Ionization Energy & Actinide Series"

    summary_res = client.get("/api/dashboard/summary")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["learner"]["display_name"] == "Dr. Marie Curie"
    assert summary["recent_activity"][0]["event_type"] == "profile_updated"


def test_profile_update_rejects_blank_input(client):
    """Whitespace-only display names are rejected with HTTP 422."""
    response = client.patch(
        "/api/dashboard/profile",
        json={"display_name": "   ", "focus_goal": "Periodic Trends"},
    )
    assert response.status_code == 422
