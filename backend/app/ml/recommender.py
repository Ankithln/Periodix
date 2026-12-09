"""Machine Learning Recommendation Engine powered by scikit-learn RandomForestClassifier (Phase 5).

Key guarantees:
1. Explicitly separates synthetic evaluation datasets (`synthetic_benchmark`) from real
   learner records (`real_learner_sqlite`).
2. Enforces a cold-start fallback until at least `min_samples_required` real answered
   questions exist in SQLite.
3. Evaluates models using held-out train/test splits (`train_test_split`) and exposes
   transparent per-topic probability predictions and human-readable explanations.
"""

from copy import deepcopy
from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.data.quiz_bank import DIFFICULTIES, TOPICS
from app.models.learner import LearnerProfile, QuestionHistory, TopicPerformance
from app.models.pyq import Examination, QuestionBankItem
from app.services.pyq_seed_service import ensure_pyq_database_seeded

TOPIC_TO_CODE = {topic: idx for idx, topic in enumerate(TOPICS)}
DIFFICULTY_TO_CODE = {diff: idx for idx, diff in enumerate(DIFFICULTIES)}

FEATURE_COLUMNS = [
    "topic_code",
    "difficulty_code",
    "prior_topic_accuracy",
    "response_time_sec",
    "prior_streak",
]

FEATURE_LABELS = {
    "topic_code": "Chemistry Topic Domain",
    "difficulty_code": "Question Difficulty Tier",
    "prior_topic_accuracy": "Historical Topic Accuracy",
    "response_time_sec": "Response Time (seconds)",
    "prior_streak": "Consecutive Answer Streak",
}


@lru_cache(maxsize=4)
def _generate_cached_synthetic_df(n_samples: int, seed: int) -> pd.DataFrame:
    """Build deterministic synthetic benchmark records once per (n_samples, seed)."""
    rng = np.random.default_rng(seed)

    topic_codes = rng.integers(0, len(TOPICS), size=n_samples)
    difficulty_codes = rng.integers(0, len(DIFFICULTIES), size=n_samples)
    prior_acc = np.clip(rng.normal(loc=0.66, scale=0.20, size=n_samples), 0.10, 0.98)
    response_time_sec = np.clip(rng.gamma(shape=3.2, scale=4.2, size=n_samples), 1.5, 34.0)
    prior_streak = rng.integers(0, 6, size=n_samples)

    # Underlying ground-truth probability combining prior mastery, speed, difficulty, and streak
    logit = (
        2.6 * (prior_acc - 0.5)
        - 0.65 * difficulty_codes
        - 0.06 * (response_time_sec - 12.0)
        + 0.18 * prior_streak
        + 0.35
    )
    probs = 1.0 / (1.0 + np.exp(-logit))
    outcomes = (rng.random(n_samples) < probs).astype(int)

    return pd.DataFrame(
        {
            "topic_code": topic_codes,
            "difficulty_code": difficulty_codes,
            "prior_topic_accuracy": prior_acc,
            "response_time_sec": response_time_sec,
            "prior_streak": prior_streak,
            "is_correct": outcomes,
            "data_source": "synthetic_benchmark",
        }
    )


def generate_synthetic_benchmark_dataset(n_samples: int = 360, seed: int = 42) -> pd.DataFrame:
    """Generate a clearly labeled synthetic learner benchmark dataset for held-out validation.

    This dataset is NEVER presented as real student telemetry.
    """
    return _generate_cached_synthetic_df(n_samples, seed).copy()


@lru_cache(maxsize=1)
def _evaluate_synthetic_benchmark_cached() -> dict:
    """Train and cache deterministic held-out RandomForest benchmark metrics."""
    df = _generate_cached_synthetic_df(360, 42)
    X = df[FEATURE_COLUMNS]
    y = df["is_correct"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, stratify=y, random_state=42
    )

    clf = RandomForestClassifier(
        n_estimators=120,
        max_depth=6,
        min_samples_leaf=4,
        random_state=42,
    )
    clf.fit(X_train, y_train)

    preds = clf.predict(X_test)
    probs = clf.predict_proba(X_test)[:, 1]

    return {
        "data_source": "synthetic_benchmark",
        "is_real_student_data": False,
        "dataset_size": int(len(df)),
        "train_size": int(len(X_train)),
        "held_out_test_size": int(len(X_test)),
        "held_out_accuracy": round(float(accuracy_score(y_test, preds)) * 100.0, 1),
        "held_out_f1": round(float(f1_score(y_test, preds)), 3),
        "held_out_roc_auc": round(float(roc_auc_score(y_test, probs)), 3),
        "note": (
            "Evaluated strictly on held-out synthetic benchmark records (25% split) to verify "
            "RandomForestClassifier generalization separately from actual student logs."
        ),
    }


