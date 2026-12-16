"""Deterministic CSV parsing, validation, and question bank extraction."""

from __future__ import annotations

import csv
import io
from typing import Any

from backend.schemas.assessment import AssessmentRow
from backend.utils.validators import (
    REQUIRED_CSV_COLUMNS,
    parse_bool_strict,
    verify_answer_correctness,
)


class CsvValidationError(ValueError):
    """Raised when uploaded CSV fails format or content validation."""


def parse_assessment_csv(
    file_bytes: bytes,
    override_assessment_id: str | None = None,
) -> dict[str, Any]:
    """Validate and parse an uploaded assessment CSV into verified rows and question bank entries."""
    try:
        decoded = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CsvValidationError("CSV file must be UTF-8 encoded.") from exc

    if not decoded.strip():
        raise CsvValidationError("Uploaded CSV file is empty.")

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise CsvValidationError("CSV header row is missing.")

    cleaned_headers = [h.strip() for h in reader.fieldnames if h is not None]
    missing_cols = [col for col in REQUIRED_CSV_COLUMNS if col not in cleaned_headers]
    if missing_cols:
        raise CsvValidationError(
            f"Missing required CSV columns: {', '.join(missing_cols)}."
        )

    rows: list[AssessmentRow] = []
    question_bank: dict[str, dict[str, Any]] = {}
    mismatched_is_correct = 0

    for line_num, raw_row in enumerate(reader, start=2):
        cleaned_row = {
            (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
        }
        # Skip completely blank trailing lines
        if not any(cleaned_row.values()):
            continue

        for col in REQUIRED_CSV_COLUMNS:
            if not cleaned_row.get(col):
                raise CsvValidationError(f"Row {line_num}: '{col}' cannot be empty.")

        try:
            uploaded_flag = parse_bool_strict(cleaned_row["is_correct"])
        except ValueError as exc:
            raise CsvValidationError(f"Row {line_num}: {exc}") from exc

        verified_correct = verify_answer_correctness(
            cleaned_row["submitted_answer"],
            cleaned_row["correct_answer"],
        )
        if verified_correct != uploaded_flag:
            mismatched_is_correct += 1

        assessment_id = override_assessment_id.strip() if override_assessment_id else cleaned_row["assessment_id"]
        row_obj = AssessmentRow(
            student_id=cleaned_row["student_id"],
            question_id=cleaned_row["question_id"],
            concept=cleaned_row["concept"],
            question=cleaned_row["question"],
            submitted_answer=cleaned_row["submitted_answer"],
            correct_answer=cleaned_row["correct_answer"],
            uploaded_is_correct=uploaded_flag,
            is_correct=verified_correct,
            assessment_id=assessment_id,
        )
        rows.append(row_obj)

        q_entry = question_bank.setdefault(
            row_obj.question_id,
            {
                "question_id": row_obj.question_id,
                "assessment_id": assessment_id,
                "concept": row_obj.concept,
                "question_text": row_obj.question,
                "options": set(),
                "correct_answer": row_obj.correct_answer,
            },
        )
        q_entry["options"].add(row_obj.correct_answer)
        q_entry["options"].add(row_obj.submitted_answer)

    if not rows:
        raise CsvValidationError("CSV contains no valid assessment rows.")

    formatted_questions = [
        {
            "question_id": q["question_id"],
            "assessment_id": q["assessment_id"],
            "concept": q["concept"],
            "question_text": q["question_text"],
            "options": sorted(q["options"]),
            "correct_answer": q["correct_answer"],
        }
        for q in question_bank.values()
    ]

    return {
        "rows": rows,
        "questions": formatted_questions,
        "mismatched_is_correct_count": mismatched_is_correct,
    }
