
"""Business logic for department management."""

from contextlib import contextmanager
from uuid import UUID

import httpx
from supabase import Client, PostgrestAPIError

from app.core.auth import CurrentUser

from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)

from app.departments import repository

from app.departments.schemas import (
    DepartmentCreate,
    DepartmentUpdate,
    DepartmentResponse,
)


def require_admin(user: CurrentUser) -> None:

    if user.role != "admin":
        raise ForbiddenError(
            "Administrator access required"
        )


@contextmanager
def handle_database_errors():

    try:
        yield

    except PostgrestAPIError as error:

        if error.code == "23505":
            raise ConflictError(
                "A department with this name already exists"
            ) from None

        if error.code == "23503":
            raise ConflictError(
                "Department cannot be deleted because "
                "other records reference it"
            ) from None

        if error.code == "42501":
            raise ForbiddenError(
                "You do not have permission "
                "to perform this action"
            ) from None

        if error.code == "23514":
            raise AppError(
                "Invalid department information"
            ) from None

        raise

    except httpx.RequestError:
        raise ServiceUnavailableError(
            "Cannot reach the database service"
        ) from None


def create_department(
    db: Client,
    user: CurrentUser,
    payload: DepartmentCreate
) -> DepartmentResponse:

    require_admin(user)

    with handle_database_errors():

        department = repository.create_department(
            db=db,
            organization_id=user.organization_id,
            name=payload.name,
        )

    if department is None:
        raise ServiceUnavailableError(
            "Department creation could not be confirmed"
        )

    return DepartmentResponse.model_validate(department)


def get_departments(
    db: Client,
    user: CurrentUser
) -> list[DepartmentResponse]:

    with handle_database_errors():

        departments = repository.list_departments(
            db,
            user.organization_id
        )

    return [
        DepartmentResponse.model_validate(department)
        for department in departments
    ]


def change_department(
    db: Client,
    user: CurrentUser,
    department_id: UUID,
    payload: DepartmentUpdate
) -> DepartmentResponse:

    require_admin(user)

    with handle_database_errors():

        department = repository.update_department(
            db=db,
            organization_id=user.organization_id,
            department_id=department_id,
            name=payload.name,
        )

    if department is None:
        raise NotFoundError("Department not found")

    return DepartmentResponse.model_validate(department)


def remove_department(
    db: Client,
    user: CurrentUser,
    department_id: UUID
) -> None:

    require_admin(user)

    with handle_database_errors():

        deleted = repository.delete_department(
            db=db,
            organization_id=user.organization_id,
            department_id=department_id,
        )

    if not deleted:
        raise NotFoundError("Department not found")
