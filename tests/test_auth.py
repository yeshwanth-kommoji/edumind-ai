"""Phase 1 tests for authentication, Firebase ID token verification, and RBAC."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from backend.config import Settings, get_settings
from backend.main import app
from backend.services.firebase_service import firebase_service, reset_dev_store


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    """Clear in-memory dev store and cached settings between tests."""
    reset_dev_store()
    get_settings.cache_clear()
    yield
    reset_dev_store()
    get_settings.cache_clear()


def test_health_and_frontend_routes():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["phase"] == "complete"

    for path in [
        "/",
        "/login.html",
        "/faculty/dashboard.html",
        "/faculty/upload.html",
        "/faculty/analytics.html",
        "/faculty/learning-gaps.html",
        "/faculty/error-analysis.html",
        "/faculty/ai-insights.html",
        "/student/dashboard.html",
        "/student/learning-gaps.html",
        "/student/learn.html",
        "/student/practice.html",
        "/student/mistakes.html",
        "/student/progress.html",
    ]:
        page = client.get(path)
        assert page.status_code == 200, f"Failed serving {path}"


def test_unauthenticated_requests_rejected():
    client = TestClient(app)
    for endpoint in ["/api/auth/me", "/api/auth/faculty-check", "/api/auth/student-check"]:
        res = client.get(endpoint)
        assert res.status_code == 401


def test_firebase_token_registration_and_rbac(monkeypatch):
    """Simulate real Firebase ID token verification and Firestore profile lookup."""
    prod_settings = Settings(environment="production", dev_auth_flag=False)
    monkeypatch.setattr("backend.config.get_settings", lambda: prod_settings)
    monkeypatch.setattr("backend.routes.auth.get_settings", lambda: prod_settings)
    monkeypatch.setattr("backend.utils.security.get_settings", lambda: prod_settings)
    monkeypatch.setattr("backend.services.firebase_service.get_settings", lambda: prod_settings)

    in_memory_firestore: dict[str, dict] = {}

    def fake_verify(id_token: str) -> dict:
        if id_token == "valid-faculty-token":
            return {"uid": "fac-uid-1", "email": "prof@edumind.edu"}
        if id_token == "valid-student-token":
            return {"uid": "stu-uid-1", "email": "student@edumind.edu"}
        raise ValueError("Bad token")

    def fake_get_profile(uid: str):
        return in_memory_firestore.get(uid)

    def fake_upsert(uid: str, name: str, email: str, role: str, student_id=None):
        existing = in_memory_firestore.get(uid)
        effective_role = existing["role"] if existing else role
        profile = {
            "uid": uid,
            "name": name,
            "email": email,
            "role": effective_role,
            "student_id": student_id if effective_role == "student" else None,
            "created_at": "2026-12-16T00:00:00Z",
        }
        in_memory_firestore[uid] = profile
        return profile

    monkeypatch.setattr(firebase_service, "verify_firebase_token", fake_verify)
    monkeypatch.setattr(firebase_service, "get_user_profile", fake_get_profile)
    monkeypatch.setattr(firebase_service, "upsert_user_profile", fake_upsert)

    client = TestClient(app)

    # First-time login without Firestore profile returns 404
    res = client.post("/api/auth/session", headers={"Authorization": "Bearer valid-faculty-token"})
    assert res.status_code == 404

    # Faculty registration
    reg_fac = client.post(
        "/api/auth/register",
        headers={"Authorization": "Bearer valid-faculty-token"},
        json={"name": "Prof. Ananya Rao", "role": "faculty"},
    )
    assert reg_fac.status_code == 201
    assert reg_fac.json()["redirect_to"] == "/faculty/dashboard.html"

    # Student registration
    reg_stu = client.post(
        "/api/auth/register",
        headers={"Authorization": "Bearer valid-student-token"},
        json={"name": "Aarav Sharma", "role": "student", "student_id": "S001"},
    )
    assert reg_stu.status_code == 201
    assert reg_stu.json()["redirect_to"] == "/student/dashboard.html"
    assert reg_stu.json()["user"]["student_id"] == "S001"

    # RBAC checks: faculty allowed on faculty-check, forbidden on student-check
    assert (
        client.get(
            "/api/auth/faculty-check",
            headers={"Authorization": "Bearer valid-faculty-token"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/auth/student-check",
            headers={"Authorization": "Bearer valid-faculty-token"},
        ).status_code
        == 403
    )

    # RBAC checks: student allowed on student-check, forbidden on faculty-check
    assert (
        client.get(
            "/api/auth/student-check",
            headers={"Authorization": "Bearer valid-student-token"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/auth/faculty-check",
            headers={"Authorization": "Bearer valid-student-token"},
        ).status_code
        == 403
    )

    # Invalid Firebase token rejected
    assert (
        client.post(
            "/api/auth/session",
            headers={"Authorization": "Bearer forged-token"},
        ).status_code
        == 401
    )


def test_dev_login_disabled_when_flag_false_or_production(monkeypatch):
    prod_settings = Settings(environment="production", dev_auth_flag=True)
    monkeypatch.setattr("backend.routes.auth.get_settings", lambda: prod_settings)
    client = TestClient(app)
    res = client.post(
        "/api/auth/dev-login",
        json={"name": "Demo", "email": "demo@edumind.demo", "role": "faculty"},
    )
    assert res.status_code == 403

    off_settings = Settings(environment="development", dev_auth_flag=False)
    monkeypatch.setattr("backend.routes.auth.get_settings", lambda: off_settings)
    res2 = client.post(
        "/api/auth/dev-login",
        json={"name": "Demo", "email": "demo@edumind.demo", "role": "faculty"},
    )
    assert res2.status_code == 403


def test_dev_login_flow_when_enabled(monkeypatch):
    dev_settings = Settings(environment="development", dev_auth_flag=True)
    monkeypatch.setattr("backend.config.get_settings", lambda: dev_settings)
    monkeypatch.setattr("backend.routes.auth.get_settings", lambda: dev_settings)
    monkeypatch.setattr("backend.utils.security.get_settings", lambda: dev_settings)
    monkeypatch.setattr("backend.services.firebase_service.get_settings", lambda: dev_settings)

    client = TestClient(app)
    fac_res = client.post(
        "/api/auth/dev-login",
        json={"name": "Prof. Ananya Rao", "email": "ananya@edumind.demo", "role": "faculty"},
    )
    assert fac_res.status_code == 200
    fac_data = fac_res.json()
    assert fac_data["redirect_to"] == "/faculty/dashboard.html"

    stu_res = client.post(
        "/api/auth/dev-login",
        json={
            "name": "Aarav Sharma",
            "email": "aarav@edumind.demo",
            "role": "student",
            "student_id": "S001",
        },
    )
    assert stu_res.status_code == 200
    stu_data = stu_res.json()
    assert stu_data["redirect_to"] == "/student/dashboard.html"

    assert (
        client.get(
            "/api/auth/faculty-check",
            headers={"Authorization": f"Bearer {fac_data['token']}"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/auth/student-check",
            headers={"Authorization": f"Bearer {fac_data['token']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/auth/student-check",
            headers={"Authorization": f"Bearer {stu_data['token']}"},
        ).status_code
        == 200
    )
