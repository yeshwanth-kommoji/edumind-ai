"""Student progress tracking and improvement comparison endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from backend.analytics.progress_analysis import build_progress_item
from backend.schemas.student import UserProfileResponse
from backend.services.firebase_service import COLLECTIONS, firebase_service
from backend.utils.security import require_student

router = APIRouter(prefix="/api/student", tags=["Progress"])


@router.get("/progress")
def get_student_progress(student: UserProfileResponse = Depends(require_student)) -> dict[str, Any]:
    """Compare baseline assessment performance with latest practice results per concept."""
    if not student.student_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account does not have a synthetic Student ID assigned (e.g., S001).",
        )

    prog_docs = firebase_service.query_docs(
        COLLECTIONS["progress"],
        filters=[("student_id", student.student_id)],
    )
    attempts = firebase_service.query_docs(
        COLLECTIONS["quiz_attempts"],
        filters=[("student_id", student.student_id)],
    )
    attempts.sort(key=lambda a: a.get("submitted_at", ""), reverse=True)

    items = [
        build_progress_item(
            concept=doc["concept"],
            baseline_accuracy=float(doc["baseline_accuracy"]),
            latest_accuracy=float(doc["latest_accuracy"]),
            practice_attempts=int(doc.get("practice_attempts", 0)),
            updated_at=doc.get("updated_at"),
        ).model_dump()
        for doc in prog_docs
    ]
    items.sort(key=lambda item: (-item["improvement_delta"], item["latest_accuracy"]))

    avg_baseline = (
        round(sum(i["baseline_accuracy"] for i in items) / len(items), 2) if items else None
    )
    avg_latest = (
        round(sum(i["latest_accuracy"] for i in items) / len(items), 2) if items else None
    )

    return {
        "student_id": student.student_id,
        "average_baseline": avg_baseline,
        "average_latest": avg_latest,
        "concepts": items,
        "concepts_needing_practice": [i for i in items if i["needs_further_practice"]],
        "attempts": attempts,
    }
