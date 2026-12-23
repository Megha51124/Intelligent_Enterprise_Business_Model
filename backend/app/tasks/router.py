"""Routes for tasks. Owner: Liza."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from supabase import Client

from app.core.auth import (
    CurrentUser,
    get_current_user,
    require_roles,
)
from app.core.database import get_db
from app.tasks.repository import TaskRepository
from app.tasks.schemas import (
    TaskCreate,
    TaskUpdate,
    TaskResponse,
    TaskStatus,
    TaskPriority,
)
from app.tasks.service import TaskService


router = APIRouter(
    prefix="/tasks",
    tags=["tasks"],
)


def get_task_service(
    db: Annotated[Client, Depends(get_db)],
) -> TaskService:
    return TaskService(TaskRepository(db))


Service = Annotated[
    TaskService,
    Depends(get_task_service),
]

Viewer = Annotated[
    CurrentUser,
    Depends(get_current_user),
]

Editor = Annotated[
    CurrentUser,
    Depends(require_roles("admin", "manager")),
]

Admin = Annotated[
    CurrentUser,
    Depends(require_roles("admin")),
]


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    payload: TaskCreate,
    user: Editor,
    service: Service,
):
    return service.create(user, payload)


@router.get(
    "",
    response_model=list[TaskResponse],
)
def list_tasks(
    user: Viewer,
    service: Service,
    project_id: UUID | None = None,
    assigned_to: UUID | None = None,
    task_status: Annotated[
        TaskStatus | None,
        Query(alias="status"),
    ] = None,
    priority: TaskPriority | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return service.list_all(
        user=user,
        project_id=project_id,
        assigned_to=assigned_to,
        status=task_status,
        priority=priority,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
)
def get_task(
    task_id: UUID,
    user: Viewer,
    service: Service,
):
    return service.get(user, task_id)


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
)
def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    user: Viewer,
    service: Service,
):
    return service.update(user, task_id, payload)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_task(
    task_id: UUID,
    user: Admin,
    service: Service,
):
    service.delete(user, task_id)