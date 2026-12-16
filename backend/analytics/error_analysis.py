"""Deterministic recurring incorrect answer detection and evidence builder."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from backend.schemas.assessment import AssessmentRow, RecurringErrorPattern


def detect_recurring_errors(
    rows: Iterable[AssessmentRow | dict],
    min_incorrect_count: int = 2,
) -> list[RecurringErrorPattern]:
    """Identify frequently selected incorrect answers across student responses."""
    question_totals: dict[str, int] = defaultdict(int)
    wrong_groups: dict[tuple[str, str], dict] = {}

    for raw in rows:
        row = raw if isinstance(raw, AssessmentRow) else AssessmentRow.model_validate(raw)
        question_totals[row.question_id] += 1
        if row.is_correct:
            continue

        key = (row.question_id, row.submitted_answer)
        if key not in wrong_groups:
            wrong_groups[key] = {
                "question_id": row.question_id,
                "concept": row.concept,
                "question_text": row.question,
                "correct_answer": row.correct_answer,
                "incorrect_answer": row.submitted_answer,
                "count": 0,
                "students": set(),
            }
        wrong_groups[key]["count"] += 1
        wrong_groups[key]["students"].add(row.student_id)

    patterns: list[RecurringErrorPattern] = []
    for entry in wrong_groups.values():
        if entry["count"] < min_incorrect_count:
            continue
        q_total = question_totals[entry["question_id"]]
        error_rate = round((entry["count"] / q_total) * 100.0, 2) if q_total else 0.0
        patterns.append(
            RecurringErrorPattern(
                question_id=entry["question_id"],
                concept=entry["concept"],
                question_text=entry["question_text"],
                correct_answer=entry["correct_answer"],
                incorrect_answer=entry["incorrect_answer"],
                incorrect_count=entry["count"],
                total_question_attempts=q_total,
                error_rate=error_rate,
                affected_students=sorted(entry["students"]),
            )
        )

    patterns.sort(key=lambda item: (-item.incorrect_count, -item.error_rate, item.question_id))
    return patterns
