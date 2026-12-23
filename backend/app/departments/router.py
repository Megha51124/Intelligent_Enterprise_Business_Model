
"""API routes for department management."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from supabase import Client

from app.core.auth import (
    CurrentUser,
    get_current_user,
    require_roles,
)

from app.core.database import get_db

from app.departments import service

from app.departments.schemas import (
    DepartmentCreate,
    DepartmentUpdate,
    DepartmentResponse,
)


router = APIRouter(
    prefix="/departments",
    tags=["departments"]
)


AuthenticatedUser = Annotated[
    CurrentUser,
    Depends(get_current_user)
]

AdminUser = Annotated[
    CurrentUser,
    Depends(require_roles("admin"))
]

Database = Annotated[
    Client,
    Depends(get_db)
]


@router.post(
    "",
    response_model=DepartmentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_department(
    payload: DepartmentCreate,
    user: AdminUser,
    db: Database
) -> DepartmentResponse:

    """Create a department."""

    return service.create_department(
        db=db,
        user=user,
        payload=payload,
    )


@router.get(
    "",
    response_model=list[DepartmentResponse]
)
def get_departments(
    user: AuthenticatedUser,
    db: Database
) -> list[DepartmentResponse]:

    """List departments in the user's organisation."""

    return service.get_departments(
        db=db,
        user=user,
    )


@router.patch(
    "/{department_id}",
    response_model=DepartmentResponse
)
def update_department(
    department_id: UUID,
    payload: DepartmentUpdate,
    user: AdminUser,
    db: Database
) -> DepartmentResponse:

    """Rename an existing department."""

    return service.change_department(
        db=db,
        user=user,
        department_id=department_id,
        payload=payload,
    )


@router.delete(
    "/{department_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response
)
def delete_department(
    department_id: UUID,
    user: AdminUser,
    db: Database
) -> Response:

    """Delete a department if no records reference it."""

    service.remove_department(
        db=db,
        user=user,
        department_id=department_id,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
