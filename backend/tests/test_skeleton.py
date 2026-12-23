from typing import Annotated

import pytest
from fastapi import Depends

from app.core.auth import CurrentUser, require_roles
from app.core.database import get_db


@pytest.fixture(autouse=True)
def probe_routes(app):
    """Temporary routes, added only to the test app, to exercise the contracts."""

    @app.get("/probe/manage")
    def manage(user: Annotated[CurrentUser, Depends(require_roles("admin", "manager"))]):
        return {"role": user.role}

    @app.get("/probe/db")
    def db(client=Depends(get_db)):
        return {}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up-token"}])
def test_requests_are_rejected_without_real_auth(client, headers):
    response = client.get("/probe/manage", headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("role,expected", [("admin", 200), ("manager", 200), ("employee", 403)])
def test_role_check(client, login_as, role, expected):
    login_as(role)
    assert client.get("/probe/manage").status_code == expected


def test_database_needs_login_first(client):
    assert client.get("/probe/db").status_code == 401


def test_database_is_not_available_yet(client, login_as):
    login_as("admin")
    assert client.get("/probe/db").status_code == 503
