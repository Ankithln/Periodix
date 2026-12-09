"""PYQ & Chemistry Quiz orchestration, multi-format grading, streak/XP tracking, and history service."""

import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.pyq_bank import (
    BOARDS_DATA,
    CLASSES_DATA,
    EXAMINATIONS_DATA,
    PRACTICE_MODES_CATALOG,
    QUESTION_TYPES_CATALOG,
    STATE_BOARDS_CATALOG,
)
from app.data.quiz_bank import DIFFICULTIES, TOPICS
from app.models.learner import (
    ActivityEvent,
    LearnerProfile,
    QuestionHistory,
    QuizAttempt,
    QuizSession,
    TopicPerformance,
)
from app.models.pyq import AnswerKey, ExamBoard, ExamClassLevel, Examination, QuestionBankItem
from app.services.achievement_service import evaluate_achievements
from app.services.adaptive_service import (
    compute_next_difficulty,
    query_filtered_pyq_items,
    select_next_pyq_question,
)
from app.services.pyq_seed_service import build_verification_report, ensure_pyq_database_seeded

XP_PER_CORRECT = {
    "easy": 10,
    "medium": 15,
    "advanced": 25,
}

EXAMS_BY_CODE = {item["code"]: item for item in EXAMINATIONS_DATA}
BOARDS_BY_CODE = {item["code"]: item for item in BOARDS_DATA}
CLASSES_BY_CODE = {item["code"]: item for item in CLASSES_DATA}


def _ensure_seeded(db: Session) -> None:
    if db.scalar(select(Examination.id).limit(1)) is None:
        ensure_pyq_database_seeded(db)


def _source_label(item: QuestionBankItem) -> str:
    if item.verification_status == "disputed_review":
        return "Disputed / Under Review"
    if item.is_verified_pyq and item.verification_status == "verified_pyq":
        return "Verified Authentic PYQ"
    return "PYQ-Style Practice Question"


def serialize_pyq_for_client(
    db: Session,
    item: QuestionBankItem,
    *,
    custom_exam_name: str | None = None,
    exam_map: dict[int, Examination] | None = None,
    board_map: dict[int, ExamBoard] | None = None,
    class_map: dict[int, ExamClassLevel] | None = None,
    answer_key_map: dict[str, AnswerKey] | None = None,
) -> dict:
    """Serialize QuestionBankItem safely without leaking answer key before submission."""
    exam = exam_map.get(item.examination_id) if exam_map is not None else db.scalar(select(Examination).where(Examination.id == item.examination_id))
    board = board_map.get(item.board_id) if board_map is not None else db.scalar(select(ExamBoard).where(ExamBoard.id == item.board_id))
    cls = class_map.get(item.class_id) if class_map is not None else db.scalar(select(ExamClassLevel).where(ExamClassLevel.id == item.class_id))
    answer_key = answer_key_map.get(item.id) if answer_key_map is not None else db.scalar(select(AnswerKey).where(AnswerKey.question_id == item.id))

    options_parsed = json.loads(item.options_json) if item.options_json else None
    exam_name = custom_exam_name.strip() if (custom_exam_name and custom_exam_name.strip()) else (exam.name if exam else "Chemistry Exam")

    return {
        "id": item.id,
        "topic": item.topic,
        "ml_domain": item.ml_domain,
        "chapter": item.chapter,
        "difficulty": item.difficulty,
        "question_type": item.question_type,
        "prompt": item.prompt,
        "options": options_parsed,
        "unit": answer_key.unit if answer_key else None,
        "time_limit_sec": item.time_limit_sec,
        "examination_code": exam.code if exam else "cbse_11_chem",
        "examination_name": exam_name,
        "board_code": board.code if board else "cbse",
        "board_name": board.name if board else "CBSE",
        "class_code": cls.code if cls else "class_11",
        "class_label": cls.label if cls else "Class 11",
        "state_board": item.state_board,
        "subject": item.subject,
        "exam_year": item.exam_year,
        "question_number_ref": item.question_number_ref,
        "is_verified_pyq": item.is_verified_pyq,
        "verification_status": item.verification_status,
        "source_label": _source_label(item),
        "source_reference": item.source_reference,
        "source_url": item.source_url,
    }


