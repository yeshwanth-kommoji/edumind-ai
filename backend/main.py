"""EduMind AI FastAPI entry point serving API routes and frontend static assets."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import FRONTEND_DIR, get_settings
from backend.routes.ai import router as ai_router
from backend.routes.analytics import router as analytics_router
from backend.routes.assessments import router as assessments_router
from backend.routes.auth import router as auth_router
from backend.routes.practice import router as practice_router
from backend.routes.progress import router as progress_router
from backend.services.firebase_service import firebase_service
from backend.services.gemini_service import gemini_service

app = FastAPI(
    title="EduMind AI",
    description="Smart Learning Gap Identification and Targeted Academic Support Platform",
    version="1.0.0",
)

app.include_router(auth_router)
app.include_router(assessments_router)
app.include_router(analytics_router)
app.include_router(ai_router)
app.include_router(practice_router)
app.include_router(progress_router)


@app.get("/api/health")
def health_check() -> dict[str, object]:
    """Service health and configuration readiness endpoint."""
    settings = get_settings()
    return {
        "status": "ok",
        "phase": "complete",
        "environment": settings.environment,
        "firebase_admin_ready": firebase_service.is_ready,
        "firebase_web_configured": settings.firebase_web_configured,
        "gemini_configured": gemini_service.is_configured,
        "dev_auth_enabled": settings.dev_auth_enabled,
    }


if FRONTEND_DIR.exists():
    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
