from __future__ import annotations

from fastapi import FastAPI

from emergency_agent.agent import EmergencyAgent

from fastapi.staticfiles import StaticFiles
from pathlib import Path

from .metadata import APP_DESCRIPTION, APP_TITLE, APP_VERSION, OPENAPI_TAGS
from .routers import (
    adaptation,
    assignments,
    environment,
    knowledge,
    learning,
    meta,
    patients,
    planning,
    reasoning,
    resources,
    search,
)


def create_app() -> FastAPI:
    application = FastAPI(
        title=APP_TITLE,
        description=APP_DESCRIPTION,
        version=APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        openapi_tags=OPENAPI_TAGS,
        contact={"name": "GL4 AI Project Team"},
    )
    application.state.agent = EmergencyAgent()
    application.include_router(meta.router)
    application.include_router(environment.router)
    application.include_router(knowledge.router)
    application.include_router(reasoning.router)
    application.include_router(learning.router)
    application.include_router(search.router)
    application.include_router(planning.router)
    application.include_router(adaptation.router)
    application.include_router(patients.router)
    application.include_router(resources.router)
    application.include_router(assignments.router)
    for frontend_dir in (
        Path(__file__).resolve().parents[3] / "frontend",  # repo/dev: src/emergency_agent/api/app.py
        Path.cwd() / "frontend",  # container/runtime: WORKDIR /app
    ):
        if frontend_dir.is_dir():
            application.mount("/ui", StaticFiles(directory=str(frontend_dir), html=True), name="ui")
            break
    return application

app = create_app()