def get_quiz_metadata(db: Session) -> dict:
    """Return full examination hierarchy, state boards, chapters, formats, and PYQ verification counts."""
    _ensure_seeded(db)

    all_items = db.scalars(select(QuestionBankItem)).all()
    exams_rows = db.scalars(select(Examination).order_by(Examination.id.asc())).all()
    exam_by_id = {e.id: e for e in exams_rows}

    report = build_verification_report(db)
    report_by_code = {r["examination_code"]: r for r in report}

    exams_payload = []
    for exam in exams_rows:
        board = BOARDS_BY_CODE.get(
            next((e["board_code"] for e in EXAMINATIONS_DATA if e["code"] == exam.code), "cbse"),
            {},
        )
        cls = CLASSES_BY_CODE.get(
            next((e["class_code"] for e in EXAMINATIONS_DATA if e["code"] == exam.code), "class_11"),
            {},
        )
        rep = report_by_code.get(exam.code, {})
        exams_payload.append(
            {
                "code": exam.code,
                "name": exam.name,
                "category": exam.category,
                "board_code": board.get("code", "cbse"),
                "board_name": board.get("name", "CBSE"),
                "supports_state_selection": board.get("supports_state_selection", False),
                "class_code": cls.get("code", "class_11"),
                "class_label": cls.get("label", "Class 11"),
                "subject": exam.subject,
                "default_duration_sec": exam.default_duration_sec,
                "supports_descriptive": exam.supports_descriptive,
                "is_configurable": exam.is_configurable,
                "official_portal_url": exam.official_portal_url,
                "verified_pyq_count": rep.get("verified_pyq_count", 0),
                "pyq_style_count": rep.get("pyq_style_count", 0),
                "disputed_count": rep.get("disputed_count", 0),
                "verified_years": rep.get("verified_years", []),
            }
        )

    active_items = [q for q in all_items if q.verification_status != "disputed_review"]
    verified_total = sum(1 for q in active_items if q.is_verified_pyq)
    style_total = sum(1 for q in active_items if not q.is_verified_pyq)
    disputed_total = sum(1 for q in all_items if q.verification_status == "disputed_review")

    years = sorted({q.exam_year for q in active_items if q.is_verified_pyq and q.exam_year is not None}, reverse=True)
    chapters_meta: dict[str, set[str]] = {}
    for q in active_items:
        ex_code = exam_by_id[q.examination_id].code if q.examination_id in exam_by_id else "all"
        chapters_meta.setdefault(q.chapter, set()).add(ex_code)

    chapters_list = [
        {"chapter": ch, "examinations": sorted(codes)}
        for ch, codes in sorted(chapters_meta.items())
    ]
    specific_topics = sorted({q.topic for q in active_items})

    return {
        "topics": ["Mixed", *TOPICS],
        "specific_topics": specific_topics,
        "difficulties": list(DIFFICULTIES),
        "total_questions_in_bank": len(active_items),
        "verified_pyq_total": verified_total,
        "pyq_style_total": style_total,
        "disputed_total": disputed_total,
        "boards": BOARDS_DATA,
        "classes": CLASSES_DATA,
        "states": STATE_BOARDS_CATALOG,
        "examinations": exams_payload,
        "years": years,
        "chapters": chapters_list,
        "question_types": QUESTION_TYPES_CATALOG,
        "practice_modes": PRACTICE_MODES_CATALOG,
        "source_categories": [
            {"code": "all", "label": "All Questions (Verified PYQs + PYQ-Style Practice)"},
            {"code": "verified_pyq", "label": "Verified Authentic PYQs Only"},
            {"code": "pyq_style_practice", "label": "PYQ-Style Practice Questions Only"},
        ],
        "verification_report": report,
    }


