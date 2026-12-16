"""Authentication and role-based authorization dependencies for FastAPI."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config import get_settings
from backend.schemas.student import UserProfileResponse, UserRole
from backend.services.firebase_service import firebase_service

bearer_scheme = HTTPBearer(auto_error=False)
_DEV_TOKEN_PREFIX = "edumind-dev."


def create_dev_token(uid: str, email: str, name: str, role: UserRole, ttl_seconds: int = 28800) -> str:
    """Create an HMAC-signed token strictly for local development verification."""
    settings = get_settings()
    if not settings.dev_auth_enabled:
        raise RuntimeError("Dev tokens are disabled.")

    payload = {
        "uid": uid,
        "email": email,
        "name": name,
        "role": role,
        "exp": int(time.time()) + ttl_seconds,
        "auth_mode": "dev",
    }
    encoded = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    sig = hmac.new(
        settings.dev_auth_secret.encode("utf-8"),
        encoded.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{_DEV_TOKEN_PREFIX}{encoded}.{sig}"


def verify_dev_token(token: str) -> dict[str, Any]:
    """Verify an HMAC-signed local dev token."""
    settings = get_settings()
    if not settings.dev_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Dev authentication is disabled.",
        )

    body = token[len(_DEV_TOKEN_PREFIX):]
    try:
        encoded, sig = body.split(".", 1)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed development token.",
        ) from exc

    expected_sig = hmac.new(
        settings.dev_auth_secret.encode("utf-8"),
        encoded.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid development token signature.",
        )

    try:
        payload = json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid development token payload.",
        ) from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Development token expired.",
        )
    return payload


def get_token_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """Extract and verify the Bearer ID token from the Authorization header."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials missing.",
        )

    token = credentials.credentials.strip()
    settings = get_settings()

    if token.startswith(_DEV_TOKEN_PREFIX):
        if not settings.dev_auth_enabled:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
            )
        return verify_dev_token(token)

    try:
        claims = firebase_service.verify_firebase_token(token)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Firebase ID token.",
        ) from exc

    claims["auth_mode"] = "firebase"
    return claims


def get_current_user(claims: dict[str, Any] = Depends(get_token_claims)) -> UserProfileResponse:
    """Resolve authenticated claims into a Firestore user profile."""
    uid = claims.get("uid") or claims.get("sub")
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user identifier.",
        )

    try:
        profile = firebase_service.get_user_profile(uid)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found. Complete role registration.",
        )

    return UserProfileResponse(**profile)


def require_role(*allowed_roles: UserRole) -> Callable[[UserProfileResponse], UserProfileResponse]:
    """Return a dependency enforcing that the authenticated user has one of allowed_roles."""

    def _role_guard(user: UserProfileResponse = Depends(get_current_user)) -> UserProfileResponse:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {', '.join(allowed_roles)}.",
            )
        return user

    return _role_guard


require_faculty = require_role("faculty")
require_student = require_role("student")
require_authenticated = require_role("faculty", "student")
