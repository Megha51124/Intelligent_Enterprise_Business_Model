"""Shared fixtures. Owner: Megha."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, Role, get_current_user
from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def app():
    return create_app(
        Settings(
            _env_file=None,
            environment="test",
            supabase_url="https://test.supabase.co",
            supabase_publishable_key="sb_publishable_test",
        )
    )


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def login_as(app):
    """TEST ONLY. login_as("manager") makes requests come from a fake user."""

    def login(role: Role, organization_id=None, employee_id=None) -> CurrentUser:
        user = CurrentUser(
            user_id=uuid4(),
            organization_id=organization_id or uuid4(),
            employee_id=employee_id or uuid4(),
            role=role,
        )
        app.dependency_overrides[get_current_user] = lambda: user
        return user

    return login