def list_pyq_questions(
    db: Session,
    *,
    examination_code: str = "all",
    board_code: str = "all",
    class_code: str = "all",
    state_board: str | None = None,
    exam_year: int | None = None,
    chapter: str = "all",
    topic: str = "Mixed",
    difficulty: str = "all",
    question_type: str = "all",
    source_category: str = "all",
    include_disputed: bool = False,
    summary_only: bool = False,
) -> dict:
    """List matching PYQ & practice items with verification badges and source references."""
    _ensure_seeded(db)
    items = query_filtered_pyq_items(
        db,
        examination_code=examination_code,
        board_code=board_code,
        class_code=class_code,
        state_board=state_board,
        exam_year=exam_year,
        chapter=chapter,
        topic=topic,
        difficulty=difficulty,
        question_type=question_type,
        source_category=source_category,
        include_disputed=include_disputed,
    )
    verified_count = sum(1 for q in items if q.is_verified_pyq)
    style_count = sum(
        1 for q in items if not q.is_verified_pyq and q.verification_status == "pyq_style_practice"
    )
    disputed_count = sum(1 for q in items if q.verification_status == "disputed_review")

    if summary_only:
        return {
            "count": len(items),
            "verified_pyq_count": verified_count,
            "pyq_style_count": style_count,
            "disputed_count": disputed_count,
            "questions": [],
        }

    exam_map = {e.id: e for e in db.scalars(select(Examination)).all()}
    board_map = {b.id: b for b in db.scalars(select(ExamBoard)).all()}
    class_map = {c.id: c for c in db.scalars(select(ExamClassLevel)).all()}
    q_ids = [q.id for q in items]
    ak_map = (
        {ak.question_id: ak for ak in db.scalars(select(AnswerKey).where(AnswerKey.question_id.in_(q_ids))).all()}
        if q_ids
        else {}
    )

    serialized = []
    for item in items:
        row = serialize_pyq_for_client(
            db,
            item,
            exam_map=exam_map,
            board_map=board_map,
            class_map=class_map,
            answer_key_map=ak_map,
        )
        ak = ak_map.get(item.id)
        row["disputed_flag"] = bool(ak.disputed_flag) if ak else False
        row["dispute_note"] = ak.dispute_note if ak else None
        serialized.append(row)

    return {
        "count": len(serialized),
        "verified_pyq_count": verified_count,
        "pyq_style_count": style_count,
        "disputed_count": disputed_count,
        "questions": serialized,
    }


def flag_question_for_review(
    db: Session,
    learner: LearnerProfile,
    question_id: str,
    reason: str,
) -> dict:
    """Flag a question's answer key as disputed/incomplete for manual verification."""
    _ensure_seeded(db)
    question = db.scalar(select(QuestionBankItem).where(QuestionBankItem.id == question_id))
    answer_key = db.scalar(select(AnswerKey).where(AnswerKey.question_id == question_id))
    if question is None or answer_key is None:
        raise ValueError("Question not found.")

    cleaned_reason = reason.strip()
    if len(cleaned_reason) < 5:
        raise ValueError("Provide a clear reason (at least 5 characters) to flag this question.")

    question.verification_status = "disputed_review"
    answer_key.disputed_flag = True
    answer_key.dispute_note = f"Flagged by @{learner.username}: {cleaned_reason}"

    db.add(
        ActivityEvent(
            learner_id=learner.id,
            event_type="question_flagged",
            title=f"Flagged Question {question.id} for Review",
            description=cleaned_reason,
            xp_delta=0,
        )
    )
    db.commit()
    return {
        "question_id": question.id,
        "verification_status": question.verification_status,
        "disputed_flag": answer_key.disputed_flag,
        "dispute_note": answer_key.dispute_note,
    }


