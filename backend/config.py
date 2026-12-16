"""Application configuration for EduMind AI."""

from functools import lru_cache
from pathlib import Path
import os
from dotenv import load_dotenv
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"

load_dotenv(ROOT_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    """Typed environment settings loaded from environment variables."""

    environment: str = os.getenv("ENVIRONMENT", "development")
    port: int = int(os.getenv("PORT", "8000"))

    firebase_credentials_path: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    firebase_credentials_json: str = os.getenv("FIREBASE_CREDENTIALS_JSON", "")
    firebase_project_id: str = os.getenv("FIREBASE_PROJECT_ID", "")
    firebase_storage_bucket: str = os.getenv("FIREBASE_STORAGE_BUCKET", "")

    firebase_web_api_key: str = os.getenv("FIREBASE_WEB_API_KEY", "")
    firebase_auth_domain: str = os.getenv("FIREBASE_AUTH_DOMAIN", "")
    firebase_messaging_sender_id: str = os.getenv("FIREBASE_MESSAGING_SENDER_ID", "")
    firebase_app_id: str = os.getenv("FIREBASE_APP_ID", "")

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    dev_auth_flag: bool = _parse_bool(os.getenv("EDUMIND_DEV_AUTH"), default=False)
    dev_auth_secret: str = os.getenv(
        "EDUMIND_DEV_SECRET", "edumind-local-dev-secret-do-not-use-in-prod"
    )

    @property
    def firebase_web_configured(self) -> bool:
        return bool(
            self.firebase_web_api_key
            and self.firebase_auth_domain
            and self.firebase_project_id
            and self.firebase_app_id
        )

    @property
    def firebase_admin_configured(self) -> bool:
        if self.firebase_credentials_json:
            return True
        if self.firebase_credentials_path and Path(self.firebase_credentials_path).exists():
            return True
        if os.getenv("FIREBASE_AUTH_EMULATOR_HOST") and self.firebase_project_id:
            return True
        if os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
            return True
        return False

    @property
    def dev_auth_enabled(self) -> bool:
        return (
            self.environment.lower() == "development"
            and self.dev_auth_flag
            and not self.firebase_admin_configured
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
