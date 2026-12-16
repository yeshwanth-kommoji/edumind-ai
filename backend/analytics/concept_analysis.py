"""Deterministic concept accuracy, student performance, and learning gap classification."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from backend.schemas.assessment import (
    AssessmentRow,
    ConceptMetric,
    MasteryLevel,
    StudentPerformanceMetric,
)

GAP_THRESHOLDS_DOC = {
    "Weak": "0–49%",
    "Needs Improvement": "50–69%",
    "Good": "70–84%",
    "Strong": "85–100%",
}


def classify_mastery(accuracy: float) -> MasteryLevel:
    """Classify accuracy percentage using deterministic MVP thresholds."""
    if accuracy < 50.0:
        return "Weak"
    if accuracy < 70.0:
        return "Needs Improvement"
    if accuracy < 85.0:
        return "Good"
    return "Strong"


def calculate_accuracy(correct_count: int, total_count: int) -> float:
    """Compute (correct / total) * 100 rounded to 2 decimal places."""
    if total_count <= 0:
        return 0.0
    return round((correct_count / total_count) * 100.0, 2)


def analyze_concepts(rows: Iterable[AssessmentRow | dict]) -> list[ConceptMetric]:
    """Compute concept-wise deterministic accuracy and affected students."""
    stats: dict[str, dict] = defaultdict(
        lambda: {"total": 0, "correct": 0, "incorrect_students": set()}
    )

    for raw in rows:
        row = raw if isinstance(raw, AssessmentRow) else AssessmentRow.model_validate(raw)
        bucket = stats[row.concept]
        bucket["total"] += 1
        if row.is_correct:
            bucket["correct"] += 1
        else:
            bucket["incorrect_students"].add(row.student_id)

    metrics: list[ConceptMetric] = []
    for concept, data in stats.items():
        total = data["total"]
        correct = data["correct"]
        accuracy = calculate_accuracy(correct, total)
        metrics.append(
            ConceptMetric(
                concept=concept,
                total_attempts=total,
                correct_attempts=correct,
                incorrect_attempts=total - correct,
                accuracy=accuracy,
                mastery_level=classify_mastery(accuracy),
                affected_students=sorted(data["incorrect_students"]),
            )
        )

    metrics.sort(key=lambda item: (item.accuracy, item.concept))
    return metrics


def analyze_students(rows: Iterable[AssessmentRow | dict]) -> list[StudentPerformanceMetric]:
    """Compute student-wise deterministic accuracy and per-student weak concepts."""
    student_totals: dict[str, dict] = defaultdict(lambda: {"total": 0, "correct": 0})
    student_concepts: dict[str, dict[str, dict]] = defaultdict(
        lambda: defaultdict(lambda: {"total": 0, "correct": 0})
    )

    for raw in rows:
        row = raw if isinstance(raw, AssessmentRow) else AssessmentRow.model_validate(raw)
        student_totals[row.student_id]["total"] += 1
        student_concepts[row.student_id][row.concept]["total"] += 1
        if row.is_correct:
            student_totals[row.student_id]["correct"] += 1
            student_concepts[row.student_id][row.concept]["correct"] += 1

    results: list[StudentPerformanceMetric] = []
    for student_id, totals in student_totals.items():
        accuracy = calculate_accuracy(totals["correct"], totals["total"])
        weak_concepts = []
        for concept, c_stats in student_concepts[student_id].items():
            c_acc = calculate_accuracy(c_stats["correct"], c_stats["total"])
            if classify_mastery(c_acc) == "Weak":
                weak_concepts.append(concept)

        results.append(
            StudentPerformanceMetric(
                student_id=student_id,
                total_attempts=totals["total"],
                correct_attempts=totals["correct"],
                accuracy=accuracy,
                mastery_level=classify_mastery(accuracy),
                weak_concepts=sorted(weak_concepts),
            )
        )

    results.sort(key=lambda item: (item.accuracy, item.student_id))
    return results


def compute_overall_accuracy(rows: Iterable[AssessmentRow | dict]) -> float:
    """Compute overall assessment accuracy across all row attempts."""
    total = 0
    correct = 0
    for raw in rows:
        row = raw if isinstance(raw, AssessmentRow) else AssessmentRow.model_validate(raw)
        total += 1
        if row.is_correct:
            correct += 1
    return calculate_accuracy(correct, total)