def start_quiz_session(
    db: Session,
    learner: LearnerProfile,
    topic: str = "Mixed",
    difficulty: str = "easy",
    mode: str = "adaptive",
    num_questions: int = 5,
    examination_code: str = "all",
    board_code: str = "all",
    class_code: str = "all",
    state_board: str | None = None,
    exam_year: int | None = None,
    chapter: str = "all",
    question_type: str = "all",
    source_category: str = "all",
    practice_mode: str | None = None,
    custom_exam_name: str | None = None,
) -> dict:
    """Create a persisted PYQ/adaptive QuizSession scoped to the signed-in learner."""
    _ensure_seeded(db)

    is_legacy_core_request = (
        practice_mode is None
        and examination_code == "all"
        and board_code == "all"
        and class_code == "all"
        and not state_board
        and exam_year is None
        and chapter == "all"
        and question_type == "all"
        and source_category == "all"
        and not custom_exam_name
    )

    valid_diff = difficulty if difficulty in (*DIFFICULTIES, "all") else "easy"
    effective_diff = "easy" if valid_diff == "all" else valid_diff
    valid_mode = mode if mode in ("adaptive", "fixed") else "adaptive"
    resolved_practice_mode = practice_mode or "mixed_pyq"
    valid_practice_mode = (
        resolved_practice_mode
        if resolved_practice_mode in ("chapter_practice", "full_paper", "year_practice", "mixed_pyq", "timed_exam")
        else "mixed_pyq"
    )
    target = max(1, min(30, num_questions))

    effective_source = "core_bank" if is_legacy_core_request else source_category
    if valid_practice_mode == "full_paper" and source_category == "all":
        # Full previous-year paper prefers verified PYQs for the selected exam/year if available
        verified_pool = query_filtered_pyq_items(
            db,
            examination_code=examination_code,
            board_code=board_code,
            class_code=class_code,
            state_board=state_board,
            exam_year=exam_year,
            chapter=chapter,
            topic=topic,
            difficulty="all" if valid_diff == "all" else valid_diff,
            question_type=question_type,
            source_category="verified_pyq",
        )
        if verified_pool:
            effective_source = "verified_pyq"

    if valid_practice_mode in ("full_paper", "year_practice", "timed_exam", "chapter_practice") or valid_mode == "fixed":
        pool = query_filtered_pyq_items(
            db,
            examination_code=examination_code,
            board_code=board_code,
            class_code=class_code,
            state_board=state_board,
            exam_year=exam_year,
            chapter=chapter,
            topic=topic,
            difficulty=valid_diff if valid_mode == "fixed" else "all",
            question_type=question_type,
            source_category=effective_source,
        )
        # Fallback if difficulty filter narrowed a specific exam/year down to 0
        if not pool and valid_mode == "fixed" and valid_diff != "all":
            pool = query_filtered_pyq_items(
                db,
                examination_code=examination_code,
                board_code=board_code,
                class_code=class_code,
                state_board=state_board,
                exam_year=exam_year,
                chapter=chapter,
                topic=topic,
                difficulty="all",
                question_type=question_type,
                source_category=effective_source,
            )

        if not pool and examination_code == "all" and exam_year is None and source_category == "all":
            pool = query_filtered_pyq_items(
                db,
                topic=topic,
                difficulty="all",
                source_category=effective_source,
            )

        if not pool:
            raise ValueError(
                "No questions match the selected examination, board, year, chapter, format, or verification category."
            )

        selected_items = pool if valid_practice_mode == "full_paper" else pool[:target]
        target = len(selected_items)
        first_question = selected_items[0]
        queue_ids = [item.id for item in selected_items]
    else:
        first_question = select_next_pyq_question(
            db=db,
            learner_id=learner.id,
            examination_code=examination_code,
            board_code=board_code,
            class_code=class_code,
            state_board=state_board,
            exam_year=exam_year,
            chapter=chapter,
            topic=topic,
            difficulty=effective_diff,
            question_type=question_type,
            source_category=effective_source,
            mode=valid_mode,
        )
        queue_ids = None

    exam_meta = EXAMS_BY_CODE.get(examination_code)
    total_time_limit_sec = None
    if valid_practice_mode == "timed_exam":
        total_time_limit_sec = exam_meta["default_duration_sec"] if exam_meta else max(180, target * 60)

    session = QuizSession(
        id=str(uuid.uuid4()),
        learner_id=learner.id,
        mode=valid_mode,
        practice_mode=valid_practice_mode,
        examination_code=examination_code,
        board_code=board_code,
        class_code=class_code,
        state_board=state_board,
        exam_year=exam_year,
        chapter=chapter,
        question_type=question_type,
        source_category=effective_source,
        time_limit_total_sec=total_time_limit_sec,
        question_ids_json=json.dumps(queue_ids) if queue_ids is not None else None,
        topic=topic,
        initial_difficulty=effective_diff,
        current_difficulty=effective_diff,
        target_questions=target,
        answered_count=0,
        correct_count=0,
        consecutive_correct=0,
        consecutive_incorrect=0,
        total_response_time_ms=0.0,
        current_question_id=first_question.id,
        status="active",
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "session_id": session.id,
        "mode": session.mode,
        "practice_mode": session.practice_mode,
        "examination_code": session.examination_code,
        "topic": session.topic,
        "current_difficulty": session.current_difficulty,
        "target_questions": session.target_questions,
        "answered_count": session.answered_count,
        "time_limit_total_sec": session.time_limit_total_sec,
        "question": serialize_pyq_for_client(db, first_question, custom_exam_name=custom_exam_name),
    }


