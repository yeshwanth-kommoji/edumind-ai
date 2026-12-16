"""Input and Gemini structured output validators."""

from __future__ import annotations

import json
import re
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

REQUIRED_CSV_COLUMNS = (
    "student_id",
    "question_id",
    "concept",
    "question",
    "submitted_answer",
    "correct_answer",
    "is_correct",
    "assessment_id",
)

TModel = TypeVar("TModel", bound=BaseModel)


def parse_bool_strict(raw_value: str) -> bool:
    """Parse boolean strings from CSV columns strictly."""
    cleaned = str(raw_value).strip().lower()
    if cleaned in {"true", "1", "yes"}:
        return True
    if cleaned in {"false", "0", "no"}:
        return False
    raise ValueError(f"Invalid boolean value '{raw_value}' in is_correct column.")


def normalize_answer(answer: str) -> str:
    """Normalize answers for deterministic server-side grading."""
    return re.sub(r"\s+", " ", answer.strip()).casefold()


def verify_answer_correctness(submitted_answer: str, correct_answer: str) -> bool:
    """Deterministically verify correctness on the backend."""
    return normalize_answer(submitted_answer) == normalize_answer(correct_answer)


def validate_gemini_json(raw_text: str, schema_cls: Type[TModel]) -> TModel:
    """Strip optional code fences, parse JSON, and validate against a Pydantic schema."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini returned invalid JSON: {exc}") from exc

    try:
        return schema_cls.model_validate(parsed)
    except ValidationError as exc:
        raise ValueError(f"Gemini JSON failed schema validation: {exc}") from exc
