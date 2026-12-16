"""Tests for Gemini AI JSON validation, targeted quiz generation, grading, and progress tracking."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from backend.config import Settings, get_settings
from backend.main import app
from backend.schemas.quiz import (
    ConceptExplanationOutput,
    GeneratedQuizOutput,
    MisconceptionAnalysisOutput,
)
from backend.services.firebase_service import reset_dev_store
from backend.services.gemini_service import gemini_service


@pytest.fixture(autouse=True)
def dev_env(monkeypatch):
    reset_dev_store()
    dev_settings = Settings(environment="development", dev_auth_flag=True)
    for mod in [
        "backend.config.get_settings",
        "backend.routes.auth.get_settings",
        "backend.utils.security.get_settings",
        "backend.services.firebase_service.get_settings",
        "backend.services.storage_service.get_settings",
    ]:
        monkeypatch.setattr(mod, lambda: dev_settings)
    yield
    reset_dev_store()
    get_settings.cache_clear()


def test_ai_and_practice_flow_with_mocked_gemini(monkeypatch):
    client = TestClient(app)

    fac = client.post(
        "/api/auth/dev-login",
        json={"name": "Prof. Rao", "email": "rao@edumind.demo", "role": "faculty"},
    ).json()
    fac_headers = {"Authorization": f"Bearer {fac['token']}"}

    stu = client.post(
        "/api/auth/dev-login",
        json={"name": "Student 20", "email": "s020@edumind.demo", "role": "student", "student_id": "S020"},
    ).json()
    stu_headers = {"Authorization": f"Bearer {stu['token']}"}

    # Upload sample DBMS CSV
    sample_path = Path(__file__).resolve().parent.parent / "sample_data" / "dbms_assessment.csv"
    with sample_path.open("rb") as f:
        up = client.post(
            "/api/assessments/upload",
            headers=fac_headers,
            files={"file": ("dbms_assessment.csv", f, "text/csv")},
            data={"title": "DBMS Assessment 1", "class_id": "DBMS-101"},
        )
    assert up.status_code == 201

    # Verify student gaps and mistakes populated deterministically for S020
    gaps = client.get("/api/student/gaps", headers=stu_headers)
    assert gaps.status_code == 200
    assert any(c["concept"] == "SQL Joins" and c["mastery_level"] == "Weak" for c in gaps.json()["weak_concepts"])

    mistakes = client.get("/api/student/mistakes", headers=stu_headers)
    assert mistakes.status_code == 200
    assert mistakes.json()["total_mistakes"] > 0

    # Mock Gemini structured responses
    monkeypatch.setattr(
        gemini_service,
        "analyze_misconception",
        lambda **kwargs: MisconceptionAnalysisOutput(
            possible_misconception="Students may confuse INNER JOIN with LEFT JOIN.",
            supporting_evidence="Repeated selection of LEFT JOIN on Q001.",
            teaching_recommendation="Compare join outputs side-by-side on two small tables.",
            classroom_activity="Trace row matching on sticky-note tables.",
            follow_up_exercise="5-question SQL JOIN comparison drill.",
        ),
    )
    monkeypatch.setattr(
        gemini_service,
        "explain_concept",
        lambda **kwargs: ConceptExplanationOutput(
            concept="SQL Joins",
            simple_explanation="JOIN combines rows from two tables based on a related column.",
            step_by_step=["Identify matching key column", "Choose INNER vs LEFT JOIN"],
            practical_examples=["Joining Students and Enrollments on student_id"],
            solved_problems=[
                {
                    "problem": "Return students who have enrollments",
                    "solution_steps": ["Use INNER JOIN on student_id"],
                    "final_answer": "SELECT * FROM Students INNER JOIN Enrollments ON Students.id = Enrollments.student_id;",
                }
            ],
            common_mistakes=["Using LEFT JOIN when only matching records are required."],
        ),
    )
    monkeypatch.setattr(
        gemini_service,
        "generate_practice_quiz",
        lambda **kwargs: GeneratedQuizOutput(
            concept="SQL Joins",
            difficulty="beginner",
            questions=[
                {
                    "question": f"Join question {i}",
                    "options": ["INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "CROSS JOIN"],
                    "correct_answer": "INNER JOIN",
                    "explanation": "INNER JOIN returns only matching rows.",
                    "misconception_target": "Confusing INNER JOIN with LEFT JOIN",
                }
                for i in range(1, 6)
            ],
        ),
    )

    insight = client.post(
        "/api/ai/analyse",
        headers=fac_headers,
        json={"assessment_id": "DBMS01", "concept": "SQL Joins"},
    )
    assert insight.status_code == 200
    assert "INNER JOIN" in insight.json()["possible_misconception"]

    explain = client.post(
        "/api/ai/explain",
        headers=stu_headers,
        json={"concept": "SQL Joins"},
    )
    assert explain.status_code == 200
    assert explain.json()["concept"] == "SQL Joins"

    gen = client.post(
        "/api/practice/generate",
        headers=stu_headers,
        json={"concept": "SQL Joins", "num_questions": 5, "difficulty": "beginner"},
    )
    assert gen.status_code == 200
    quiz_data = gen.json()
    assert len(quiz_data["questions"]) == 5
    # Ensure correct_answer is NOT leaked before submission
    assert "correct_answer" not in quiz_data["questions"][0]

    submit = client.post(
        "/api/practice/submit",
        headers=stu_headers,
        json={
            "quiz_id": quiz_data["quiz_id"],
            "answers": [
                {"question_index": i, "selected_answer": "INNER JOIN" if i < 4 else "LEFT JOIN"}
                for i in range(5)
            ],
        },
    )
    assert submit.status_code == 200
    result = submit.json()
    assert result["score"] == 80.0
    assert result["baseline_accuracy"] == 0.0
    assert result["improvement_delta"] == 80.0

    prog = client.get("/api/student/progress", headers=stu_headers)
    assert prog.status_code == 200
    joins_prog = next(c for c in prog.json()["concepts"] if c["concept"] == "SQL Joins")
    assert joins_prog["latest_accuracy"] == 80.0
    assert joins_prog["improvement_delta"] == 80.0
