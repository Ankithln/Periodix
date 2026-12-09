"""Idempotent database seeding and verification reporting for Examination Boards, PYQs, and Answer Keys."""

import json
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.pyq_bank import (
    BOARDS_DATA,
    CLASSES_DATA,
    EXAMINATIONS_DATA,
    PYQ_STYLE_PRACTICE_QUESTIONS,
    QUESTION_SOURCES_DATA,
    VERIFIED_AUTHENTIC_PYQS,
    PYQRecord,
)
from app.data.quiz_bank import QUESTION_BANK
from app.models.pyq import (
    AnswerKey,
    ChapterTopic,
    ExamBoard,
    ExamClassLevel,
    Examination,
    QuestionBankItem,
    QuestionSource,
)

TOPIC_TO_EXAM_AND_CHAPTER = {
    "Element Symbols & Identities": ("cbse_11_chem", "Some Basic Concepts of Chemistry"),
    "Periodic Families & Classification": ("cbse_11_chem", "Classification of Elements and Periodicity"),
    "Electron Configuration & Orbitals": ("cbse_11_chem", "Structure of Atom"),
    "Periodic Trends": ("jee_main", "Classification of Elements and Periodicity"),
    "Atomic Mass & Physical States": ("neet", "States & Atomic Properties"),
}


@lru_cache(maxsize=1)
def get_all_canonical_records() -> tuple[PYQRecord, ...]:
    """Combine verified authentic PYQs, curated multi-format practice items, and core element questions."""
    records: list[PYQRecord] = list(VERIFIED_AUTHENTIC_PYQS) + list(PYQ_STYLE_PRACTICE_QUESTIONS)

    for q in QUESTION_BANK:
        exam_code, chapter_name = TOPIC_TO_EXAM_AND_CHAPTER.get(
            q.topic, ("cbse_11_chem", "General Chemistry")
        )
        exam_meta = next(item for item in EXAMINATIONS_DATA if item["code"] == exam_code)
        records.append(
            PYQRecord(
                id=q.id,
                examination_code=exam_code,
                board_code=exam_meta["board_code"],
                class_code=exam_meta["class_code"],
                state_board=None,
                subject=exam_meta["subject"],
                chapter=chapter_name,
                topic=q.topic,
                ml_domain=q.topic,
                exam_year=None,
                question_number_ref=None,
                question_type="single_mcq",
                difficulty=q.difficulty,
                prompt=q.prompt,
                options=list(q.options),
                key_payload={"answer": q.correct_answer},
                display_answer=q.correct_answer,
                unit=None,
                explanation=q.explanation,
                source_code="periodix_practice_bank",
                source_url="https://ncert.nic.in",
                source_reference="PYQ-Style Practice Question (PERIODIX Validated 118-Element Bank)",
                is_verified_pyq=False,
                verification_status="pyq_style_practice",
                verified_by="PERIODIX 118-Element Dataset Cross-Check",
                time_limit_sec=q.time_limit_sec,
            )
        )
    return tuple(records)


