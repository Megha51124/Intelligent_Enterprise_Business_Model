
"""Automated tests for organisation membership APIs."""

from uuid import uuid4

import pytest
from supabase import PostgrestAPIError

from app.core.auth import CurrentUser, get_current_user
from app.core.database import get_db
from app.organizations import repository


BASE_URL = "/api/v1/organizations/members"


@pytest.fixture
def member_context(app):
    """Supply an isolated fake authenticated user."""

    organization_id = uuid4()
    user_id = uuid4()
    employee_id = uuid4()

    user = CurrentUser(
        user_id=user_id,
        organization_id=organization_id,
        employee_id=employee_id,
        role="admin",
    )

    fake_db = object()

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: fake_db

    yield user

    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)


def test_admin_can_list_members(
    client,
    member_context,
    monkeypatch
):

    user = member_context

    monkeypatch.setattr(
        repository,
        "list_memberships",
        lambda db, organization_id: [
            {
                "user_id": str(user.user_id),
                "organization_id": str(user.organization_id),
                "role": "admin",
            }
        ],
    )

    monkeypatch.setattr(
        repository,
        "list_employee_profiles",
        lambda db, organization_id: [
            {
                "id": str(user.employee_id),
                "user_id": str(user.user_id),
                "full_name": "Megha",
                "is_active": True,
                "department_id": None,
            }
        ],
    )

    response = client.get(BASE_URL)

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["role"] == "admin"


@pytest.mark.parametrize("role", ["manager", "employee"])
def test_non_admin_cannot_list_members(
    app,
    client,
    member_context,
    role
):

    user = member_context.model_copy(
        update={"role": role}
    )

    app.dependency_overrides[get_current_user] = lambda: user

    response = client.get(BASE_URL)

    assert response.status_code == 403


def test_admin_can_create_member(
    client,
    member_context,
    monkeypatch
):

    new_user_id = uuid4()
    employee_id = uuid4()

    monkeypatch.setattr(
        repository,
        "add_member",
        lambda db, user_id, full_name, role: employee_id,
    )

    response = client.post(
        BASE_URL,
        json={
            "user_id": str(new_user_id),
            "full_name": "Test Manager",
            "role": "manager",
        },
    )

    assert response.status_code == 201
    assert response.json()["employee_id"] == str(employee_id)
    assert response.json()["role"] == "manager"


def test_cannot_create_another_admin(
    client,
    member_context
):

    response = client.post(
        BASE_URL,
        json={
            "user_id": str(uuid4()),
            "full_name": "Test Admin",
            "role": "admin",
        },
    )

    assert response.status_code == 422


def test_duplicate_member_conflict(
    client,
    member_context,
    monkeypatch
):

    def duplicate_member(*args, **kwargs):
        raise PostgrestAPIError({
            "code": "23505",
            "message": "Duplicate membership",
        })

    monkeypatch.setattr(
        repository,
        "add_member",
        duplicate_member
    )

    response = client.post(
        BASE_URL,
        json={
            "user_id": str(uuid4()),
            "full_name": "Existing User",
            "role": "employee",
        },
    )

    assert response.status_code == 409


def test_admin_can_update_role(
    client,
    member_context,
    monkeypatch
):

    target_user_id = uuid4()

    monkeypatch.setattr(
        repository,
        "update_member_role",
        lambda db, user_id, role: user_id,
    )

    response = client.patch(
        f"{BASE_URL}/{target_user_id}/role",
        json={"role": "employee"},
    )

    assert response.status_code == 200
    assert response.json()["role"] == "employee"


@pytest.mark.parametrize("is_active", [False, True])
def test_admin_can_update_member_status(
    client,
    member_context,
    monkeypatch,
    is_active
):

    employee_id = uuid4()

    monkeypatch.setattr(
        repository,
        "set_member_active",
        lambda db, user_id, is_active: employee_id,
    )

    response = client.patch(
        f"{BASE_URL}/{uuid4()}/status",
        json={"is_active": is_active},
    )

    assert response.status_code == 200
    assert response.json()["is_active"] == is_active


def test_invalid_activation_status(
    client,
    member_context
):

    response = client.patch(
        f"{BASE_URL}/{uuid4()}/status",
        json={"is_active": "false"},
    )

    assert response.status_code == 422


def test_unexpected_organization_id_rejected(
    client,
    member_context
):

    response = client.post(
        BASE_URL,
        json={
            "user_id": str(uuid4()),
            "full_name": "Test Employee",
            "role": "employee",
            "organization_id": str(uuid4()),
        },
    )

    assert response.status_code == 422