def _evaluate_multi_format_answer(
    question: QuestionBankItem,
    answer_key: AnswerKey,
    *,
    selected_option: str | None = None,
    selected_options: list[str] | None = None,
    numerical_answer: float | str | None = None,
    match_mapping: dict[str, str] | None = None,
    descriptive_answer: str | None = None,
    timed_out: bool = False,
) -> tuple[bool, dict, dict]:
    """Evaluate answer against verified AnswerKey across all 7 question formats."""
    payload = json.loads(answer_key.key_payload_json)
    qtype = question.question_type

    if timed_out:
        return False, {"timed_out": True}, {"display_answer": answer_key.display_answer}

    if qtype in ("single_mcq", "assertion_reason", "true_false"):
        expected = payload["answer"]
        submitted = (selected_option or "").strip()
        return submitted == expected, {"selected_option": submitted}, {"display_answer": answer_key.display_answer}

    if qtype == "multiple_correct":
        expected_set = {opt.strip() for opt in payload.get("answers", [])}
        chosen_list = selected_options if selected_options is not None else (
            [part.strip() for part in (selected_option or "").split("||") if part.strip()]
        )
        chosen_set = {opt.strip() for opt in chosen_list if opt.strip()}
        return chosen_set == expected_set, {"selected_options": sorted(chosen_set)}, {
            "display_answer": answer_key.display_answer,
            "correct_options": payload.get("answers", []),
        }

    if qtype == "numerical":
        expected_val = float(payload["value"])
        tolerance = float(payload.get("tolerance", 0.01))
        raw_num = numerical_answer if numerical_answer is not None else selected_option
        parsed_val = None
        is_correct = False
        if raw_num is not None and str(raw_num).strip() != "":
            try:
                parsed_val = float(str(raw_num).strip())
                is_correct = abs(parsed_val - expected_val) <= tolerance
            except ValueError:
                is_correct = False
        return is_correct, {"numerical_answer": raw_num, "parsed_value": parsed_val}, {
            "display_answer": answer_key.display_answer,
            "unit": answer_key.unit,
        }

    if qtype == "match_following":
        expected_str = payload.get("answer", "")
        expected_map = payload.get("mapping", {})
        if match_mapping:
            norm_map = {str(k).strip().upper(): str(v).strip().upper() for k, v in match_mapping.items()}
            norm_expected = {str(k).strip().upper(): str(v).strip().upper() for k, v in expected_map.items()}
            return norm_map == norm_expected, {"match_mapping": norm_map}, {
                "display_answer": answer_key.display_answer,
                "mapping": expected_map,
            }
        submitted = (selected_option or "").strip()
        return submitted == expected_str, {"selected_option": submitted}, {
            "display_answer": answer_key.display_answer,
            "mapping": expected_map,
        }

    if qtype == "descriptive":
        text_ans = (descriptive_answer if descriptive_answer is not None else selected_option) or ""
        lowered = text_ans.lower()
        keywords = [str(kw).lower() for kw in payload.get("keywords", [])]
        matched = [kw for kw in keywords if kw in lowered]
        min_kw = int(payload.get("min_keywords", 2))
        is_correct = len(matched) >= min_kw and len(text_ans.strip()) >= 15
        return is_correct, {
            "descriptive_answer": text_ans.strip(),
            "matched_keywords": matched,
        }, {
            "display_answer": answer_key.display_answer,
            "model_answer": payload.get("model_answer", answer_key.display_answer),
            "matched_keywords": matched,
            "required_keywords": keywords,
        }

    return False, {"selected_option": selected_option}, {"display_answer": answer_key.display_answer}


