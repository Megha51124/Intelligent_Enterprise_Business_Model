from fastapi import FastAPI

from app.ai import router as ai
from app.api import health
from app.auth import router as auth
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.departments import router as departments
from app.documents import router as documents
from app.employees import router as employees
from app.ml import router as ml
from app.organizations import router as organizations
from app.practice import router as practice
from app.practice.store import DepartmentStore
from app.projects import router as projects
from app.rag import router as rag
from app.tasks import router as tasks

# Register feature routers once; add their endpoints inside each feature.
FEATURES = (auth, organizations, employees, departments, documents, rag, ai, projects, tasks, ml)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory: build a fresh app from the given settings."""
    settings = settings or get_settings()
    hide_docs = settings.is_production

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=None if hide_docs else "/docs",
        redoc_url=None,
        openapi_url=None if hide_docs else "/openapi.json",
    )
    app.state.settings = settings
    register_error_handlers(app)

    app.include_router(health.router, prefix=settings.api_v1_prefix)
    for feature in FEATURES:
        app.include_router(feature.router, prefix=settings.api_v1_prefix)

    # Learning-only routes. They have no authentication, so never ship them.
    if not settings.is_production:
        app.state.department_store = DepartmentStore()
        app.include_router(practice.router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