def ensure_pyq_database_seeded(db: Session) -> None:
    """Populate examination hierarchy, sources, chapters, question bank, and answer keys idempotently."""
    boards_by_code = {b.code: b for b in db.scalars(select(ExamBoard)).all()}
    for item in BOARDS_DATA:
        if item["code"] not in boards_by_code:
            row = ExamBoard(**item)
            db.add(row)
            db.flush()
            boards_by_code[row.code] = row

    classes_by_code = {c.code: c for c in db.scalars(select(ExamClassLevel)).all()}
    for item in CLASSES_DATA:
        if item["code"] not in classes_by_code:
            row = ExamClassLevel(**item)
            db.add(row)
            db.flush()
            classes_by_code[row.code] = row

    exams_by_code = {e.code: e for e in db.scalars(select(Examination)).all()}
    for item in EXAMINATIONS_DATA:
        if item["code"] not in exams_by_code:
            row = Examination(
                code=item["code"],
                name=item["name"],
                category=item["category"],
                board_id=boards_by_code[item["board_code"]].id,
                class_id=classes_by_code[item["class_code"]].id,
                subject=item["subject"],
                default_duration_sec=item["default_duration_sec"],
                supports_descriptive=item["supports_descriptive"],
                is_configurable=item["is_configurable"],
                official_portal_url=item["official_portal_url"],
            )
            db.add(row)
            db.flush()
            exams_by_code[row.code] = row

    sources_by_code = {s.code: s for s in db.scalars(select(QuestionSource)).all()}
    for item in QUESTION_SOURCES_DATA:
        if item["code"] not in sources_by_code:
            row = QuestionSource(**item)
            db.add(row)
            db.flush()
            sources_by_code[row.code] = row

    existing_chapters = {
        (ct.chapter, ct.topic) for ct in db.scalars(select(ChapterTopic)).all()
    }
    existing_q_ids = set(db.scalars(select(QuestionBankItem.id)).all())

    canonical_records = get_all_canonical_records()
    added_any = False

    for rec in canonical_records:
        if (rec.chapter, rec.topic) not in existing_chapters:
            db.add(ChapterTopic(chapter=rec.chapter, topic=rec.topic, ml_domain=rec.ml_domain))
            existing_chapters.add((rec.chapter, rec.topic))
            added_any = True

        if rec.id not in existing_q_ids:
            q_row = QuestionBankItem(
                id=rec.id,
                examination_id=exams_by_code[rec.examination_code].id,
                board_id=boards_by_code[rec.board_code].id,
                class_id=classes_by_code[rec.class_code].id,
                state_board=rec.state_board,
                subject=rec.subject,
                chapter=rec.chapter,
                topic=rec.topic,
                ml_domain=rec.ml_domain,
                exam_year=rec.exam_year,
                question_number_ref=rec.question_number_ref,
                question_type=rec.question_type,
                difficulty=rec.difficulty,
                prompt=rec.prompt,
                options_json=json.dumps(rec.options) if rec.options is not None else None,
                explanation=rec.explanation,
                source_id=sources_by_code[rec.source_code].id if rec.source_code in sources_by_code else None,
                source_url=rec.source_url,
                source_reference=rec.source_reference,
                is_verified_pyq=rec.is_verified_pyq,
                verification_status=rec.verification_status,
                time_limit_sec=rec.time_limit_sec,
            )
            db.add(q_row)
            db.flush()
            db.add(
                AnswerKey(
                    question_id=q_row.id,
                    key_payload_json=json.dumps(rec.key_payload),
                    display_answer=rec.display_answer,
                    unit=rec.unit,
                    verified_by=rec.verified_by,
                    disputed_flag=rec.disputed_flag,
                    dispute_note=rec.dispute_note,
                )
            )
            existing_q_ids.add(rec.id)
            added_any = True

    if added_any or boards_by_code or exams_by_code:
        db.commit()


def build_verification_report(db: Session) -> list[dict]:
    """Summarize verified authentic PYQs, PYQ-style practice counts, disputed flags, and source links per exam."""
    ensure_pyq_database_seeded(db)
    exams = db.scalars(select(Examination).order_by(Examination.id.asc())).all()
    items = db.scalars(select(QuestionBankItem)).all()

    by_exam: dict[int, list[QuestionBankItem]] = {e.id: [] for e in exams}
    for q in items:
        by_exam.setdefault(q.examination_id, []).append(q)

    report = []
    for exam in exams:
        q_list = by_exam.get(exam.id, [])
        verified_items = [
            q for q in q_list if q.is_verified_pyq and q.verification_status == "verified_pyq"
        ]
        practice_items = [
            q for q in q_list if not q.is_verified_pyq and q.verification_status == "pyq_style_practice"
        ]
        disputed_items = [q for q in q_list if q.verification_status == "disputed_review"]
        sources = sorted(
            {
                q.source_reference
                for q in verified_items
                if q.source_reference
            }
        )
        years = sorted({q.exam_year for q in verified_items if q.exam_year is not None}, reverse=True)
        report.append(
            {
                "examination_code": exam.code,
                "examination_name": exam.name,
                "category": exam.category,
                "verified_pyq_count": len(verified_items),
                "pyq_style_count": len(practice_items),
                "disputed_count": len(disputed_items),
                "verified_years": years,
                "official_portal_url": exam.official_portal_url,
                "source_references": sources,
            }
        )
    return report