def evaluate_synthetic_benchmark() -> dict:
    """Return cached held-out synthetic benchmark evaluation for RandomForestClassifier."""
    return dict(_evaluate_synthetic_benchmark_cached())


_ML_RECOMMENDATION_CACHE: dict[tuple, dict] = {}


def _build_real_learner_dataframe(history_rows: list[QuestionHistory]) -> pd.DataFrame:
    """Convert chronological SQLite QuestionHistory logs into ML training features."""
    topic_attempts: dict[str, int] = {}
    topic_corrects: dict[str, int] = {}
    streak = 0
    records = []

    for row in history_rows:
        t_att = topic_attempts.get(row.topic, 0)
        t_cor = topic_corrects.get(row.topic, 0)
        prior_acc = (t_cor / t_att) if t_att > 0 else 0.5

        records.append(
            {
                "topic_code": TOPIC_TO_CODE.get(row.topic, 0),
                "difficulty_code": DIFFICULTY_TO_CODE.get(row.difficulty, 0),
                "prior_topic_accuracy": prior_acc,
                "response_time_sec": round(row.response_time_ms / 1000.0, 2),
                "prior_streak": streak,
                "is_correct": int(row.is_correct),
                "data_source": "real_learner_sqlite",
            }
        )

        topic_attempts[row.topic] = t_att + 1
        if row.is_correct:
            topic_corrects[row.topic] = t_cor + 1
            streak += 1
        else:
            streak = 0

    return pd.DataFrame(records)


def _build_pyq_chapter_insights(
    db: Session,
    history_rows: list[QuestionHistory],
    weak_domains: list[str],
    recommended_diff_by_domain: dict[str, str],
) -> tuple[list[dict], list[dict], list[dict]]:
    """Compute weak chapters, revision priorities, and recommended PYQs strictly without inventing PYQs."""
    if db.scalar(select(Examination.id).limit(1)) is None:
        ensure_pyq_database_seeded(db)

    chapter_stats: dict[str, dict] = {}
    for row in history_rows:
        ch = row.chapter or row.topic
        bucket = chapter_stats.setdefault(
            ch,
            {"chapter": ch, "ml_domain": row.topic, "attempts": 0, "correct": 0, "rt_sum": 0.0},
        )
        bucket["attempts"] += 1
        if row.is_correct:
            bucket["correct"] += 1
        bucket["rt_sum"] += row.response_time_ms / 1000.0

    weak_chapters = []
    for bucket in chapter_stats.values():
        acc = round((bucket["correct"] / bucket["attempts"]) * 100.0, 1)
        avg_rt = round(bucket["rt_sum"] / bucket["attempts"], 2)
        status = "weak" if acc < 65.0 else ("developing" if acc < 82.0 else "strong")
        weak_chapters.append(
            {
                "chapter": bucket["chapter"],
                "ml_domain": bucket["ml_domain"],
                "attempts": bucket["attempts"],
                "accuracy_pct": acc,
                "avg_response_time_sec": avg_rt,
                "status": status,
                "recommended_difficulty": recommended_diff_by_domain.get(bucket["ml_domain"], "easy"),
            }
        )
    weak_chapters.sort(key=lambda item: (item["accuracy_pct"], -item["attempts"]))

    # Fetch non-disputed PYQs (verified first) matching weak domains / chapters
    candidates = db.scalars(
        select(QuestionBankItem)
        .where(QuestionBankItem.verification_status != "disputed_review")
        .order_by(QuestionBankItem.is_verified_pyq.desc(), QuestionBankItem.exam_year.desc())
    ).all()
    exams_by_id = {e.id: e for e in db.scalars(select(Examination)).all()}

    answered_ids = {r.question_id for r in history_rows}
    recommended_pyqs = []
    seen_q_ids: set[str] = set()
    weak_chapter_names = [wc["chapter"] for wc in weak_chapters if wc["status"] == "weak"]

    for target_list in (weak_chapter_names, weak_domains, []):
        for q in candidates:
            if len(recommended_pyqs) >= 4:
                break
            if q.id in seen_q_ids:
                continue
            if target_list is weak_chapter_names and q.chapter not in weak_chapter_names:
                continue
            if target_list is weak_domains and q.ml_domain not in weak_domains:
                continue
            if q.id in answered_ids and len(candidates) > len(answered_ids) + 4:
                continue
            exam = exams_by_id.get(q.examination_id)
            seen_q_ids.add(q.id)
            recommended_pyqs.append(
                {
                    "question_id": q.id,
                    "examination_code": exam.code if exam else "cbse_11_chem",
                    "examination_name": exam.name if exam else "Chemistry Exam",
                    "exam_year": q.exam_year,
                    "chapter": q.chapter,
                    "topic": q.topic,
                    "ml_domain": q.ml_domain,
                    "difficulty": q.difficulty,
                    "question_type": q.question_type,
                    "prompt_preview": q.prompt[:160] + ("..." if len(q.prompt) > 160 else ""),
                    "is_verified_pyq": q.is_verified_pyq,
                    "source_label": "Verified Authentic PYQ" if q.is_verified_pyq else "PYQ-Style Practice Question",
                    "source_reference": q.source_reference,
                }
            )
        if len(recommended_pyqs) >= 4:
            break

    revision_priorities = []
    for idx, ch in enumerate(weak_chapters[:3]):
        revision_priorities.append(
            {
                "priority": "high" if idx == 0 else "medium",
                "chapter": ch["chapter"],
                "recommended_difficulty": ch["recommended_difficulty"],
                "reason": (
                    f"{ch['accuracy_pct']}% accuracy across {ch['attempts']} response(s) "
                    f"({ch['avg_response_time_sec']}s avg pace)."
                ),
            }
        )

    return weak_chapters, recommended_pyqs, revision_priorities


