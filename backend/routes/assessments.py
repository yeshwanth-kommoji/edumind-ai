"""Assessment CSV upload, validation, storage, and faculty history endpoints."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import re
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from backend.config import ROOT_DIR

from backend.analytics.concept_analysis import (
    analyze_concepts,
    analyze_students,
    calculate_accuracy,
    classify_mastery,
    compute_overall_accuracy,
)
from backend.schemas.assessment import AssessmentSummary
from backend.schemas.student import UserProfileResponse
from backend.services.csv_service import CsvValidationError, parse_assessment_csv
from backend.services.firebase_service import COLLECTIONS, firebase_service
from backend.services.storage_service import storage_service
from backend.utils.security import require_faculty

router = APIRouter(prefix="/api/assessments", tags=["Assessments"])

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")


def _slug_key(text: str) -> str:
    return _SAFE_ID_RE.sub("_", text.strip())


@router.post("/upload", response_model=AssessmentSummary, status_code=status.HTTP_201_CREATED)
async def upload_assessment(
    file: UploadFile = File(...),
    title: str = Form("DBMS Assessment"),
    class_id: str = Form("DBMS-101"),
    assessment_id: Optional[str] = Form(default=None),
    faculty: UserProfileResponse = Depends(require_faculty),
) -> AssessmentSummary:
    """Upload, validate, store, and process an assessment CSV file."""
    filename = file.filename or "assessment.csv"
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are accepted.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="CSV file exceeds 10 MB limit.",
        )

    try:
        parsed = parse_assessment_csv(raw_bytes, override_assessment_id=assessment_id)
    except CsvValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    rows = parsed["rows"]
    questions = parsed["questions"]
    resolved_assessment_id = rows[0].assessment_id

    try:
        file_path, storage_backend = storage_service.upload_assessment_csv(
            faculty_uid=faculty.uid,
            assessment_id=resolved_assessment_id,
            filename=filename,
            file_bytes=raw_bytes,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    concept_metrics = analyze_concepts(rows)
    student_metrics = analyze_students(rows)
    overall_accuracy = compute_overall_accuracy(rows)
    weak_count = sum(1 for item in concept_metrics if item.mastery_level == "Weak")
    now_iso = datetime.now(timezone.utc).isoformat()

    # Ensure class document exists for this faculty
    firebase_service.set_doc(
        COLLECTIONS["classes"],
        class_id.strip() or "DBMS-101",
        {
            "class_id": class_id.strip() or "DBMS-101",
            "faculty_id": faculty.uid,
            "class_name": class_id.strip() or "DBMS-101",
        },
        merge=True,
    )

    summary = AssessmentSummary(
        assessment_id=resolved_assessment_id,
        faculty_id=faculty.uid,
        class_id=class_id.strip() or "DBMS-101",
        title=title.strip() or resolved_assessment_id,
        file_path=file_path,
        storage_backend=storage_backend,
        total_rows=len(rows),
        total_students=len(student_metrics),
        total_questions=len(questions),
        overall_accuracy=overall_accuracy,
        weak_concept_count=weak_count,
        mismatched_is_correct_count=parsed["mismatched_is_correct_count"],
        created_at=now_iso,
    )
    firebase_service.set_doc(
        COLLECTIONS["assessments"],
        resolved_assessment_id,
        summary.model_dump(),
        merge=False,
    )

    # Persist question bank
    question_docs = [
        (f"{resolved_assessment_id}_{_slug_key(q['question_id'])}", q)
        for q in questions
    ]
    firebase_service.batch_set_docs(COLLECTIONS["questions"], question_docs)

    # Persist student results
    result_docs = []
    student_concept_stats: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "correct": 0}
    )
    for row in rows:
        doc_id = f"{resolved_assessment_id}_{_slug_key(row.student_id)}_{_slug_key(row.question_id)}"
        result_docs.append(
            (
                doc_id,
                {
                    "result_id": doc_id,
                    "student_id": row.student_id,
                    "question_id": row.question_id,
                    "concept": row.concept,
                    "question": row.question,
                    "submitted_answer": row.submitted_answer,
                    "correct_answer": row.correct_answer,
                    "is_correct": row.is_correct,
                    "uploaded_is_correct": row.uploaded_is_correct,
                    "assessment_id": resolved_assessment_id,
                },
            )
        )
        bucket = student_concept_stats[(row.student_id, row.concept)]
        bucket["total"] += 1
        if row.is_correct:
            bucket["correct"] += 1

    firebase_service.batch_set_docs(COLLECTIONS["student_results"], result_docs)

    # Persist per-student concept_gaps and baseline progress
    gap_docs = []
    progress_docs = []
    for (student_id, concept), stats in student_concept_stats.items():
        acc = calculate_accuracy(stats["correct"], stats["total"])
        mastery = classify_mastery(acc)
        gap_id = f"{resolved_assessment_id}_{_slug_key(student_id)}_{_slug_key(concept)}"
        gap_docs.append(
            (
                gap_id,
                {
                    "gap_id": gap_id,
                    "student_id": student_id,
                    "concept": concept,
                    "accuracy": acc,
                    "total_attempts": stats["total"],
                    "correct_attempts": stats["correct"],
                    "mastery_level": mastery,
                    "assessment_id": resolved_assessment_id,
                },
            )
        )

        prog_id = f"{_slug_key(student_id)}_{_slug_key(concept)}"
        existing_prog = firebase_service.get_doc(COLLECTIONS["progress"], prog_id)
        latest_acc = existing_prog["latest_accuracy"] if existing_prog else acc
        practice_attempts = existing_prog.get("practice_attempts", 0) if existing_prog else 0
        progress_docs.append(
            (
                prog_id,
                {
                    "progress_id": prog_id,
                    "student_id": student_id,
                    "concept": concept,
                    "baseline_accuracy": acc,
                    "latest_accuracy": latest_acc if practice_attempts > 0 else acc,
                    "practice_attempts": practice_attempts,
                    "updated_at": now_iso,
                },
            )
        )

    firebase_service.batch_set_docs(COLLECTIONS["concept_gaps"], gap_docs)
    firebase_service.batch_set_docs(COLLECTIONS["progress"], progress_docs)

    return summary


@router.get("", response_model=list[AssessmentSummary])
def list_assessments(faculty: UserProfileResponse = Depends(require_faculty)) -> list[AssessmentSummary]:
    """Retrieve assessment upload history for the authenticated faculty user."""
    docs = firebase_service.query_docs(
        COLLECTIONS["assessments"],
        filters=[("faculty_id", faculty.uid)],
    )
    items = [AssessmentSummary(**doc) for doc in docs]
    items.sort(key=lambda item: item.created_at, reverse=True)
    return items


@router.get("/sample-csv")
def download_sample_csv(faculty: UserProfileResponse = Depends(require_faculty)) -> FileResponse:
    """Download the synthetic DBMS sample assessment CSV for demonstration."""
    sample_path = ROOT_DIR / "sample_data" / "dbms_assessment.csv"
    if not sample_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sample CSV not found.")
    return FileResponse(sample_path, media_type="text/csv", filename="dbms_assessment.csv")


@router.get("/{assessment_id}", response_model=AssessmentSummary)
def get_assessment(
    assessment_id: str,
    faculty: UserProfileResponse = Depends(require_faculty),
) -> AssessmentSummary:
    """Retrieve a single assessment owned by the authenticated faculty user."""
    doc = firebase_service.get_doc(COLLECTIONS["assessments"], assessment_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    if doc.get("faculty_id") != faculty.uid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this assessment.")
    return AssessmentSummary(**doc)


@router.get("/{assessment_id}/students")
def get_assessment_students(
    assessment_id: str,
    faculty: UserProfileResponse = Depends(require_faculty),
) -> list[dict[str, Any]]:
    """Retrieve individual student performance and progress for an assessment."""
    assessment = get_assessment(assessment_id, faculty)
    results = firebase_service.query_docs(
        COLLECTIONS["student_results"],
        filters=[("assessment_id", assessment.assessment_id)],
    )
    students = analyze_students(results)
    enriched: list[dict[str, Any]] = []
    for stu in students:
        prog_docs = firebase_service.query_docs(
            COLLECTIONS["progress"],
            filters=[("student_id", stu.student_id)],
        )
        enriched.append(
            {
                **stu.model_dump(),
                "progress": prog_docs,
            }
        )
    return enriched
