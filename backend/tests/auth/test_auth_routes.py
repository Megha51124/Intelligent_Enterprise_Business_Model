from types import SimpleNamespace
from uuid import uuid4

from supabase import AuthApiError, PostgrestAPIError

from app.auth import router as auth_router
from app.core.auth import Identity, get_identity
from app.organizations import router as organizations_router

BODY = {"name": "Acme", "admin_full_name": "Asha"}


def fake_login(monkeypatch, sign_in):
    client = SimpleNamespace(auth=SimpleNamespace(sign_in_with_password=sign_in))
    monkeypatch.setattr(auth_router, "make_client", lambda settings: client)


def test_login_returns_token(client, monkeypatch):
    session = SimpleNamespace(access_token="abc", expires_in=3600)
    fake_login(monkeypatch, lambda creds: SimpleNamespace(session=session))
    response = client.post("/api/v1/auth/login", json={"email": "a@x.com", "password": "pw"})
    assert response.status_code == 200
    assert response.json() == {"access_token": "abc", "token_type": "bearer", "expires_in": 3600}


def test_wrong_password_is_401(client, monkeypatch):
    def fail(creds):
        raise AuthApiError("Invalid login credentials", 400, "invalid_credentials")

    fake_login(monkeypatch, fail)
    response = client.post("/api/v1/auth/login", json={"email": "a@x.com", "password": "bad"})
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Incorrect email or password"


def fake_rpc(app, monkeypatch, execute):
    app.dependency_overrides[get_identity] = lambda: Identity(user_id=uuid4(), token="t")
    query = SimpleNamespace(execute=execute)
    client = SimpleNamespace(rpc=lambda name, params: query)
    monkeypatch.setattr(organizations_router, "make_client", lambda settings, token: client)


def test_create_organization(app, client, monkeypatch):
    organization_id = str(uuid4())
    fake_rpc(app, monkeypatch, lambda: SimpleNamespace(data=organization_id))
    response = client.post("/api/v1/organizations", json=BODY)
    assert response.status_code == 201
    assert response.json() == {"organization_id": organization_id}


def test_second_organization_is_conflict(app, client, monkeypatch):
    def fail():
        raise PostgrestAPIError({"code": "23505", "message": "duplicate"})

    fake_rpc(app, monkeypatch, fail)
    assert client.post("/api/v1/organizations", json=BODY).status_code == 409


def test_create_organization_needs_login(client):
    assert client.post("/api/v1/organizations", json=BODY).status_code == 401
