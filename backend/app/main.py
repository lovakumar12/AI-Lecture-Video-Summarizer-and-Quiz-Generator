from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    analytics_routes,
    auth_routes,
    quiz_routes,
    settings_routes,
    study_routes,
    summary_routes,
    transcript_routes,
    video_routes,
)
from app.config import get_settings
from app.database.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.ensure_storage_dirs()
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AI Lecture Intelligence API",
        version="1.0.0",
        description="Multi-provider zero-cost AI Lecture Video Summarizer & Quiz Generator API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_routes.router)
    app.include_router(settings_routes.router)
    app.include_router(video_routes.router)
    app.include_router(transcript_routes.router)
    app.include_router(summary_routes.router)
    app.include_router(quiz_routes.router)
    app.include_router(study_routes.router)
    app.include_router(analytics_routes.router)

    @app.get("/api/health")
    def health_check():
        return {"status": "ok", "app": settings.APP_NAME, "free_only_default": settings.DEFAULT_FREE_ONLY_MODE}

    return app


app = create_app()
