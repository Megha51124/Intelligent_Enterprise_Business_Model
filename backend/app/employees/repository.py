
"""Database operations for employee profile management."""

from uuid import UUID

from supabase import Client


EMPLOYEE_COLUMNS = (
    "id, organization_id, user_id, department_id, "
    "full_name, is_active, created_at"
)


def list_employees(
    db: Client,
    organization_id: UUID
) -> list[dict]:

    response = (
        db.table("employees")
        .select(EMPLOYEE_COLUMNS)
        .eq("organization_id", str(organization_id))
        .order("full_name")
        .execute()
    )

    return response.data


def get_employee(
    db: Client,
    organization_id: UUID,
    employee_id: UUID
) -> dict | None:

    response = (
        db.table("employees")
        .select(EMPLOYEE_COLUMNS)
        .eq("organization_id", str(organization_id))
        .eq("id", str(employee_id))
        .limit(1)
        .execute()
    )

    return response.data[0] if response.data else None


def update_employee(
    db: Client,
    organization_id: UUID,
    employee_id: UUID,
    changes: dict
) -> dict | None:

    response = (
        db.table("employees")
        .update(changes)
        .eq("organization_id", str(organization_id))
        .eq("id", str(employee_id))
        .execute()
    )

    return response.data[0] if response.data else None
