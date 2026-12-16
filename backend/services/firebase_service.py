"""Firebase Admin initialization, ID token verification, and Firestore data access."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional

import firebase_admin
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials, firestore

from backend.config import ROOT_DIR, get_settings

COLLECTIONS = {
    "users": "users",
    "classes": "classes",
    "assessments": "assessments",
    "questions": "questions",
    "student_results": "student_results",
    "concept_gaps": "concept_gaps",
    "ai_insights": "ai_insights",
    "practice_quizzes": "practice_quizzes",
    "quiz_attempts": "quiz_attempts",
    "progress": "progress",
}

_DEV_STORE_PATH = ROOT_DIR / ".dev_data" / "firestore_dev.json"


def _empty_dev_store() -> dict[str, dict[str, Any]]:
    return {name: {} for name in COLLECTIONS.values()}


_DEV_STORE: dict[str, dict[str, Any]] = _empty_dev_store()


def _load_dev_store_if_needed() -> None:
    if _DEV_STORE_PATH.exists():
        try:
            loaded = json.loads(_DEV_STORE_PATH.read_text(encoding="utf-8"))
            for key in COLLECTIONS.values():
                _DEV_STORE[key] = loaded.get(key, {})
        except Exception:
            pass


def _persist_dev_store() -> None:
    _DEV_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _DEV_STORE_PATH.write_text(json.dumps(_DEV_STORE, indent=2), encoding="utf-8")


def reset_dev_store(remove_file: bool = False) -> None:
    """Clear in-memory dev store (used in tests)."""
    for key in COLLECTIONS.values():
        _DEV_STORE[key] = {}
    if remove_file and _DEV_STORE_PATH.exists():
        _DEV_STORE_PATH.unlink()


class FirebaseService:
    """Wrapper around Firebase Admin Auth and Cloud Firestore."""

    def __init__(self) -> None:
        self._app: Optional[firebase_admin.App] = None
        self._db: Optional[Any] = None
        _load_dev_store_if_needed()

    def _ensure_initialized(self) -> bool:
        if self._app is not None:
            return True

        settings = get_settings()
        if not settings.firebase_admin_configured:
            return False

        if firebase_admin._apps:
            self._app = firebase_admin.get_app()
            self._db = firestore.client(app=self._app)
            return True

        cred = None
        if settings.firebase_credentials_json:
            cert_dict = json.loads(settings.firebase_credentials_json)
            cred = credentials.Certificate(cert_dict)
        elif settings.firebase_credentials_path:
            cred = credentials.Certificate(settings.firebase_credentials_path)

        options: dict[str, str] = {}
        if settings.firebase_project_id:
            options["projectId"] = settings.firebase_project_id
        if settings.firebase_storage_bucket:
            options["storageBucket"] = settings.firebase_storage_bucket

        if cred is not None:
            self._app = firebase_admin.initialize_app(cred, options or None)
        else:
            self._app = firebase_admin.initialize_app(options=options or None)

        self._db = firestore.client(app=self._app)
        return True

    @property
    def is_ready(self) -> bool:
        return self._ensure_initialized()

    def verify_firebase_token(self, id_token: str) -> dict[str, Any]:
        if not self._ensure_initialized():
            raise RuntimeError("Firebase Admin SDK is not configured.")
        return firebase_auth.verify_id_token(id_token)

    def _require_backend_mode(self) -> str:
        if self._ensure_initialized() and self._db is not None:
            return "firestore"
        if get_settings().dev_auth_enabled:
            return "dev"
        raise RuntimeError("Firebase Admin SDK is not configured.")

    def get_doc(self, collection: str, doc_id: str) -> Optional[dict[str, Any]]:
        mode = self._require_backend_mode()
        if mode == "firestore":
            snap = self._db.collection(collection).document(doc_id).get()
            return snap.to_dict() if snap.exists else None
        return _DEV_STORE[collection].get(doc_id)

    def set_doc(self, collection: str, doc_id: str, data: dict[str, Any], merge: bool = True) -> None:
        mode = self._require_backend_mode()
        if mode == "firestore":
            self._db.collection(collection).document(doc_id).set(data, merge=merge)
            return
        if merge and doc_id in _DEV_STORE[collection]:
            _DEV_STORE[collection][doc_id].update(data)
        else:
            _DEV_STORE[collection][doc_id] = dict(data)
        _persist_dev_store()

    def batch_set_docs(self, collection: str, items: list[tuple[str, dict[str, Any]]]) -> None:
        mode = self._require_backend_mode()
        if mode == "firestore":
            # Firestore batch limit is 500 writes
            for i in range(0, len(items), 450):
                batch = self._db.batch()
                for doc_id, data in items[i : i + 450]:
                    ref = self._db.collection(collection).document(doc_id)
                    batch.set(ref, data)
                batch.commit()
            return

        for doc_id, data in items:
            _DEV_STORE[collection][doc_id] = dict(data)
        _persist_dev_store()

    def query_docs(
        self,
        collection: str,
        filters: list[tuple[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        mode = self._require_backend_mode()
        filters = filters or []
        if mode == "firestore":
            ref: Any = self._db.collection(collection)
            for field, value in filters:
                ref = ref.where(field, "==", value)
            return [snap.to_dict() for snap in ref.stream()]

        results = []
        for doc in _DEV_STORE[collection].values():
            if all(doc.get(field) == value for field, value in filters):
                results.append(dict(doc))
        return results

    def get_user_profile(self, uid: str) -> Optional[dict[str, Any]]:
        return self.get_doc(COLLECTIONS["users"], uid)

    def upsert_user_profile(
        self,
        uid: str,
        name: str,
        email: str,
        role: str,
        student_id: Optional[str] = None,
    ) -> dict[str, Any]:
        existing = self.get_user_profile(uid)
        created_at = (
            existing.get("created_at")
            if existing and existing.get("created_at")
            else datetime.now(timezone.utc).isoformat()
        )
        effective_role = existing["role"] if existing and existing.get("role") else role
        resolved_student_id = (
            student_id.strip()
            if (effective_role == "student" and student_id)
            else (existing.get("student_id") if existing and effective_role == "student" else None)
        )

        profile = {
            "uid": uid,
            "name": name.strip(),
            "email": email.strip().lower(),
            "role": effective_role,
            "student_id": resolved_student_id,
            "created_at": created_at,
        }
        self.set_doc(COLLECTIONS["users"], uid, profile, merge=True)
        return profile


firebase_service = FirebaseService()
