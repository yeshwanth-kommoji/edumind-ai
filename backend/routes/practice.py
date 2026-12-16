"""Student learning gaps, mistakes, and Gemini-powered practice quiz endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from backend.analytics.concept_analysis import calculate_accuracy, classify_mastery
from backend.schemas.quiz import (
    MistakeRecord,
    PracticeGenerateRequest,
    PracticeSubmitRequest,
    PracticeSubmitResponse,
    QuestionFeedback,
)
from backend.schemas.student import UserProfileResponse
from backend.services.firebase_service import COLLECTIONS, firebase_service
from backend.services.gemini_service import GeminiConfigurationError, gemini_service
from backend.utils.security import require_student
from backend.utils.validators import verify_answer_correctness

router = APIRouter(tags=["Student Practice"])
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")


def _require_student_id(user: UserProfileResponse) -> str:
    if not user.student_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account does not have a synthetic Student ID assigned (e.g., S001).",
        )
    return user.student_id


@router.get("/api/student/gaps")
def get_student_gaps(student: UserProfileResponse = Depends(require_student)) -> dict[str, Any]:
    """Retrieve individual student concept gaps and strong/weak breakdown."""
    student_id = _require_student_id(student)
    gap_docs = firebase_service.query_docs(
        COLLECTIONS["concept_gaps"],
        filters=[("student_id", student_id)],
    )
    progress_docs = firebase_service.query_docs(
        COLLECTIONS["progress"],
        filters=[("student_id", student_id)],
    )
    attempts = firebase_service.query_docs(
        COLLECTIONS["quiz_attempts"],
        filters=[("student_id", student_id)],
    )

    # Deduplicate by concept keeping latest assessment record
    latest_by_concept: dict[str, dict[str, Any]] = {}
    for g in gap_docs:
        latest_by_concept[g["concept"]] = g

    concepts = sorted(latest_by_concept.values(), key=lambda x: (x["accuracy"], x["concept"]))
    weak_concepts = [c for c in concepts if c["mastery_level"] == "Weak"]
    needs_improvement = [c for c in concepts if c["mastery_level"] == "Needs Improvement"]
    strong_concepts = [c for c in concepts if c["mastery_level"] == "Strong"]

    overall_accuracy = (
        round(sum(c["accuracy"] for c in concepts) / len(concepts), 2) if concepts else None
    )

    attempts.sort(key=lambda a: a.get("submitted_at", ""), reverse=True)
    return {
        "student_id": student_id,
        "overall_accuracy": overall_accuracy,
        "concepts": concepts,
        "weak_concepts": weak_concepts,
        "needs_improvement_concepts": needs_improvement,
        "strong_concepts": strong_concepts,
        "progress_count": len(progress_docs),
        "recent_attempts": attempts[:5],
    }


@router.get("/api/student/mistakes")
def get_student_mistakes(student: UserProfileResponse = Depends(require_student)) -> dict[str, Any]:
    """Retrieve stored incorrect answers and recurring individual mistakes."""
    student_id = _require_student_id(student)
    mistakes: list[MistakeRecord] = []

    assessment_rows = firebase_service.query_docs(
        COLLECTIONS["student_results"],
        filters=[("student_id", student_id)],
    )
    for row in assessment_rows:
        if not row.get("is_correct"):
            mistakes.append(
                MistakeRecord(
                    source="assessment",
                    assessment_or_quiz_id=row["assessment_id"],
                    concept=row["concept"],
                    question=row["question"],
                    submitted_answer=row["submitted_answer"],
                    correct_answer=row["correct_answer"],
                    timestamp=row.get("assessment_id", ""),
                )
            )

    attempts = firebase_service.query_docs(
        COLLECTIONS["quiz_attempts"],
        filters=[("student_id", student_id)],
    )
    for attempt in attempts:
        for fb in attempt.get("feedback", []):
            if not fb.get("is_correct"):
                mistakes.append(
                    MistakeRecord(
                        source="practice",
                        assessment_or_quiz_id=attempt["quiz_id"],
                        concept=attempt["concept"],
                        question=fb["question"],
                        submitted_answer=fb["selected_answer"],
                        correct_answer=fb["correct_answer"],
                        timestamp=attempt.get("submitted_at", ""),
                    )
                )

    concept_counts: dict[str, int] = {}
    for m in mistakes:
        concept_counts[m.concept] = concept_counts.get(m.concept, 0) + 1

    recurring_concepts = sorted(
        [{"concept": k, "mistake_count": v} for k, v in concept_counts.items()],
        key=lambda item: -item["mistake_count"],
    )
    return {
        "student_id": student_id,
        "total_mistakes": len(mistakes),
        "recurring_concepts": recurring_concepts,
        "mistakes": [m.model_dump() for m in mistakes],
    }


@router.post("/api/practice/generate")
def generate_practice_quiz(
    payload: PracticeGenerateRequest,
    student: UserProfileResponse = Depends(require_student),
) -> dict[str, Any]:
    """Generate 5-10 targeted practice questions using Gemini and persist quiz without leaking answers."""
    student_id = _require_student_id(student)
    rows = firebase_service.query_docs(
        COLLECTIONS["student_results"],
        filters=[("student_id", student_id)],
    )
    student_mistakes = [
        {
            "question": r["question"],
            "submitted_answer": r["submitted_answer"],
            "correct_answer": r["correct_answer"],
        }
        for r in rows
        if r.get("concept") == payload.concept and not r.get("is_correct")
    ]

    try:
        generated = gemini_service.generate_practice_quiz(
            concept=payload.concept,
            num_questions=payload.num_questions,
            difficulty=payload.difficulty,
            student_mistakes=student_mistakes[:6],
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini quiz generation failed: {exc}",
        ) from exc

    quiz_id = f"quiz_{uuid.uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()
    quiz_doc = {
        "quiz_id": quiz_id,
        "student_id": student_id,
        "student_uid": student.uid,
        "concept": generated.concept,
        "difficulty": generated.difficulty,
        "questions": [q.model_dump() for q in generated.questions],
        "created_at": created_at,
    }
    firebase_service.set_doc(COLLECTIONS["practice_quizzes"], quiz_id, quiz_doc, merge=False)

    # Return questions to the student without exposing correct_answer before submission
    public_questions = [
        {
            "question_index": idx,
            "question": q.question,
            "options": q.options,
        }
        for idx, q in enumerate(generated.questions)
    ]
    return {
        "quiz_id": quiz_id,
        "concept": generated.concept,
        "difficulty": generated.difficulty,
        "questions": public_questions,
        "created_at": created_at,
    }


@router.post("/api/practice/submit", response_model=PracticeSubmitResponse)
def submit_practice_quiz(
    payload: PracticeSubmitRequest,
    student: UserProfileResponse = Depends(require_student),
) -> PracticeSubmitResponse:
    """Evaluate quiz answers server-side, store attempt, and update student progress."""
    student_id = _require_student_id(student)
    quiz = firebase_service.get_doc(COLLECTIONS["practice_quizzes"], payload.quiz_id)
    if not quiz:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Practice quiz not found.")
    if quiz.get("student_id") != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this quiz.")

    questions = quiz["questions"]
    answer_map = {a.question_index: a.selected_answer for a in payload.answers}

    feedback_items: list[QuestionFeedback] = []
    correct_count = 0
    for idx, q in enumerate(questions):
        selected = answer_map.get(idx, "")
        is_correct = bool(selected) and verify_answer_correctness(selected, q["correct_answer"])
        if is_correct:
            correct_count += 1
        coaching = (
            None
            if is_correct
            else f"Watch out for: {q.get('misconception_target', 'review the core definition')}."
        )
        feedback_items.append(
            QuestionFeedback(
                question_index=idx,
                question=q["question"],
                selected_answer=selected or "(No answer selected)",
                correct_answer=q["correct_answer"],
                is_correct=is_correct,
                explanation=q["explanation"],
                ai_coaching_tip=coaching,
            )
        )

    score = calculate_accuracy(correct_count, len(questions))
    submitted_at = datetime.now(timezone.utc).isoformat()
    attempt_id = f"attempt_{uuid.uuid4().hex[:12]}"

    attempt_doc = {
        "attempt_id": attempt_id,
        "student_id": student_id,
        "student_uid": student.uid,
        "quiz_id": payload.quiz_id,
        "concept": quiz["concept"],
        "answers": [a.model_dump() for a in payload.answers],
        "feedback": [fb.model_dump() for fb in feedback_items],
        "score": score,
        "correct_count": correct_count,
        "total_questions": len(questions),
        "submitted_at": submitted_at,
    }
    firebase_service.set_doc(COLLECTIONS["quiz_attempts"], attempt_id, attempt_doc, merge=False)

    # Update concept progress
    prog_id = f"{_SAFE_ID_RE.sub('_', student_id)}_{_SAFE_ID_RE.sub('_', quiz['concept'])}"
    existing_prog = firebase_service.get_doc(COLLECTIONS["progress"], prog_id)
    baseline = existing_prog["baseline_accuracy"] if existing_prog else None
    prev_attempts = existing_prog.get("practice_attempts", 0) if existing_prog else 0

    firebase_service.set_doc(
        COLLECTIONS["progress"],
        prog_id,
        {
            "progress_id": prog_id,
            "student_id": student_id,
            "concept": quiz["concept"],
            "baseline_accuracy": baseline if baseline is not None else score,
            "latest_accuracy": score,
            "practice_attempts": prev_attempts + 1,
            "updated_at": submitted_at,
        },
        merge=True,
    )

    # Also update concept_gaps latest mastery for the student so dashboards reflect improvement
    gap_docs = firebase_service.query_docs(
        COLLECTIONS["concept_gaps"],
        filters=[("student_id", student_id)],
    )
    for g in gap_docs:
        if g.get("concept") == quiz["concept"]:
            firebase_service.set_doc(
                COLLECTIONS["concept_gaps"],
                g["gap_id"],
                {"accuracy": score, "mastery_level": classify_mastery(score)},
                merge=True,
            )

    delta = round(score - baseline, 2) if baseline is not None else None
    return PracticeSubmitResponse(
        attempt_id=attempt_id,
        quiz_id=payload.quiz_id,
        concept=quiz["concept"],
        total_questions=len(questions),
        correct_count=correct_count,
        score=score,
        feedback=feedback_items,
        baseline_accuracy=baseline,
        latest_accuracy=score,
        improvement_delta=delta,
    )
