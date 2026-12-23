from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.practice.schemas import DepartmentCreate, DepartmentRead
from app.practice.store import DepartmentStore

router = APIRouter(prefix="/practice/departments", tags=["practice"])


def get_store(request: Request) -> DepartmentStore:
    """Dependency: hand each route the application's store."""
    return request.app.state.department_store


Store = Annotated[DepartmentStore, Depends(get_store)]


@router.post("", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
def create_department(payload: DepartmentCreate, store: Store) -> DepartmentRead:
    return store.create(payload.name)


@router.get("", response_model=list[DepartmentRead])
def list_departments(
    store: Store, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[DepartmentRead]:
    return store.list(limit)


@router.get("/{department_id}", response_model=DepartmentRead)
def get_department(department_id: int, store: Store) -> DepartmentRead:
    return store.get(department_id)
