"""Authentication and user profile schemas."""

from typing import Literal, Optional
import re
from pydantic import BaseModel, Field, field_validator

UserRole = Literal["faculty", "student"]
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    """Payload to create or complete a user's Firestore profile after Firebase Auth."""

    name: str = Field(..., min_length=2, max_length=100)
    role: UserRole
    student_id: Optional[str] = Field(default=None, max_length=32)


class UserProfileResponse(BaseModel):
    """Public representation of a user profile stored in Firestore."""

    uid: str
    name: str
    email: str
    role: UserRole
    student_id: Optional[str] = None
    created_at: str


class SessionResponse(BaseModel):
    """Session verification payload returned to the frontend."""

    user: UserProfileResponse
    auth_mode: Literal["firebase", "dev"]
    redirect_to: str


class DevLoginRequest(BaseModel):
    """Local dev-only synthetic login payload (disabled unless EDUMIND_DEV_AUTH=true)."""

    email: str = Field(..., min_length=3, max_length=254)
    name: str = Field(..., min_length=2, max_length=100)
    role: UserRole
    student_id: Optional[str] = Field(default=None, max_length=32)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class ClientAuthConfigResponse(BaseModel):
    """Safe client-side Firebase configuration and auth mode flags."""

    firebase_configured: bool
    dev_auth_enabled: bool
    firebase_config: dict[str, str]
