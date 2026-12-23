
"""Database operations for department management."""

from uuid import UUID

from supabase import Client


def create_department(
    db: Client,
    organization_id: UUID,
    name: str
) -> dict | None:

    response = (
        db.table("departments")
        .insert({
            "organization_id": str(organization_id),
            "name": name,
        })
        .execute()
    )

    return response.data[0] if response.data else None


def list_departments(
    db: Client,
    organization_id: UUID
) -> list[dict]:

    response = (
        db.table("departments")
        .select("id, organization_id, name, created_at")
        .eq("organization_id", str(organization_id))
        .order("name")
        .execute()
    )

    return response.data


def update_department(
    db: Client,
    organization_id: UUID,
    department_id: UUID,
    name: str
) -> dict | None:

    response = (
        db.table("departments")
        .update({"name": name})
        .eq("id", str(department_id))
        .eq("organization_id", str(organization_id))
        .execute()
    )

    return response.data[0] if response.data else None


def delete_department(
    db: Client,
    organization_id: UUID,
    department_id: UUID
) -> bool:

    response = (
        db.table("departments")
        .delete()
        .eq("id", str(department_id))
        .eq("organization_id", str(organization_id))
        .execute()
    )

    return bool(response.data)
