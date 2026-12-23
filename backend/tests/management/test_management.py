
"""Tests for employee and department management."""

from uuid import uuid4

import pytest
from supabase import PostgrestAPIError

from app.core.auth import CurrentUser, get_current_user
from app.core.database import get_db

from app.departments import repository as department_repo
from app.employees import repository as employee_repo


DEPARTMENTS = "/api/v1/departments"
EMPLOYEES = "/api/v1/employees"


@pytest.fixture
def management_context(app):

    user = CurrentUser(
        user_id=uuid4(),
        organization_id=uuid4(),
        employee_id=uuid4(),
        role="admin",
    )

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: object()

    yield user

    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def department_record(management_context):

    return {
        "id": str(uuid4()),
        "organization_id": str(
            management_context.organization_id
        ),
        "name": "Engineering",
        "created_at": "2026-12-23T10:00:00Z",
    }


@pytest.fixture
def employee_record(management_context):

    return {
        "id": str(management_context.employee_id),
        "organization_id": str(
            management_context.organization_id
        ),
        "user_id": str(management_context.user_id),
        "department_id": None,
        "full_name": "Test Employee",
        "is_active": True,
        "created_at": "2026-12-23T10:00:00Z",
    }


def test_create_department(
    client,
    management_context,
    department_record,
    monkeypatch,
):

    monkeypatch.setattr(
        department_repo,
        "create_department",
        lambda **kwargs: department_record,
    )

    response = client.post(
        DEPARTMENTS,
        json={"name": "Engineering"},
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Engineering"


def test_duplicate_department(
    client,
    management_context,
    monkeypatch,
):

    def duplicate(*args, **kwargs):
        raise PostgrestAPIError({
            "code": "23505",
            "message": "Duplicate department",
        })

    monkeypatch.setattr(
        department_repo,
        "create_department",
        duplicate,
    )

    response = client.post(
        DEPARTMENTS,
        json={"name": "Engineering"},
    )

    assert response.status_code == 409


def test_list_departments(
    client,
    management_context,
    department_record,
    monkeypatch,
):

    monkeypatch.setattr(
        department_repo,
        "list_departments",
        lambda db, organization_id: [department_record],
    )

    response = client.get(DEPARTMENTS)

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_rename_department(
    client,
    management_context,
    department_record,
    monkeypatch,
):

    monkeypatch.setattr(
        department_repo,
        "update_department",
        lambda **kwargs: {
            **department_record,
            "name": kwargs["name"]
        },
    )

    response = client.patch(
        f"{DEPARTMENTS}/{department_record['id']}",
        json={"name": "Engineering & AI"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Engineering & AI"


def test_delete_department(
    client,
    management_context,
    monkeypatch,
):

    monkeypatch.setattr(
        department_repo,
        "delete_department",
        lambda **kwargs: True,
    )

    response = client.delete(
        f"{DEPARTMENTS}/{uuid4()}"
    )

    assert response.status_code == 204
    assert response.content == b""


def test_cannot_delete_assigned_department(
    client,
    management_context,
    monkeypatch,
):

    def referenced(*args, **kwargs):
        raise PostgrestAPIError({
            "code": "23503",
            "message": "Department is referenced",
        })

    monkeypatch.setattr(
        department_repo,
        "delete_department",
        referenced,
    )

    response = client.delete(
        f"{DEPARTMENTS}/{uuid4()}"
    )

    assert response.status_code == 409


def test_list_employees(
    client,
    management_context,
    employee_record,
    monkeypatch,
):

    monkeypatch.setattr(
        employee_repo,
        "list_employees",
        lambda db, organization_id: [employee_record],
    )

    response = client.get(EMPLOYEES)

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_employee(
    client,
    management_context,
    employee_record,
    monkeypatch,
):

    monkeypatch.setattr(
        employee_repo,
        "get_employee",
        lambda **kwargs: employee_record,
    )

    response = client.get(
        f"{EMPLOYEES}/{employee_record['id']}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == employee_record["id"]


def test_partial_employee_update(
    client,
    management_context,
    employee_record,
    monkeypatch,
):

    def update(**kwargs):

        assert kwargs["changes"] == {
            "full_name": "Updated Employee"
        }

        return {
            **employee_record,
            **kwargs["changes"],
        }

    monkeypatch.setattr(
        employee_repo,
        "update_employee",
        update,
    )

    response = client.patch(
        f"{EMPLOYEES}/{employee_record['id']}",
        json={"full_name": "Updated Employee"},
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Updated Employee"


def test_remove_department_assignment(
    client,
    management_context,
    employee_record,
    monkeypatch,
):

    def update(**kwargs):

        assert kwargs["changes"] == {
            "department_id": None
        }

        return {
            **employee_record,
            "department_id": None,
        }

    monkeypatch.setattr(
        employee_repo,
        "update_employee",
        update,
    )

    response = client.patch(
        f"{EMPLOYEES}/{employee_record['id']}",
        json={"department_id": None},
    )

    assert response.status_code == 200
    assert response.json()["department_id"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"full_name": None},
        {"role": "admin"},
    ],
)
def test_invalid_employee_updates(
    client,
    management_context,
    payload,
):

    response = client.patch(
        f"{EMPLOYEES}/{uuid4()}",
        json=payload,
    )

    assert response.status_code == 422


@pytest.mark.parametrize("role", ["manager", "employee"])
def test_non_admin_cannot_modify_employee(
    app,
    client,
    management_context,
    role,
):

    user = management_context.model_copy(
        update={"role": role}
    )

    app.dependency_overrides[get_current_user] = lambda: user

    response = client.patch(
        f"{EMPLOYEES}/{uuid4()}",
        json={"full_name": "Unauthorized Update"},
    )

    assert response.status_code == 403
