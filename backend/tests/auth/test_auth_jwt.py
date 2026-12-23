"""Real signature checks with a locally generated key; no network needed."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.core import auth
from app.core.errors import ForbiddenError

ISSUER = "https://test.supabase.co/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(autouse=True)
def local_keys(monkeypatch):
    """Stand in for Supabase's public key endpoint."""

    class Keys:
        def get_signing_key_from_jwt(self, token):
            jwt.get_unverified_header(token)
            return SimpleNamespace(key=KEY.public_key())

    monkeypatch.setattr(auth, "get_jwks_client", lambda url: Keys())


def make_token(key=KEY, algorithm="ES256", **changes):
    claims = {
        "sub": str(uuid4()),
        "aud": "authenticated",
        "iss": ISSUER,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    } | changes
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=algorithm)


@pytest.fixture(autouse=True)
def probe(app):
    @app.get("/probe/identity")
    def identity(who: auth.Identity = auth.Depends(auth.get_identity)):
        return {"user_id": str(who.user_id)}


def call(client, token):
    return client.get("/probe/identity", headers={"Authorization": f"Bearer {token}"})


def test_valid_token_is_accepted(client):
    user_id = str(uuid4())
    response = call(client, make_token(sub=user_id))
    assert response.status_code == 200
    assert response.json() == {"user_id": user_id}


@pytest.mark.parametrize(
    "changes",
    [
        {"exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        {"aud": "anon"},
        {"iss": "https://evil.example/auth/v1"},
        {"exp": None},
        {"sub": None},
        {"sub": "not-a-uuid"},
        {"is_anonymous": True},
    ],
)
def test_bad_claims_are_rejected(client, changes):
    assert call(client, make_token(**changes)).status_code == 401


def test_token_signed_by_someone_else_is_rejected(client):
    assert call(client, make_token(key=OTHER_KEY)).status_code == 401


def test_shared_secret_and_unsigned_tokens_are_rejected(client):
    secret = "a-shared-secret-that-is-long-enough-123"
    assert call(client, make_token(key=secret, algorithm="HS256")).status_code == 401
    assert call(client, make_token(key=None, algorithm="none")).status_code == 401


class FakeDb:
    """Mimics client.table(x).select(..).eq(..).execute().data"""

    def __init__(self, **tables):
        self.tables = tables

    def table(self, name):
        rows = self.tables.get(name, [])
        query = SimpleNamespace(execute=lambda: SimpleNamespace(data=rows))
        query.select = query.eq = lambda *args: query
        return query


def test_role_and_organization_come_from_database():
    organization_id, employee_id = uuid4(), uuid4()
    db = FakeDb(
        memberships=[{"organization_id": str(organization_id), "role": "manager"}],
        employees=[{"id": str(employee_id), "is_active": True}],
    )
    user = auth.load_current_user(db, uuid4())
    assert (user.role, user.organization_id, user.employee_id) == (
        "manager",
        organization_id,
        employee_id,
    )


def test_user_without_organization_is_forbidden():
    with pytest.raises(ForbiddenError):
        auth.load_current_user(FakeDb(), uuid4())


def test_deactivated_employee_is_forbidden():
    db = FakeDb(
        memberships=[{"organization_id": str(uuid4()), "role": "admin"}],
        employees=[{"id": str(uuid4()), "is_active": False}],
    )
    with pytest.raises(ForbiddenError):
        auth.load_current_user(db, uuid4())
