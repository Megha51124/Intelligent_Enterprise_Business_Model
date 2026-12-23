
"""Database operations for organisation membership."""

from uuid import UUID

from supabase import Client

from app.organizations.schemas import AssignableRole


def list_memberships(
    db: Client,
    organization_id: UUID
) -> list[dict]:
    """Retrieve membership records for an organisation."""

    response = (
        db.table("memberships")
        .select("user_id, organization_id, role")
        .eq("organization_id", str(organization_id))
        .execute()
    )

    return response.data


def list_employee_profiles(
    db: Client,
    organization_id: UUID
) -> list[dict]:
    """Retrieve employee profiles for an organisation."""

    response = (
        db.table("employees")
        .select(
            "id, user_id, full_name, "
            "is_active, department_id"
        )
        .eq("organization_id", str(organization_id))
        .execute()
    )

    return response.data


def add_member(
    db: Client,
    user_id: UUID,
    full_name: str,
    role: AssignableRole
) -> UUID:
    """Create membership and employee records using an RPC."""

    response = db.rpc(
        "add_organization_member",
        {
            "p_user_id": str(user_id),
            "p_full_name": full_name,
            "p_role": role
        }
    ).execute()

    return UUID(str(response.data))


def update_member_role(
    db: Client,
    user_id: UUID,
    role: AssignableRole
) -> UUID:
    """Update an existing member's role using an RPC."""

    response = db.rpc(
        "update_member_role",
        {
            "p_user_id": str(user_id),
            "p_role": role
        }
    ).execute()

    return UUID(str(response.data))


def set_member_active(
    db: Client,
    user_id: UUID,
    is_active: bool
) -> UUID:
    """Activate or deactivate a member using an RPC."""

    response = db.rpc(
        "set_member_active",
        {
            "p_user_id": str(user_id),
            "p_is_active": is_active
        }
    ).execute()

    return UUID(str(response.data))
