
"""API routes for employee profile management."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from supabase import Client

from app.core.auth import (
    CurrentUser,
    get_current_user,
    require_roles,
)

from app.core.database import get_db

from app.employees import service

from app.employees.schemas import (
    EmployeeUpdate,
    EmployeeResponse,
)


router = APIRouter(
    prefix="/employees",
    tags=["employees"],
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


@router.get(
    "",
    response_model=list[EmployeeResponse]
)
def list_employees(
    user: AuthenticatedUser,
    db: Database
) -> list[EmployeeResponse]:

    """List employees in the authenticated organisation."""

    return service.get_employees(
        db=db,
        user=user,
    )


@router.get(
    "/{employee_id}",
    response_model=EmployeeResponse
)
def get_employee(
    employee_id: UUID,
    user: AuthenticatedUser,
    db: Database
) -> EmployeeResponse:

    """Retrieve an employee profile."""

    return service.get_employee(
        db=db,
        user=user,
        employee_id=employee_id,
    )


@router.patch(
    "/{employee_id}",
    response_model=EmployeeResponse
)
def update_employee(
    employee_id: UUID,
    payload: EmployeeUpdate,
    user: AdminUser,
    db: Database
) -> EmployeeResponse:

    """Update an employee profile or department assignment."""

    return service.change_employee(
        db=db,
        user=user,
        employee_id=employee_id,
        payload=payload,
    )
