"""Deterministic class analytics, learning gaps, and recurring error endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from backend.analytics.concept_analysis import (
    GAP_THRESHOLDS_DOC,
    analyze_concepts,
    analyze_students,
    compute_overall_accuracy,
)
from backend.analytics.error_analysis import detect_recurring_errors
from backend.schemas.assessment import (
    AssessmentSummary,
    ClassAnalyticsResponse,
    LearningGapResponse,
    RecurringErrorsResponse,
)
from backend.schemas.student import UserProfileResponse
from backend.services.firebase_service import COLLECTIONS, firebase_service
from backend.utils.security import require_faculty

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


def _load_faculty_assessment_and_results(
    assessment_id: str,
    faculty: UserProfileResponse,
) -> tuple[AssessmentSummary, list[dict[str, Any]]]:
    doc = firebase_service.get_doc(COLLECTIONS["assessments"], assessment_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    if doc.get("faculty_id") != faculty.uid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this assessment.")
    results = firebase_service.query_docs(
        COLLECTIONS["student_results"],
        filters=[("assessment_id", assessment_id)],
    )
    return AssessmentSummary(**doc), results


@router.get("/overview")
def get_faculty_overview(faculty: UserProfileResponse = Depends(require_faculty)) -> dict[str, Any]:
    """Aggregate overview metrics across the faculty's uploaded assessments."""
    assessments = [
        AssessmentSummary(**d)
        for d in firebase_service.query_docs(
            COLLECTIONS["assessments"],
            filters=[("faculty_id", faculty.uid)],
        )
    ]
    assessments.sort(key=lambda item: item.created_at, reverse=True)
    if not assessments:
        return {
            "total_students": 0,
            "total_assessments": 0,
            "overall_class_accuracy": None,
            "weak_concepts_count": 0,
            "latest_assessment": None,
            "concept_metrics": [],
            "recent_assessments": [],
        }

    latest = assessments[0]
    latest_results = firebase_service.query_docs(
        COLLECTIONS["student_results"],
        filters=[("assessment_id", latest.assessment_id)],
    )
    concept_metrics = analyze_concepts(latest_results)

    all_students: set[str] = set()
    all_rows: list[dict[str, Any]] = []
    for a in assessments:
        rows = firebase_service.query_docs(
            COLLECTIONS["student_results"],
            filters=[("assessment_id", a.assessment_id)],
        )
        all_rows.extend(rows)
        for r in rows:
            all_students.add(r["student_id"])

    return {
        "total_students": len(all_students),
        "total_assessments": len(assessments),
        "overall_class_accuracy": compute_overall_accuracy(all_rows),
        "weak_concepts_count": sum(1 for c in concept_metrics if c.mastery_level == "Weak"),
        "latest_assessment": latest.model_dump(),
        "concept_metrics": [c.model_dump() for c in concept_metrics],
        "recent_assessments": [a.model_dump() for a in assessments[:5]],
    }


@router.get("/class/{assessment_id}", response_model=ClassAnalyticsResponse)
def get_class_analytics(
    assessment_id: str,
    faculty: UserProfileResponse = Depends(require_faculty),
) -> ClassAnalyticsResponse:
    """Return deterministic class, concept, and student performance analytics."""
    assessment, results = _load_faculty_assessment_and_results(assessment_id, faculty)
    concept_metrics = analyze_concepts(results)
    student_metrics = analyze_students(results)

    return ClassAnalyticsResponse(
        assessment=assessment,
        overall_accuracy=compute_overall_accuracy(results),
        concept_metrics=concept_metrics,
        student_metrics=student_metrics,
        strong_concepts=[c for c in concept_metrics if c.mastery_level == "Strong"],
        weak_concepts=[c for c in concept_metrics if c.mastery_level == "Weak"],
    )


@router.get("/gaps/{assessment_id}", response_model=LearningGapResponse)
def get_learning_gaps(
    assessment_id: str,
    faculty: UserProfileResponse = Depends(require_faculty),
) -> LearningGapResponse:
    """Return weak concepts and students requiring additional support."""
    _, results = _load_faculty_assessment_and_results(assessment_id, faculty)
    concept_metrics = analyze_concepts(results)
    student_metrics = analyze_students(results)

    return LearningGapResponse(
        assessment_id=assessment_id,
        thresholds=GAP_THRESHOLDS_DOC,
        weak_concepts=[c for c in concept_metrics if c.mastery_level == "Weak"],
        needs_improvement_concepts=[
            c for c in concept_metrics if c.mastery_level == "Needs Improvement"
        ],
        students_needing_support=[
            s for s in student_metrics if s.accuracy < 70.0 or len(s.weak_concepts) > 0
        ],
    )


@router.get("/errors/{assessment_id}", response_model=RecurringErrorsResponse)
def get_recurring_errors(
    assessment_id: str,
    faculty: UserProfileResponse = Depends(require_faculty),
) -> RecurringErrorsResponse:
    """Return recurring incorrect answers and supporting assessment evidence."""
    _, results = _load_faculty_assessment_and_results(assessment_id, faculty)
    patterns = detect_recurring_errors(results, min_incorrect_count=2)
    affected_concepts = sorted({p.concept for p in patterns})
    return RecurringErrorsResponse(
        assessment_id=assessment_id,
        patterns=patterns,
        affected_concepts=affected_concepts,
    )
