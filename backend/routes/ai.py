"""Gemini AI endpoints for misconception analysis and concept explanations."""

from __future__ import annotations

from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, status

from backend.analytics.concept_analysis import analyze_concepts
from backend.analytics.error_analysis import detect_recurring_errors
from backend.schemas.quiz import (
    ConceptExplainRequest,
    ConceptExplanationOutput,
    InsightRecord,
    MisconceptionAnalysisRequest,
)
from backend.schemas.student import UserProfileResponse
from backend.services.firebase_service import COLLECTIONS, firebase_service
from backend.services.gemini_service import GeminiConfigurationError, gemini_service
from backend.utils.security import require_authenticated, require_faculty

router = APIRouter(prefix="/api/ai", tags=["Gemini AI"])
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")


@router.post("/analyse", response_model=InsightRecord)
def analyze_concept_misconceptions(
    payload: MisconceptionAnalysisRequest,
    faculty: UserProfileResponse = Depends(require_faculty),
) -> InsightRecord:
    """Send verified concept statistics and recurring errors to Gemini for misconception analysis."""
    assessment = firebase_service.get_doc(COLLECTIONS["assessments"], payload.assessment_id)
    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    if assessment.get("faculty_id") != faculty.uid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this assessment.")

    results = firebase_service.query_docs(
        COLLECTIONS["student_results"],
        filters=[("assessment_id", payload.assessment_id)],
    )
    concept_rows = [r for r in results if r.get("concept") == payload.concept]
    if not concept_rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No assessment records found for concept '{payload.concept}'.",
        )

    concept_metric = analyze_concepts(concept_rows)[0]
    patterns = detect_recurring_errors(concept_rows, min_incorrect_count=1)
    questions = [
        q
        for q in firebase_service.query_docs(
            COLLECTIONS["questions"],
            filters=[("assessment_id", payload.assessment_id)],
        )
        if q.get("concept") == payload.concept
    ]

    try:
        ai_output = gemini_service.analyze_misconception(
            concept=payload.concept,
            total_attempts=concept_metric.total_attempts,
            correct_attempts=concept_metric.correct_attempts,
            incorrect_attempts=concept_metric.incorrect_attempts,
            accuracy=concept_metric.accuracy,
            recurring_errors=[p.model_dump() for p in patterns[:6]],
            questions=questions,
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini misconception analysis failed: {exc}",
        ) from exc

    insight_id = f"{payload.assessment_id}_{_SAFE_ID_RE.sub('_', payload.concept)}"
    record = InsightRecord(
        insight_id=insight_id,
        assessment_id=payload.assessment_id,
        concept=payload.concept,
        total_attempts=concept_metric.total_attempts,
        correct_attempts=concept_metric.correct_attempts,
        incorrect_attempts=concept_metric.incorrect_attempts,
        accuracy=concept_metric.accuracy,
        created_at=datetime.now(timezone.utc).isoformat(),
        **ai_output.model_dump(),
    )
    firebase_service.set_doc(COLLECTIONS["ai_insights"], insight_id, record.model_dump(), merge=False)
    return record


@router.get("/insights/{assessment_id}", response_model=list[InsightRecord])
def list_assessment_insights(
    assessment_id: str,
    faculty: UserProfileResponse = Depends(require_faculty),
) -> list[InsightRecord]:
    """Return stored Gemini insights for a faculty assessment."""
    assessment = firebase_service.get_doc(COLLECTIONS["assessments"], assessment_id)
    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    if assessment.get("faculty_id") != faculty.uid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    docs = firebase_service.query_docs(
        COLLECTIONS["ai_insights"],
        filters=[("assessment_id", assessment_id)],
    )
    items = [InsightRecord(**doc) for doc in docs]
    items.sort(key=lambda item: item.accuracy)
    return items


@router.post("/explain", response_model=ConceptExplanationOutput)
def explain_concept(
    payload: ConceptExplainRequest,
    user: UserProfileResponse = Depends(require_authenticated),
) -> ConceptExplanationOutput:
    """Generate a structured Gemini concept explanation tailored to the student's mistakes."""
    target_student_id = user.student_id if user.role == "student" else payload.student_id
    mistakes: list[dict] = []
    if target_student_id:
        rows = firebase_service.query_docs(
            COLLECTIONS["student_results"],
            filters=[("student_id", target_student_id)],
        )
        mistakes = [
            {
                "question": r["question"],
                "submitted_answer": r["submitted_answer"],
                "correct_answer": r["correct_answer"],
            }
            for r in rows
            if r.get("concept") == payload.concept and not r.get("is_correct")
        ]

    try:
        return gemini_service.explain_concept(
            concept=payload.concept,
            student_mistakes=mistakes[:5],
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini concept explanation failed: {exc}",
        ) from exc
