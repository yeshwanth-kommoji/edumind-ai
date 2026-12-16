"""Authentication, registration, and role verification endpoints."""

from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from backend.config import get_settings
from backend.schemas.student import (
    ClientAuthConfigResponse,
    DevLoginRequest,
    RegisterRequest,
    SessionResponse,
    UserProfileResponse,
)
from backend.services.firebase_service import firebase_service
from backend.utils.security import (
    create_dev_token,
    get_current_user,
    get_token_claims,
    require_faculty,
    require_student,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _dashboard_for_role(role: str) -> str:
    return "/faculty/dashboard.html" if role == "faculty" else "/student/dashboard.html"


@router.get("/client-config", response_model=ClientAuthConfigResponse)
def get_client_auth_config() -> ClientAuthConfigResponse:
    """Return safe public Firebase Web configuration and runtime auth mode flags."""
    settings = get_settings()
    return ClientAuthConfigResponse(
        firebase_configured=settings.firebase_web_configured and settings.firebase_admin_configured,
        dev_auth_enabled=settings.dev_auth_enabled,
        firebase_config={
            "apiKey": settings.firebase_web_api_key,
            "authDomain": settings.firebase_auth_domain,
            "projectId": settings.firebase_project_id,
            "storageBucket": settings.firebase_storage_bucket,
            "messagingSenderId": settings.firebase_messaging_sender_id,
            "appId": settings.firebase_app_id,
        }
        if settings.firebase_web_configured
        else {},
    )


@router.post("/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def register_profile(
    payload: RegisterRequest,
    claims: dict[str, Any] = Depends(get_token_claims),
) -> SessionResponse:
    """Create or retrieve the authenticated user's profile with role assignment."""
    uid = claims.get("uid") or claims.get("sub")
    email = claims.get("email") or ""
    if not uid or not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authenticated token must include uid and email.",
        )

    try:
        profile_dict = firebase_service.upsert_user_profile(
            uid=uid,
            name=payload.name,
            email=email,
            role=payload.role,
            student_id=payload.student_id,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    profile = UserProfileResponse(**profile_dict)
    auth_mode = "dev" if claims.get("auth_mode") == "dev" else "firebase"
    return SessionResponse(
        user=profile,
        auth_mode=auth_mode,
        redirect_to=_dashboard_for_role(profile.role),
    )


@router.post("/session", response_model=SessionResponse)
def create_session(
    claims: dict[str, Any] = Depends(get_token_claims),
    user: UserProfileResponse = Depends(get_current_user),
) -> SessionResponse:
    """Verify ID token, resolve role from Firestore, and return dashboard route."""
    auth_mode = "dev" if claims.get("auth_mode") == "dev" else "firebase"
    return SessionResponse(
        user=user,
        auth_mode=auth_mode,
        redirect_to=_dashboard_for_role(user.role),
    )


@router.get("/me", response_model=UserProfileResponse)
def get_me(user: UserProfileResponse = Depends(get_current_user)) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    return user


@router.get("/faculty-check")
def verify_faculty_access(user: UserProfileResponse = Depends(require_faculty)) -> dict[str, Any]:
    """Protected endpoint confirming faculty role authorization."""
    return {"authorized": True, "role": user.role, "uid": user.uid}


@router.get("/student-check")
def verify_student_access(user: UserProfileResponse = Depends(require_student)) -> dict[str, Any]:
    """Protected endpoint confirming student role authorization."""
    return {"authorized": True, "role": user.role, "uid": user.uid, "student_id": user.student_id}


@router.post("/dev-login")
def dev_login(payload: DevLoginRequest) -> dict[str, Any]:
    """Issue a local dev token strictly when EDUMIND_DEV_AUTH=true and Firebase is unconfigured."""
    settings = get_settings()
    if not settings.dev_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Local dev login is disabled. Configure Firebase Authentication.",
        )

    normalized_email = payload.email.strip().lower()
    uid = "dev-" + hashlib.sha256(f"{payload.role}:{normalized_email}".encode("utf-8")).hexdigest()[:16]
    profile_dict = firebase_service.upsert_user_profile(
        uid=uid,
        name=payload.name,
        email=normalized_email,
        role=payload.role,
        student_id=payload.student_id,
    )
    token = create_dev_token(
        uid=uid,
        email=normalized_email,
        name=profile_dict["name"],
        role=profile_dict["role"],
    )
    return {
        "token": token,
        "auth_mode": "dev",
        "user": profile_dict,
        "redirect_to": _dashboard_for_role(profile_dict["role"]),
    }
