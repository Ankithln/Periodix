"""Comprehensive tests for Phases 3-7: Quiz Arena, Adaptive Engine, RandomForest ML, Trends Lab, and Achievements."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.data.quiz_bank import QUESTION_BY_ID
from app.database import Base, get_db
from app.main import app
from app.services.adaptive_service import compute_next_difficulty


@pytest.fixture()
def client(tmp_path):
    """Isolated SQLite database per test."""
    db_file = tmp_path / "test_full_periodix.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine, future=True
    )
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


def test_adaptive_difficulty_scaling_rules():
    """Verify 2 consecutive correct answers escalate and 2 consecutive incorrect reduce difficulty."""
    diff, c_streak, i_streak, note = compute_next_difficulty("easy", True, 1, 0, mode="adaptive")
    assert diff == "medium"
    assert c_streak == 0
    assert i_streak == 0
    assert "Escalated" in note

    diff2, _, _, note2 = compute_next_difficulty("medium", True, 1, 0, mode="adaptive")
    assert diff2 == "advanced"
    assert "Escalated" in note2

    diff3, _, _, note3 = compute_next_difficulty("advanced", False, 0, 1, mode="adaptive")
    assert diff3 == "medium"
    assert "Reduced" in note3

    # Fixed mode never scales difficulty
    fixed_diff, _, _, fixed_note = compute_next_difficulty("easy", True, 1, 0, mode="fixed")
    assert fixed_diff == "easy"
    assert fixed_note is None


def test_quiz_session_persistence_adaptive_non_repeat_and_achievements(client):
    """Complete a 5-question adaptive quiz, verifying persistence, XP, non-repetition, and badges."""
    start_res = client.post(
        "/api/quiz/start",
        json={"topic": "Mixed", "difficulty": "easy", "mode": "adaptive", "num_questions": 5},
    )
    assert start_res.status_code == 200
    session_data = start_res.json()
    session_id = session_data["session_id"]
    current_q = session_data["question"]

    seen_ids = set()
    final_payload = None
    for idx in range(5):
        assert current_q["id"] not in seen_ids
        seen_ids.add(current_q["id"])
        correct_opt = QUESTION_BY_ID[current_q["id"]].correct_answer

        ans_res = client.post(
            "/api/quiz/answer",
            json={
                "session_id": session_id,
                "question_id": current_q["id"],
                "selected_option": correct_opt,
                "response_time_ms": 4200.0 + idx * 300,
                "timed_out": False,
            },
        )
        assert ans_res.status_code == 200
        ans_payload = ans_res.json()
        assert ans_payload["feedback"]["is_correct"] is True
        if idx < 4:
            current_q = ans_payload["next_question"]
        else:
            final_payload = ans_payload

    assert final_payload["status"] == "completed"
    assert final_payload["summary"]["correct_answers"] == 5
    assert final_payload["summary"]["score_pct"] == 100.0
    assert final_payload["summary"]["xp_earned"] > 0
    assert final_payload["feedback"]["next_difficulty"] == "advanced"

    # Quiz history persisted
    hist = client.get("/api/quiz/history").json()
    assert hist["count"] == 1
    assert hist["attempts"][0]["score_pct"] == 100.0

    # Achievements unlocked (First Reaction + Precision Chemist + Adaptive Climber)
    ach = client.get("/api/achievements").json()
    unlocked_keys = {b["badge_key"] for b in ach["badges"] if b["unlocked"]}
    assert {"first_reaction", "precision_chemist", "adaptive_climber"}.issubset(unlocked_keys)


def test_ml_cold_start_and_random_forest_activation(client):
    """Verify ML cold-start fallback below 10 questions and RandomForest activation at 10+ questions."""
    cold = client.get("/api/recommendations").json()
    assert cold["mode"] == "cold_start"
    assert cold["ready_for_ml"] is False
    assert cold["synthetic_evaluation"]["is_real_student_data"] is False
    assert cold["synthetic_evaluation"]["held_out_accuracy"] > 60.0

    # Complete two 5-question quizzes (10 real answers, mix of correct and incorrect)
    for quiz_idx in range(2):
        start_res = client.post(
            "/api/quiz/start",
            json={"topic": "Mixed", "difficulty": "easy", "mode": "adaptive", "num_questions": 5},
        ).json()
        q = start_res["question"]
        for step in range(5):
            q_obj = QUESTION_BY_ID[q["id"]]
            # Intentionally answer some wrong to generate balanced real classes
            answer = (
                q_obj.correct_answer
                if (step + quiz_idx) % 2 == 0
                else [opt for opt in q_obj.options if opt != q_obj.correct_answer][0]
            )
            res = client.post(
                "/api/quiz/answer",
                json={
                    "session_id": start_res["session_id"],
                    "question_id": q["id"],
                    "selected_option": answer,
                    "response_time_ms": 5000.0 if step % 2 == 0 else 14000.0,
                    "timed_out": False,
                },
            ).json()
            q = res["next_question"]

    ml = client.get("/api/recommendations").json()
    assert ml["mode"] == "ml_personalized"
    assert ml["ready_for_ml"] is True
    assert ml["real_samples_count"] == 10
    assert ml["model_trained_on"] == "real_learner_sqlite"
    assert len(ml["topic_predictions"]) == 5
    assert all(0.0 <= item["predicted_success_prob"] <= 100.0 for item in ml["topic_predictions"])
    assert len(ml["feature_importances"]) == 5
    assert len(ml["recommendations"]) >= 1


def test_periodic_trends_and_element_comparison(client):
    """Verify Periodic Trends Lab metrics and element comparator endpoints."""
    trends = client.get("/api/trends", params={"metric": "ionization_energy_ev", "period": 2}).json()
    assert trends["count"] == 8
    assert trends["series"][0]["symbol"] == "Li"
    assert trends["series"][-1]["symbol"] == "Ne"
    assert trends["meta"]["unit"] == "eV"

    comp = client.get("/api/trends/compare", params={"ids": "3,11,19,37"}).json()
    assert comp["count"] == 4
    assert [el["symbol"] for el in comp["elements"]] == ["Li", "Na", "K", "Rb"]
