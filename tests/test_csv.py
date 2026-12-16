"""Tests for CSV validation, server-side answer verification, and upload API."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from backend.config import Settings, get_settings
from backend.main import app
from backend.services.csv_service import CsvValidationError, parse_assessment_csv
from backend.services.firebase_service import reset_dev_store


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


def test_parse_csv_verifies_correctness_server_side():
    csv_text = (
        "student_id,question_id,concept,question,submitted_answer,correct_answer,is_correct,assessment_id\n"
        "S001,Q001,SQL Joins,Which JOIN returns matching rows?,LEFT JOIN,INNER JOIN,true,DBMS01\n"
        "S002,Q001,SQL Joins,Which JOIN returns matching rows?,inner join,INNER JOIN,false,DBMS01\n"
    ).encode("utf-8")

    parsed = parse_assessment_csv(csv_text)
    rows = parsed["rows"]
    assert len(rows) == 2
    assert rows[0].is_correct is False  # uploaded 'true' overridden server-side
    assert rows[1].is_correct is True   # uploaded 'false' overridden server-side (case-insensitive match)
    assert parsed["mismatched_is_correct_count"] == 2


def test_parse_csv_rejects_missing_columns():
    bad_csv = b"student_id,question_id,concept\nS001,Q001,SQL Joins\n"
    with pytest.raises(CsvValidationError, match="Missing required CSV columns"):
        parse_assessment_csv(bad_csv)


def test_sample_dbms_csv_upload_and_history():
    client = TestClient(app)
    fac = client.post(
        "/api/auth/dev-login",
        json={"name": "Prof. Rao", "email": "rao@edumind.demo", "role": "faculty"},
    ).json()
    headers = {"Authorization": f"Bearer {fac['token']}"}

    sample_path = Path(__file__).resolve().parent.parent / "sample_data" / "dbms_assessment.csv"
    with sample_path.open("rb") as f:
        res = client.post(
            "/api/assessments/upload",
            headers=headers,
            files={"file": ("dbms_assessment.csv", f, "text/csv")},
            data={"title": "DBMS Mid-Term", "class_id": "DBMS-101"},
        )
    assert res.status_code == 201
    summary = res.json()
    assert summary["assessment_id"] == "DBMS01"
    assert summary["total_students"] == 25
    assert summary["total_questions"] == 12
    assert summary["total_rows"] == 300
    assert summary["weak_concept_count"] >= 2

    hist = client.get("/api/assessments", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 1
