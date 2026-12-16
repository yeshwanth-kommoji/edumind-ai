"""Deterministic student progress analysis comparing baseline and practice results."""

from __future__ import annotations

from datetime import datetime, timezone

from backend.analytics.concept_analysis import classify_mastery
from backend.schemas.quiz import ConceptProgressItem


def build_progress_item(
    concept: str,
    baseline_accuracy: float,
    latest_accuracy: float,
    practice_attempts: int,
    updated_at: str | None = None,
) -> ConceptProgressItem:
    """Compute improvement delta and mastery status for a student's concept."""
    delta = round(latest_accuracy - baseline_accuracy, 2)
    mastery = classify_mastery(latest_accuracy)
    return ConceptProgressItem(
        concept=concept,
        baseline_accuracy=round(baseline_accuracy, 2),
        latest_accuracy=round(latest_accuracy, 2),
        improvement_delta=delta,
        mastery_level=mastery,
        practice_attempts=practice_attempts,
        needs_further_practice=latest_accuracy < 70.0,
        updated_at=updated_at or datetime.now(timezone.utc).isoformat(),
    )
