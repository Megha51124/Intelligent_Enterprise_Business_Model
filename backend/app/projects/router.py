"""Routes for projects. Owner: Liza."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from supabase import Client

from app.core.auth import CurrentUser, get_current_user, require_roles
from app.core.database import get_db
from app.projects.repository import ProjectRepository
from app.projects.schemas import ProjectCreate, ProjectResponse, ProjectStatus, ProjectUpdate
from app.projects.service import ProjectService

from app.projects.statistics import (
    ProjectStatisticsService,
    ProjectStatisticsResponse,
)
from app.tasks.repository import TaskRepository

router = APIRouter(prefix="/projects", tags=["projects"])


def get_project_service(db: Annotated[Client, Depends(get_db)]) -> ProjectService:
    return ProjectService(ProjectRepository(db))


Service = Annotated[ProjectService, Depends(get_project_service)]
Viewer = Annotated[CurrentUser, Depends(get_current_user)]
Editor = Annotated[CurrentUser, Depends(require_roles("admin", "manager"))]
Admin = Annotated[CurrentUser, Depends(require_roles("admin"))]


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, user: Editor, service: Service):
    return service.create(user.organization_id, payload)


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    user: Viewer,
    service: Service,
    project_status: Annotated[ProjectStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return service.list_all(user.organization_id, project_status, limit, offset)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: UUID, user: Viewer, service: Service):
    return service.get(user.organization_id, project_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(project_id: UUID, payload: ProjectUpdate, user: Editor, service: Service):
    return service.update(user.organization_id, project_id, payload)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: UUID, user: Admin, service: Service):
    service.delete(user.organization_id, project_id)


def get_statistics_service(
    db: Annotated[Client, Depends(get_db)],
) -> ProjectStatisticsService:

    return ProjectStatisticsService(
        projects=ProjectRepository(db),
        tasks=TaskRepository(db),
    )


StatisticsService = Annotated[
    ProjectStatisticsService,
    Depends(get_statistics_service),
]


@router.get(
    "/{project_id}/statistics",
    response_model=ProjectStatisticsResponse,
)
def get_project_statistics(
    project_id: UUID,
    user: Viewer,
    service: StatisticsService,
):

    return service.get_statistics(
        user.organization_id,
        project_id,
    )