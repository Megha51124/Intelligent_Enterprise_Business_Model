
"""Business logic for organisation membership."""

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

from app.organizations import repository

from app.organizations.schemas import (
    MemberCreate,
    MemberCreated,
    MemberResponse,
    MemberRoleUpdate,
    MemberRoleUpdated,
    MemberStatusUpdate,
    MemberStatusUpdated,
)


def require_admin(user: CurrentUser) -> None:
    """Ensure that only administrators manage memberships."""

    if user.role != "admin":
        raise ForbiddenError(
            "Administrator access required"
        )


@contextmanager
def handle_database_errors():
    """Convert database errors into application errors."""

    try:
        yield

    except PostgrestAPIError as error:

        if error.code == "23505":
            raise ConflictError(
                "User already belongs to an organisation"
            ) from None

        if error.code == "23503":
            raise NotFoundError(
                "Referenced user or record does not exist"
            ) from None

        if error.code == "42501":
            raise ForbiddenError(
                "You do not have permission"
                " to perform this action"
            ) from None

        if error.code == "P0002":
            raise NotFoundError(
                "Member not found or cannot be modified"
            ) from None

        if error.code in ("22023", "23514"):
            raise AppError(
                "Invalid membership information"
            ) from None

        # Unexpected database errors must not be treated
        # as successful operations.
        raise

    except httpx.RequestError:
        raise ServiceUnavailableError(
            "Cannot reach the database service"
        ) from None


def get_members(
    db: Client,
    user: CurrentUser
) -> list[MemberResponse]:
    """Return complete member profiles for the organisation."""

    require_admin(user)

    with handle_database_errors():

        memberships = repository.list_memberships(
            db,
            user.organization_id
        )

        employees = repository.list_employee_profiles(
            db,
            user.organization_id
        )

    # Build a lookup dictionary using the shared user ID.
    employee_lookup = {
        str(employee["user_id"]): employee
        for employee in employees
        if employee["user_id"] is not None
    }

    result = []

    for membership in memberships:

        employee = employee_lookup.get(
            str(membership["user_id"])
        )

        if employee is None:
            raise ServiceUnavailableError(
                "Organisation membership data is inconsistent"
            )

        result.append(
            MemberResponse(
                user_id=membership["user_id"],
                organization_id=membership["organization_id"],
                employee_id=employee["id"],
                full_name=employee["full_name"],
                role=membership["role"],
                is_active=employee["is_active"],
                department_id=employee["department_id"],
            )
        )

    return result


def create_member(
    db: Client,
    user: CurrentUser,
    payload: MemberCreate
) -> MemberCreated:
    """Add a registered user to the organisation."""

    require_admin(user)

    with handle_database_errors():

        employee_id = repository.add_member(
            db=db,
            user_id=payload.user_id,
            full_name=payload.full_name,
            role=payload.role,
        )

    return MemberCreated(
        user_id=payload.user_id,
        employee_id=employee_id,
        role=payload.role,
    )


def change_member_role(
    db: Client,
    user: CurrentUser,
    user_id: UUID,
    payload: MemberRoleUpdate
) -> MemberRoleUpdated:
    """Change the role of an existing non-admin member."""

    require_admin(user)

    with handle_database_errors():

        updated_user_id = repository.update_member_role(
            db,
            user_id,
            payload.role
        )

    return MemberRoleUpdated(
        user_id=updated_user_id,
        role=payload.role,
    )


def change_member_status(
    db: Client,
    user: CurrentUser,
    user_id: UUID,
    payload: MemberStatusUpdate
) -> MemberStatusUpdated:
    """Activate or deactivate an existing member."""

    require_admin(user)

    with handle_database_errors():

        employee_id = repository.set_member_active(
            db,
            user_id,
            payload.is_active
        )

    return MemberStatusUpdated(
        employee_id=employee_id,
        is_active=payload.is_active,
    )
