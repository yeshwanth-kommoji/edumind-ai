"""Tests for deterministic concept analytics, gap thresholds, and recurring error detection."""

from __future__ import annotations

from backend.analytics.concept_analysis import analyze_concepts, analyze_students, classify_mastery
from backend.analytics.error_analysis import detect_recurring_errors
from backend.schemas.assessment import AssessmentRow


def _row(sid: str, qid: str, concept: str, submitted: str, correct: str) -> AssessmentRow:
    return AssessmentRow(
        student_id=sid,
        question_id=qid,
        concept=concept,
        question=f"Question {qid}",
        submitted_answer=submitted,
        correct_answer=correct,
        uploaded_is_correct=submitted == correct,
        is_correct=submitted == correct,
        assessment_id="DBMS01",
    )


def test_mastery_thresholds():
    assert classify_mastery(0.0) == "Weak"
    assert classify_mastery(49.9) == "Weak"
    assert classify_mastery(50.0) == "Needs Improvement"
    assert classify_mastery(69.9) == "Needs Improvement"
    assert classify_mastery(70.0) == "Good"
    assert classify_mastery(84.9) == "Good"
    assert classify_mastery(85.0) == "Strong"
    assert classify_mastery(100.0) == "Strong"


def test_concept_and_recurring_error_detection():
    rows = [
        _row("S001", "Q001", "SQL Joins", "LEFT JOIN", "INNER JOIN"),
        _row("S002", "Q001", "SQL Joins", "LEFT JOIN", "INNER JOIN"),
        _row("S003", "Q001", "SQL Joins", "RIGHT JOIN", "INNER JOIN"),
        _row("S004", "Q001", "SQL Joins", "INNER JOIN", "INNER JOIN"),
        _row("S001", "Q002", "Normalization", "Atomic values", "Atomic values"),
        _row("S002", "Q002", "Normalization", "Atomic values", "Atomic values"),
        _row("S003", "Q002", "Normalization", "Atomic values", "Atomic values"),
        _row("S004", "Q002", "Normalization", "Atomic values", "Atomic values"),
    ]

    concepts = {c.concept: c for c in analyze_concepts(rows)}
    assert concepts["SQL Joins"].accuracy == 25.0
    assert concepts["SQL Joins"].mastery_level == "Weak"
    assert concepts["SQL Joins"].affected_students == ["S001", "S002", "S003"]

    assert concepts["Normalization"].accuracy == 100.0
    assert concepts["Normalization"].mastery_level == "Strong"

    students = {s.student_id: s for s in analyze_students(rows)}
    assert students["S001"].weak_concepts == ["SQL Joins"]
    assert students["S004"].weak_concepts == []

    errors = detect_recurring_errors(rows, min_incorrect_count=2)
    assert len(errors) == 1
    assert errors[0].incorrect_answer == "LEFT JOIN"
    assert errors[0].incorrect_count == 2
    assert errors[0].affected_students == ["S001", "S002"]
