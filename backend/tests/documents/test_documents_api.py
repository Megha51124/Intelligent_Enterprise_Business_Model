"""Document API tests. Database and Storage are replaced by an in-memory fake."""

from uuid import uuid4

import httpx
import pytest

from app.core.database import get_db
from app.documents import repository, service

URL = "/api/v1/documents"


class FakeBackend:
    """Stands in for the repository functions. Set `failing` to break one."""

    def __init__(self):
        self.rows = {}
        self.files = {}
        self.failing = set()

    def _check(self, name):
        if name in self.failing:
            raise httpx.ConnectError("boom")

    def insert_document(self, db, row):
        self._check("insert_document")
        saved = {**row, "status": "uploading", "index_status": "pending",
                 "created_at": "2026-12-23T10:00:00Z"}
        self.rows[row["id"]] = saved
        return saved

    def _find(self, organization_id, document_id):
        row = self.rows.get(str(document_id))
        if row and row["organization_id"] == str(organization_id):
            return row
        return None

    def list_documents(self, db, organization_id, ready_only, limit, offset):
        self._check("list_documents")
        rows = [r for r in self.rows.values()
                if r["organization_id"] == str(organization_id)
                and (not ready_only or r["status"] == "ready")]
        return rows[offset:offset + limit]

    def get_document(self, db, organization_id, document_id):
        return self._find(organization_id, document_id)

    def set_status(self, db, organization_id, document_id, status):
        self._check(f"set_status:{status}")
        row = self._find(organization_id, document_id)
        if row:
            row["status"] = status
        return row

    def delete_document(self, db, organization_id, document_id):
        self._check("delete_document")
        if self._find(organization_id, document_id):
            del self.rows[str(document_id)]

    def upload_file(self, db, path, content, mime_type):
        self._check("upload_file")
        self.files[path] = content

    def remove_file(self, db, path):
        self._check("remove_file")
        self.files.pop(path, None)

    def create_download_url(self, db, path, expires_in, file_name):
        self._check("create_download_url")
        return f"https://test.supabase.co/signed/{path}?token=t"


@pytest.fixture
def backend(app, monkeypatch):
    fake = FakeBackend()
    for name in (
        "insert_document", "list_documents", "get_document", "set_status",
        "delete_document", "upload_file", "remove_file", "create_download_url",
    ):
        monkeypatch.setattr(repository, name, getattr(fake, name))
    app.dependency_overrides[get_db] = lambda: object()
    return fake


def upload(client, name="policy.txt", content=b"Leave policy: 20 days."):
    return client.post(URL, files={"file": (name, content)})


@pytest.mark.parametrize("role", ["admin", "manager"])
@pytest.mark.parametrize("name, content", [
    ("policy.txt", b"Hello"), ("handbook.PDF", b"%PDF-1.7 test"),
])
def test_upload(client, login_as, backend, role, name, content):
    user = login_as(role)
    response = upload(client, name, content)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "ready"
    assert "storage_path" not in body
    extension = name[-4:].lower()
    assert list(backend.files) == [f"{user.organization_id}/{body['id']}{extension}"]


@pytest.mark.parametrize("name, content, code", [
    ("virus.exe", b"MZ", 415),
    ("empty.txt", b"", 415),
    ("fake.pdf", b"not a pdf", 415),
    ("binary.txt", b"a\x00b", 415),
    ("latin1.txt", b"caf\xe9", 415),
    ("big.txt", b"a" * (service.MAX_FILE_BYTES + 1), 413),
], ids=["extension", "empty", "fake-pdf", "nul-byte", "not-utf8", "too-large"])
def test_invalid_files_are_rejected(client, login_as, backend, name, content, code):
    login_as("admin")

    assert upload(client, name, content).status_code == code
    assert backend.rows == {} and backend.files == {}


def test_folder_parts_are_removed_from_the_name(client, login_as, backend):
    login_as("admin")

    assert upload(client, "../../other-org/a.txt").json()["file_name"] == "a.txt"


def test_employee_cannot_upload_or_delete(client, login_as, backend):
    login_as("employee")

    assert upload(client).status_code == 403
    assert client.delete(f"{URL}/{uuid4()}").status_code == 403


def test_login_is_required(client, backend):
    assert client.get(URL).status_code == 401
    assert upload(client).status_code == 401


@pytest.mark.parametrize("step", ["upload_file", "set_status:ready"])
def test_failed_upload_leaves_nothing_behind(client, login_as, backend, step):
    login_as("admin")
    backend.failing = {step}

    assert upload(client).status_code == 503
    assert backend.rows == {} and backend.files == {}


def test_failed_cleanup_keeps_a_visible_row(client, login_as, backend):
    login_as("admin")
    backend.failing = {"upload_file", "remove_file"}

    assert upload(client).status_code == 503
    assert [r["status"] for r in backend.rows.values()] == ["uploading"]


def test_employee_sees_only_ready_documents(client, login_as, backend):
    organization_id = uuid4()
    login_as("admin", organization_id=organization_id)
    document_id = upload(client).json()["id"]
    backend.rows[document_id]["status"] = "uploading"

    assert len(client.get(URL).json()) == 1
    assert client.get(f"{URL}/{document_id}/download").status_code == 409

    login_as("employee", organization_id=organization_id)
    assert client.get(URL).json() == []
    assert client.get(f"{URL}/{document_id}").status_code == 404
    assert client.get(f"{URL}/{document_id}/download").status_code == 404


def test_employee_can_download(client, login_as, backend):
    organization_id = uuid4()
    login_as("admin", organization_id=organization_id)
    document_id = upload(client).json()["id"]

    login_as("employee", organization_id=organization_id)
    response = client.get(f"{URL}/{document_id}/download")

    assert response.status_code == 200
    assert response.json()["expires_in"] == 60


def test_other_organisation_cannot_reach_a_document(client, login_as, backend):
    login_as("admin")
    document_id = upload(client).json()["id"]

    login_as("admin")  # a different organisation
    assert client.get(URL).json() == []
    assert client.get(f"{URL}/{document_id}").status_code == 404
    assert client.get(f"{URL}/{document_id}/download").status_code == 404
    assert client.delete(f"{URL}/{document_id}").status_code == 404
    assert len(backend.files) == 1


def test_delete(client, login_as, backend):
    login_as("manager")
    document_id = upload(client).json()["id"]

    assert client.delete(f"{URL}/{document_id}").status_code == 204
    assert backend.rows == {} and backend.files == {}


@pytest.mark.parametrize("step", ["remove_file", "delete_document"])
def test_failed_delete_can_be_retried(client, login_as, backend, step):
    login_as("admin")
    document_id = upload(client).json()["id"]

    backend.failing = {step}
    assert client.delete(f"{URL}/{document_id}").status_code == 503
    assert backend.rows[document_id]["status"] == "deleting"

    backend.failing = set()
    assert client.delete(f"{URL}/{document_id}").status_code == 204
    assert backend.rows == {} and backend.files == {}
