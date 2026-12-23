import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

URL = "/api/v1/practice/departments"


def make_client(environment: str) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, environment=environment)))


@pytest.fixture
def client() -> TestClient:
    return make_client("test")


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_then_read(client):
    created = client.post(URL, json={"name": "  Engineering  "})
    assert created.status_code == 201
    assert created.json() == {"id": 1, "name": "Engineering"}
    assert client.get(f"{URL}/1").json() == created.json()
    assert client.get(URL).json() == [created.json()]


def test_duplicate_name_is_conflict(client):
    client.post(URL, json={"name": "HR"})
    response = client.post(URL, json={"name": "hr"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_missing_department_is_404(client):
    response = client.get(f"{URL}/999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "body", [{}, {"name": "A"}, {"name": "   "}, {"name": "x" * 81}, {"name": "Ops", "id": 50}]
)
def test_invalid_body_is_rejected(client, body):
    response = client.post(URL, json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_validation_error_does_not_echo_input(client):
    response = client.post(URL, json={"name": "Ops", "password": "s3cret-value"})
    assert "s3cret-value" not in response.text


def test_limit_is_bounded(client):
    assert client.get(f"{URL}?limit=101").status_code == 422


def test_production_hides_docs_and_practice_routes():
    client = make_client("production")
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    assert client.get(URL).status_code == 404
    assert client.get("/api/v1/health").status_code == 200