def get_ml_recommendations(db: Session, learner: LearnerProfile) -> dict:
    """Run cold-start fallback or personalized RandomForestClassifier topic & PYQ recommendations."""
    synthetic_eval = evaluate_synthetic_benchmark()

    history_rows = db.scalars(
        select(QuestionHistory)
        .where(QuestionHistory.learner_id == learner.id)
        .order_by(QuestionHistory.created_at.asc(), QuestionHistory.id.asc())
    ).all()

    real_count = len(history_rows)
    min_required = settings.min_attempts_for_ml
    last_history_id = history_rows[-1].id if history_rows else 0
    cache_key = (id(db.get_bind()), learner.id, real_count, last_history_id, min_required)

    if real_count >= min_required and cache_key in _ML_RECOMMENDATION_CACHE:
        return deepcopy(_ML_RECOMMENDATION_CACHE[cache_key])

    if real_count < min_required:
        remaining = min_required - real_count
        weak_chapters, recommended_pyqs, revision_priorities = _build_pyq_chapter_insights(
            db,
            history_rows,
            ["Element Symbols & Identities", "Periodic Trends"],
            {t: "easy" for t in TOPICS},
        )
        return {
            "mode": "cold_start",
            "ready_for_ml": False,
            "real_samples_count": real_count,
            "min_samples_required": min_required,
            "model_trained_on": "none (cold-start heuristic active)",
            "summary": (
                f"Cold-start fallback active: {real_count}/{min_required} real answered questions "
                f"recorded ({remaining} more needed before RandomForestClassifier "
                f"personalizes from your actual response times and accuracy)."
            ),
            "held_out_real_evaluation": None,
            "synthetic_evaluation": synthetic_eval,
            "feature_importances": [],
            "weak_chapters": weak_chapters,
            "recommended_pyqs": recommended_pyqs,
            "revision_priorities": revision_priorities,
            "topic_predictions": [
                {
                    "topic": topic,
                    "observed_accuracy_pct": None,
                    "avg_response_time_sec": None,
                    "attempts": 0,
                    "predicted_success_prob": None,
                    "recommended_difficulty": "easy",
                    "status": "untested",
                    "explanation": "No sufficient learner history yet; start with foundational Easy practice.",
                }
                for topic in TOPICS
            ],
            "recommendations": [
                {
                    "topic": "Element Symbols & Identities",
                    "priority": "high",
                    "recommended_difficulty": "easy",
                    "reason": "Cold-start curriculum foundation: builds symbol fluency across common elements.",
                },
                {
                    "topic": "Periodic Trends",
                    "priority": "medium",
                    "recommended_difficulty": "easy",
                    "reason": "Cold-start diagnostic: establishes baseline accuracy and response-time telemetry.",
                },
            ],
        }

    real_df = _build_real_learner_dataframe(history_rows)
    X_real = real_df[FEATURE_COLUMNS]
    y_real = real_df["is_correct"]

    unique_classes = sorted(y_real.unique().tolist())
    held_out_real_eval = None
    model_source = "real_learner_sqlite"

    if len(unique_classes) == 2:
        clf = RandomForestClassifier(
            n_estimators=100,
            max_depth=5,
            min_samples_leaf=2,
            random_state=42,
        )
        clf.fit(X_real, y_real)

        # Evaluate on held-out real split when enough samples exist in both classes
        class_counts = y_real.value_counts()
        if real_count >= 16 and int(class_counts.min()) >= 4:
            Xr_train, Xr_test, yr_train, yr_test = train_test_split(
                X_real, y_real, test_size=0.25, stratify=y_real, random_state=42
            )
            eval_clf = RandomForestClassifier(
                n_estimators=100,
                max_depth=5,
                min_samples_leaf=2,
                random_state=42,
            )
            eval_clf.fit(Xr_train, yr_train)
            r_preds = eval_clf.predict(Xr_test)
            held_out_real_eval = {
                "data_source": "real_learner_sqlite",
                "train_size": int(len(Xr_train)),
                "held_out_test_size": int(len(Xr_test)),
                "held_out_accuracy": round(float(accuracy_score(yr_test, r_preds)) * 100.0, 1),
            }
    else:
        # Edge case: learner answered 100% right or 100% wrong so far; calibrate with small labeled synthetic priors
        model_source = "real_learner_sqlite_with_synthetic_class_calibration"
        syn_df = generate_synthetic_benchmark_dataset(n_samples=60, seed=99)
        combined = pd.concat([real_df, syn_df], ignore_index=True)
        clf = RandomForestClassifier(
            n_estimators=100,
            max_depth=5,
            min_samples_leaf=2,
            random_state=42,
        )
        clf.fit(combined[FEATURE_COLUMNS], combined["is_correct"])

    # Aggregate real per-topic performance & response times
    topic_perf_rows = {
        row.topic: row
        for row in db.scalars(
            select(TopicPerformance).where(TopicPerformance.learner_id == learner.id)
        ).all()
    }

    topic_times: dict[str, list[float]] = {t: [] for t in TOPICS}
    for row in history_rows:
        if row.topic in topic_times:
            topic_times[row.topic].append(row.response_time_ms / 1000.0)

    avg_global_rt = float(np.mean([r.response_time_ms / 1000.0 for r in history_rows]))

    topic_predictions = []
    for topic in TOPICS:
        perf = topic_perf_rows.get(topic)
        attempts = perf.attempts if perf else 0
        obs_acc = round(perf.accuracy_pct, 1) if (perf and attempts > 0) else None
        prior_acc_ratio = (perf.accuracy_pct / 100.0) if (perf and attempts > 0) else 0.5
        rt_list = topic_times.get(topic, [])
        avg_rt_sec = round(float(np.mean(rt_list)), 2) if rt_list else round(avg_global_rt, 2)

        # Target difficulty based on observed mastery
        if obs_acc is None or obs_acc < 60.0:
            target_diff = "easy"
        elif obs_acc < 82.0:
            target_diff = "medium"
        else:
            target_diff = "advanced"

        probe = pd.DataFrame(
            [
                {
                    "topic_code": TOPIC_TO_CODE[topic],
                    "difficulty_code": DIFFICULTY_TO_CODE[target_diff],
                    "prior_topic_accuracy": prior_acc_ratio,
                    "response_time_sec": avg_rt_sec,
                    "prior_streak": 1 if prior_acc_ratio >= 0.6 else 0,
                }
            ]
        )
        # Index of class 1 in clf.classes_
        class_1_idx = list(clf.classes_).index(1) if 1 in clf.classes_ else 0
        prob_correct = float(clf.predict_proba(probe)[0][class_1_idx])
        prob_pct = round(prob_correct * 100.0, 1)

        if attempts == 0:
            status = "untested"
            explanation = (
                f"No real attempts in {topic} yet. Model estimates {prob_pct}% success at {target_diff} "
                f"using your average response pace ({avg_rt_sec}s)."
            )
        elif prob_pct < 65.0 or (obs_acc is not None and obs_acc < 70.0):
            status = "weak"
            explanation = (
                f"Weak topic detected: {obs_acc}% observed accuracy across {attempts} questions "
                f"with {avg_rt_sec}s avg response time. RandomForest predicts {prob_pct}% success probability."
            )
        elif prob_pct < 82.0:
            status = "developing"
            explanation = (
                f"Consolidating mastery: {obs_acc}% observed accuracy ({avg_rt_sec}s avg pace). "
                f"Model predicts {prob_pct}% success at {target_diff} tier."
            )
        else:
            status = "strong"
            explanation = (
                f"Strong proficiency: {obs_acc}% accuracy and {avg_rt_sec}s response time. "
                f"Model predicts {prob_pct}% success at {target_diff} tier."
            )

        topic_predictions.append(
            {
                "topic": topic,
                "observed_accuracy_pct": obs_acc,
                "avg_response_time_sec": avg_rt_sec if attempts > 0 else None,
                "attempts": attempts,
                "predicted_success_prob": prob_pct,
                "recommended_difficulty": target_diff,
                "status": status,
                "explanation": explanation,
            }
        )

    # Sort weakest predicted success probability first
    ranked = sorted(
        topic_predictions,
        key=lambda item: (
            item["predicted_success_prob"] if item["predicted_success_prob"] is not None else 50.0,
            item["observed_accuracy_pct"] if item["observed_accuracy_pct"] is not None else 50.0,
        ),
    )

    recommendations = []
    for idx, item in enumerate(ranked[:3]):
        priority = "high" if idx == 0 else "medium"
        recommendations.append(
            {
                "topic": item["topic"],
                "priority": priority,
                "recommended_difficulty": item["recommended_difficulty"],
                "predicted_success_prob": item["predicted_success_prob"],
                "reason": item["explanation"],
            }
        )

    importances = [
        {
            "feature": FEATURE_LABELS.get(col, col),
            "importance_pct": round(float(imp) * 100.0, 1),
        }
        for col, imp in sorted(
            zip(FEATURE_COLUMNS, clf.feature_importances_),
            key=lambda pair: pair[1],
            reverse=True,
        )
    ]

    weak_domains = [item["topic"] for item in ranked[:2]]
    diff_map = {item["topic"]: item["recommended_difficulty"] for item in topic_predictions}
    weak_chapters, recommended_pyqs, revision_priorities = _build_pyq_chapter_insights(
        db,
        history_rows,
        weak_domains,
        diff_map,
    )

    payload = {
        "mode": "ml_personalized",
        "ready_for_ml": True,
        "real_samples_count": real_count,
        "min_samples_required": min_required,
        "model_trained_on": model_source,
        "summary": (
            f"RandomForestClassifier active on {real_count} real learner question logs. "
            f"Weakest predicted topic: {ranked[0]['topic']} ({ranked[0]['predicted_success_prob']}% predicted accuracy)."
        ),
        "held_out_real_evaluation": held_out_real_eval,
        "synthetic_evaluation": synthetic_eval,
        "feature_importances": importances,
        "weak_chapters": weak_chapters,
        "recommended_pyqs": recommended_pyqs,
        "revision_priorities": revision_priorities,
        "topic_predictions": topic_predictions,
        "recommendations": recommendations,
    }
    if len(_ML_RECOMMENDATION_CACHE) >= 32:
        _ML_RECOMMENDATION_CACHE.clear()
    _ML_RECOMMENDATION_CACHE[cache_key] = deepcopy(payload)
    return payload
