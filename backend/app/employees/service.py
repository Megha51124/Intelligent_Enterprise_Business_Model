
"""Business logic for employee profile management."""

from contextlib import contextmanager
from uuid import UUID

import httpx
from supabase import Client, PostgrestAPIError

from app.core.auth import CurrentUser

from app.core.errors import (
    AppError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)

from app.employees import repository

from app.employees.schemas import (
    EmployeeUpdate,
    EmployeeResponse,
)


@contextmanager
def handle_database_errors():

    try:
        yield

    except PostgrestAPIError as error:

        if error.code == "42501":
            raise ForbiddenError(
                "You do not have permission "
                "to perform this action"
            ) from None

        if error.code == "23503":
            raise NotFoundError(
                "Department does not exist "
                "in this organisation"
            ) from None

        if error.code == "23514":
            raise AppError(
                "Invalid employee information"
            ) from None

        raise

    except httpx.RequestError:
        raise ServiceUnavailableError(
            "Cannot reach the database service"
        ) from None


def get_employees(
    db: Client,
    user: CurrentUser
) -> list[EmployeeResponse]:

    with handle_database_errors():

        employees = repository.list_employees(
            db,
            user.organization_id,
        )

    return [
        EmployeeResponse.model_validate(employee)
        for employee in employees
    ]


def get_employee(
    db: Client,
    user: CurrentUser,
    employee_id: UUID
) -> EmployeeResponse:

    with handle_database_errors():

        employee = repository.get_employee(
            db=db,
            organization_id=user.organization_id,
            employee_id=employee_id,
        )

    if employee is None:
        raise NotFoundError("Employee not found")

    return EmployeeResponse.model_validate(employee)


def change_employee(
    db: Client,
    user: CurrentUser,
    employee_id: UUID,
    payload: EmployeeUpdate
) -> EmployeeResponse:

    if user.role != "admin":
        raise ForbiddenError(
            "Administrator access required"
        )

    changes = payload.model_dump(
        exclude_unset=True,
        mode="json",
    )

    with handle_database_errors():

        employee = repository.update_employee(
            db=db,
            organization_id=user.organization_id,
            employee_id=employee_id,
            changes=changes,
        )

    if employee is None:
        raise NotFoundError("Employee not found")

    return EmployeeResponse.model_validate(employee)
