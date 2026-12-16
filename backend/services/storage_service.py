"""Firebase Storage service for uploaded assessment CSV files."""

from __future__ import annotations

from pathlib import Path
import re

from firebase_admin import storage as firebase_storage

from backend.config import ROOT_DIR, get_settings
from backend.services.firebase_service import firebase_service

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_DEV_UPLOADS_DIR = ROOT_DIR / ".dev_data" / "uploads"


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name or "assessment.csv"
    return _SAFE_NAME_RE.sub("_", base)


class StorageService:
    """Uploads CSV assessment files to Firebase Storage (or local dev directory when unconfigured)."""

    def upload_assessment_csv(
        self,
        faculty_uid: str,
        assessment_id: str,
        filename: str,
        file_bytes: bytes,
    ) -> tuple[str, str]:
        """Store CSV bytes and return (file_path, storage_backend)."""
        safe_name = _sanitize_filename(filename)
        blob_path = f"assessments/{faculty_uid}/{assessment_id}_{safe_name}"
        settings = get_settings()

        if firebase_service.is_ready and settings.firebase_storage_bucket:
            bucket = firebase_storage.bucket(settings.firebase_storage_bucket)
            blob = bucket.blob(blob_path)
            blob.upload_from_string(file_bytes, content_type="text/csv")
            return f"gs://{settings.firebase_storage_bucket}/{blob_path}", "firebase_storage"

        if settings.dev_auth_enabled:
            target = _DEV_UPLOADS_DIR / faculty_uid / f"{assessment_id}_{safe_name}"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file_bytes)
            return str(target.relative_to(ROOT_DIR)).replace("\\", "/"), "local_dev"

        raise RuntimeError(
            "Firebase Storage is not configured. Set FIREBASE_STORAGE_BUCKET and credentials."
        )


storage_service = StorageService()
