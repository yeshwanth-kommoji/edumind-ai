"""Schemas for assessments, CSV validation, analytics, and error patterns."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

MasteryLevel = Literal["Weak", "Needs Improvement", "Good", "Strong"]


class AssessmentRow(BaseModel):
    """Validated and server-verified assessment answer row."""

    student_id: str
    question_id: str
    concept: str
    question: str
    submitted_answer: str
    correct_answer: str
    uploaded_is_correct: bool
    is_correct: bool
    assessment_id: str


class AssessmentSummary(BaseModel):
    """Metadata and aggregate stats for an uploaded assessment."""

    assessment_id: str
    faculty_id: str
    class_id: str
    title: str
    file_path: str
    storage_backend: Literal["firebase_storage", "local_dev"]
    total_rows: int
    total_students: int
    total_questions: int
    overall_accuracy: float
    weak_concept_count: int
    mismatched_is_correct_count: int = 0
    created_at: str


class ConceptMetric(BaseModel):
    """Deterministic accuracy and gap classification for a single concept."""

    concept: str
    total_attempts: int
    correct_attempts: int
    incorrect_attempts: int
    accuracy: float
    mastery_level: MasteryLevel
    affected_students: list[str] = Field(default_factory=list)


class StudentPerformanceMetric(BaseModel):
    """Deterministic per-student performance summary."""

    student_id: str
    total_attempts: int
    correct_attempts: int
    accuracy: float
    mastery_level: MasteryLevel
    weak_concepts: list[str] = Field(default_factory=list)


class RecurringErrorPattern(BaseModel):
    """Evidence-backed recurring incorrect answer pattern."""

    question_id: str
    concept: str
    question_text: str
    correct_answer: str
    incorrect_answer: str
    incorrect_count: int
    total_question_attempts: int
    error_rate: float
    affected_students: list[str] = Field(default_factory=list)


class ClassAnalyticsResponse(BaseModel):
    """Class-level deterministic analytics payload."""

    assessment: AssessmentSummary
    overall_accuracy: float
    concept_metrics: list[ConceptMetric]
    student_metrics: list[StudentPerformanceMetric]
    strong_concepts: list[ConceptMetric]
    weak_concepts: list[ConceptMetric]


class LearningGapResponse(BaseModel):
    """Concept-level learning gaps and students needing additional support."""

    assessment_id: str
    thresholds: dict[str, str]
    weak_concepts: list[ConceptMetric]
    needs_improvement_concepts: list[ConceptMetric]
    students_needing_support: list[StudentPerformanceMetric]


class RecurringErrorsResponse(BaseModel):
    """Recurring incorrect answers and supporting assessment evidence."""

    assessment_id: str
    patterns: list[RecurringErrorPattern]
    affected_concepts: list[str]