def _update_topic_performance(
    db: Session,
    learner_id: int,
    topic: str,
    is_correct: bool,
) -> None:
    row = db.scalar(
        select(TopicPerformance).where(
            TopicPerformance.learner_id == learner_id,
            TopicPerformance.topic == topic,
        )
    )
    if row is None:
        row = TopicPerformance(
            learner_id=learner_id,
            topic=topic,
            attempts=0,
            correct=0,
            accuracy_pct=0.0,
        )
        db.add(row)

    row.attempts += 1
    if is_correct:
        row.correct += 1
    row.accuracy_pct = round((row.correct / row.attempts) * 100.0, 1)
    row.updated_at = datetime.now(timezone.utc)


def _update_learning_streak(learner: LearnerProfile) -> None:
    today = datetime.now(timezone.utc).date()
    today_str = today.isoformat()
    yesterday_str = (today - timedelta(days=1)).isoformat()

    if learner.last_quiz_date == today_str:
        if learner.streak_days == 0:
            learner.streak_days = 1
    elif learner.last_quiz_date == yesterday_str:
        learner.streak_days += 1
    else:
        learner.streak_days = 1

    learner.last_quiz_date = today_str
    learner.last_active_at = datetime.now(timezone.utc)


def submit_quiz_answer(
    db: Session,
    learner: LearnerProfile,
    session_id: str,
    question_id: str,
    selected_option: str | None = None,
    selected_options: list[str] | None = None,
    numerical_answer: float | str | None = None,
    match_mapping: dict[str, str] | None = None,
    descriptive_answer: str | None = None,
    response_time_ms: float = 5000.0,
    timed_out: bool = False,
) -> dict:
    """Evaluate a multi-format answer, verify session ownership, log history, and return feedback."""
    _ensure_seeded(db)

    session = db.scalar(select(QuizSession).where(QuizSession.id == session_id))
    if session is None:
        raise ValueError("Quiz session not found.")
    if session.learner_id != learner.id:
        raise PermissionError("You do not have access to this quiz session.")
    if session.status != "active":
        raise ValueError("Quiz session is already completed.")

    question = db.scalar(select(QuestionBankItem).where(QuestionBankItem.id == question_id))
    answer_key = db.scalar(select(AnswerKey).where(AnswerKey.question_id == question_id))
    if question is None or answer_key is None:
        raise ValueError("Invalid question ID.")

    is_correct, submitted_payload, key_details = _evaluate_multi_format_answer(
        question,
        answer_key,
        selected_option=selected_option,
        selected_options=selected_options,
        numerical_answer=numerical_answer,
        match_mapping=match_mapping,
        descriptive_answer=descriptive_answer,
        timed_out=timed_out,
    )

    clamped_time = max(100.0, min(120000.0, float(response_time_ms)))
    exam = db.scalar(select(Examination).where(Examination.id == question.examination_id))

    history_row = QuestionHistory(
        learner_id=learner.id,
        session_id=session.id,
        question_id=question.id,
        examination_code=exam.code if exam else session.examination_code,
        chapter=question.chapter,
        topic=question.ml_domain,
        question_type=question.question_type,
        is_verified_pyq=question.is_verified_pyq,
        difficulty=question.difficulty,
        is_correct=is_correct,
        submitted_answer_json=json.dumps(submitted_payload),
        response_time_ms=clamped_time,
        timed_out=timed_out,
    )
    db.add(history_row)

    _update_topic_performance(db, learner.id, question.ml_domain, is_correct)

    session.answered_count += 1
    if is_correct:
        session.correct_count += 1
    session.total_response_time_ms += clamped_time

    next_diff, new_corr_streak, new_inc_streak, adaptive_note = compute_next_difficulty(
        current_difficulty=session.current_difficulty,
        is_correct=is_correct,
        consecutive_correct=session.consecutive_correct,
        consecutive_incorrect=session.consecutive_incorrect,
        mode=session.mode,
    )
    session.current_difficulty = next_diff
    session.consecutive_correct = new_corr_streak
    session.consecutive_incorrect = new_inc_streak

    xp_for_question = XP_PER_CORRECT.get(question.difficulty, 10) if is_correct else 0

    completed_summary = None
    next_question_payload = None

    if session.answered_count >= session.target_questions:
        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        session.current_question_id = None

        session_answers = db.scalars(
            select(QuestionHistory).where(QuestionHistory.session_id == session.id)
        ).all()
        base_xp = sum(
            XP_PER_CORRECT.get(ans.difficulty, 10) for ans in session_answers if ans.is_correct
        )
        if history_row not in session_answers:
            base_xp += xp_for_question

        verified_in_session = sum(1 for ans in session_answers if ans.is_verified_pyq)
        style_in_session = sum(1 for ans in session_answers if not ans.is_verified_pyq)
        if history_row not in session_answers:
            if history_row.is_verified_pyq:
                verified_in_session += 1
            else:
                style_in_session += 1

        score_pct = round((session.correct_count / session.target_questions) * 100.0, 1)
        accuracy_bonus = 20 if score_pct >= 80.0 else 0
        total_xp = base_xp + accuracy_bonus
        avg_rt = round(session.total_response_time_ms / session.answered_count, 1)

        exam_display = EXAMS_BY_CODE.get(session.examination_code, {}).get("name", session.topic)
        attempt_label = (
            f"{exam_display} ({session.exam_year})"
            if session.examination_code != "all" and session.exam_year
            else (exam_display if session.examination_code != "all" else session.topic)
        )

        attempt = QuizAttempt(
            learner_id=learner.id,
            examination_code=session.examination_code,
            practice_mode=session.practice_mode,
            exam_year=session.exam_year,
            verified_pyq_count=verified_in_session,
            pyq_style_count=style_in_session,
            topic=attempt_label,
            difficulty=f"{session.initial_difficulty}->{session.current_difficulty}"
            if session.mode == "adaptive" and session.initial_difficulty != session.current_difficulty
            else session.current_difficulty,
            total_questions=session.target_questions,
            correct_answers=session.correct_count,
            score_pct=score_pct,
            avg_response_time_ms=avg_rt,
            xp_earned=total_xp,
        )
        db.add(attempt)

        learner.xp += total_xp
        _update_learning_streak(learner)

        db.add(
            ActivityEvent(
                learner_id=learner.id,
                event_type="quiz_completed",
                title=f"Completed {attempt_label}",
                description=(
                    f"Scored {session.correct_count}/{session.target_questions} ({score_pct}%) "
                    f"in {session.practice_mode.replace('_', ' ')} · Earned +{total_xp} XP."
                ),
                xp_delta=total_xp,
            )
        )
        db.flush()
        newly_unlocked = evaluate_achievements(db, learner)

        completed_summary = {
            "total_questions": session.target_questions,
            "correct_answers": session.correct_count,
            "score_pct": score_pct,
            "avg_response_time_ms": avg_rt,
            "xp_earned": total_xp,
            "accuracy_bonus": accuracy_bonus,
            "verified_pyq_count": verified_in_session,
            "pyq_style_count": style_in_session,
            "newly_unlocked_badges": newly_unlocked,
            "total_learner_xp": learner.xp,
            "streak_days": learner.streak_days,
        }
    else:
        answered_in_session = set(
            db.scalars(
                select(QuestionHistory.question_id).where(
                    QuestionHistory.session_id == session.id
                )
            ).all()
        )
        answered_in_session.add(question.id)

        next_q = None
        if session.question_ids_json:
            queued = json.loads(session.question_ids_json)
            for candidate_id in queued:
                if candidate_id not in answered_in_session:
                    next_q = db.scalar(select(QuestionBankItem).where(QuestionBankItem.id == candidate_id))
                    if next_q is not None:
                        break

        if next_q is None:
            next_q = select_next_pyq_question(
                db=db,
                learner_id=learner.id,
                examination_code=session.examination_code,
                board_code=session.board_code or "all",
                class_code=session.class_code or "all",
                state_board=session.state_board,
                exam_year=session.exam_year,
                chapter=session.chapter or "all",
                topic=session.topic,
                difficulty=session.current_difficulty,
                question_type=session.question_type or "all",
                source_category=session.source_category,
                mode=session.mode,
                exclude_ids=answered_in_session,
            )
        session.current_question_id = next_q.id
        next_question_payload = serialize_pyq_for_client(db, next_q)

    db.commit()

    return {
        "session_id": session.id,
        "status": session.status,
        "answered_count": session.answered_count,
        "target_questions": session.target_questions,
        "feedback": {
            "question_id": question.id,
            "question_type": question.question_type,
            "is_correct": is_correct,
            "timed_out": timed_out,
            "correct_answer": key_details["display_answer"],
            "answer_details": key_details,
            "explanation": question.explanation,
            "is_verified_pyq": question.is_verified_pyq,
            "source_label": _source_label(question),
            "source_reference": question.source_reference,
            "source_url": question.source_url,
            "xp_gained": xp_for_question,
            "next_difficulty": session.current_difficulty,
            "adaptive_transition": adaptive_note,
        },
        "next_question": next_question_payload,
        "summary": completed_summary,
    }


def get_quiz_history(db: Session, learner: LearnerProfile, limit: int = 20) -> list[dict]:
    """Return persisted quiz and PYQ attempts strictly for the signed-in learner."""
    attempts = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.learner_id == learner.id)
        .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": a.id,
            "examination_code": a.examination_code,
            "practice_mode": a.practice_mode,
            "exam_year": a.exam_year,
            "verified_pyq_count": a.verified_pyq_count,
            "pyq_style_count": a.pyq_style_count,
            "topic": a.topic,
            "difficulty": a.difficulty,
            "total_questions": a.total_questions,
            "correct_answers": a.correct_answers,
            "score_pct": round(a.score_pct, 1),
            "avg_response_time_ms": round(a.avg_response_time_ms, 1),
            "xp_earned": a.xp_earned,
            "created_at": a.created_at.isoformat(),
        }
        for a in attempts
    ]
