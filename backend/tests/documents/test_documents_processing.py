"""Module 6: exercise real PDF/TXT parsing, chunking and the authenticated API."""

from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.core.config import Settings
from app.core.database import get_db
from app.core.supabase import make_client
from app.documents import processing, repository
from app.documents.processing import (
    DocumentProcessingError,
    ExtractedPage,
    NoExtractableTextError,
    ProcessingLimitError,
    chunk_pages,
    extract_pages,
    normalize_text,
)

URL = "/api/v1/documents"


def make_pdf(*page_texts: str, encrypted: bool = False) -> bytes:
    """Generate a small real PDF with embedded ASCII text, no extra dependency."""
    writer = PdfWriter()
    for text in page_texts:
        page = writer.add_blank_page(width=612, height=792)
        if not text:
            continue
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
        })
        stream = DecodedStreamObject()
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = stream
    if encrypted:
        writer.encrypt("password")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


# Pure processing tests -------------------------------------------------------


def test_normalize_preserves_meaning():
    assert normalize_text("  Cafe\u0301\r\nHR\t policy: 20 days.\x01  中文 ") == "Café HR policy: 20 days. 中文"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_txt_extraction(encoding):
    pages = extract_pages(" Café\n  नीति ".encode(encoding), "text/plain")
    assert pages == [ExtractedPage(None, "Café नीति")]


def test_real_pdf_with_blank_middle_page():
    pages = extract_pages(make_pdf("Leave policy", "", "Equipment policy"), "application/pdf")
    assert pages == [
        ExtractedPage(1, "Leave policy"),
        ExtractedPage(2, ""),
        ExtractedPage(3, "Equipment policy"),
    ]


@pytest.mark.parametrize("content,mime", [
    (b"", "text/plain"),
    (b"invalid utf8 \xff", "text/plain"),
    (b"abc\x00xyz", "text/plain"),
    (b"not a PDF", "application/pdf"),
    (b"%PDF-1.7 corrupt", "application/pdf"),
    (b"hello", "application/json"),
])
def test_bad_input_is_controlled(content, mime):
    with pytest.raises(DocumentProcessingError):
        extract_pages(content, mime)


def test_encrypted_pdf_is_rejected():
    with pytest.raises(DocumentProcessingError, match="Encrypted"):
        extract_pages(make_pdf("Private", encrypted=True), "application/pdf")


@pytest.mark.parametrize("content,mime", [
    (b"\xef\xbb\xbf \r\n\t", "text/plain"),
    (make_pdf("", ""), "application/pdf"),
])
def test_no_extractable_text(content, mime):
    with pytest.raises(NoExtractableTextError):
        extract_pages(content, mime)


def test_pdf_page_limit(monkeypatch):
    monkeypatch.setattr(processing, "MAX_PDF_PAGES", 1)
    with pytest.raises(ProcessingLimitError):
        extract_pages(make_pdf("One", "Two"), "application/pdf")


@pytest.mark.parametrize("content,mime", [
    (b"123456", "text/plain"),
    (make_pdf("1234", "56"), "application/pdf"),
])
def test_character_limit(monkeypatch, content, mime):
    monkeypatch.setattr(processing, "MAX_EXTRACTED_CHARACTERS", 5)
    with pytest.raises(ProcessingLimitError):
        extract_pages(content, mime)


def test_exact_overlap_and_normalized_offsets():
    page = ExtractedPage(1, "abcdefghijklmno")
    chunks = chunk_pages([page], chunk_size=6, overlap=2)
    assert [c.text for c in chunks] == ["abcdef", "efghij", "ijklmn", "mno"]
    assert [(c.start_char, c.end_char) for c in chunks] == [(0, 6), (4, 10), (8, 14), (12, 15)]
    assert [c.chunk_index for c in chunks] == [0, 1, 2, 3]
    for chunk in chunks:
        assert chunk.text == page.text[chunk.start_char:chunk.end_char]
        assert chunk.page_number == 1


def test_no_duplicate_final_chunk_or_cross_page_overlap():
    chunks = chunk_pages([
        ExtractedPage(1, "abcdefghij"), ExtractedPage(2, ""), ExtractedPage(3, "xyz")
    ], chunk_size=6, overlap=2)
    assert [(c.chunk_index, c.page_number, c.text) for c in chunks] == [
        (0, 1, "abcdef"), (1, 1, "efghij"), (2, 3, "xyz")
    ]


def test_zero_overlap_and_short_text():
    chunks = chunk_pages([ExtractedPage(None, "abcde")], chunk_size=3, overlap=0)
    assert [c.text for c in chunks] == ["abc", "de"]
    assert all(c.page_number is None for c in chunks)


@pytest.mark.parametrize("size,overlap", [(0, 0), (5, -1), (5, 5), (5, 6)])
def test_invalid_chunk_settings(size, overlap):
    with pytest.raises(ValueError):
        chunk_pages([ExtractedPage(None, "abc")], size, overlap)


# API tests: real processing, mocked database and Storage ----------------------


@pytest.fixture
def stored_document(app, monkeypatch):
    organization_id = uuid4()
    document_id = uuid4()
    path = f"{organization_id}/{document_id}.txt"
    fake = SimpleNamespace(
        organization_id=organization_id,
        document_id=document_id,
        downloads=[],
        reads=[],
        content=b"Leave policy: 20 days.",
        error=None,
        row={
            "status": "ready",
            "index_status": "pending",
            "storage_path": path,
            "file_name": "policy.txt",
            "mime_type": "text/plain",
            "size_bytes": len(b"Leave policy: 20 days."),
        },
    )

    def find(db, org_id, doc_id):
        fake.reads.append((org_id, doc_id))
        if (org_id, doc_id) == (organization_id, document_id):
            return fake.row
        return None

    def download(db, path):
        fake.downloads.append(path)
        if fake.error:
            raise fake.error
        return fake.content

    def write(*args, **kwargs):
        pytest.fail("Chunk preview must never perform a write")

    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr(repository, "get_document", find)
    monkeypatch.setattr(repository, "download_file", download)
    for name in ("insert_document", "set_status", "delete_document", "upload_file", "remove_file"):
        monkeypatch.setattr(repository, name, write)
    return fake


def chunks_url(document):
    return f"{URL}/{document.document_id}/chunks"


def set_content(document, content, mime_type="text/plain"):
    document.content = content
    document.row["size_bytes"] = len(content)
    document.row["mime_type"] = mime_type
    if mime_type == "application/pdf":
        document.row["file_name"] = "policy.pdf"
        document.row["storage_path"] = f"{document.organization_id}/{document.document_id}.pdf"


@pytest.mark.parametrize("role", ["admin", "manager", "employee"])
def test_preview_roles(client, login_as, stored_document, role):
    doc = stored_document
    login_as(role, organization_id=doc.organization_id)
    response = client.get(chunks_url(doc))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["document_id"] == str(doc.document_id)
    assert data["file_name"] == "policy.txt"
    assert data["page_count"] is None
    assert data["pages_without_text"] == []
    assert data["total_chunks"] == 1
    assert data["chunks"] == [{
        "chunk_index": 0, "page_number": None, "start_char": 0,
        "end_char": 22, "text": "Leave policy: 20 days.",
    }]
    assert "storage_path" not in data and "organization_id" not in data
    assert doc.row["index_status"] == "pending"
    assert doc.downloads == [doc.row["storage_path"]]


def test_pdf_preview_page_metadata(client, login_as, stored_document):
    doc = stored_document
    login_as("manager", organization_id=doc.organization_id)
    set_content(doc, make_pdf("First", "", "Third"), "application/pdf")
    response = client.get(chunks_url(doc))
    assert response.status_code == 200
    data = response.json()
    assert data["page_count"] == 3
    assert data["pages_without_text"] == [2]
    assert [chunk["page_number"] for chunk in data["chunks"]] == [1, 3]


def test_pagination_uses_global_chunk_indexes(client, login_as, stored_document):
    doc = stored_document
    login_as("employee", organization_id=doc.organization_id)
    set_content(doc, b"x" * 1500)
    result = client.get(chunks_url(doc), params={"limit": 1, "offset": 1}).json()
    assert result["total_chunks"] == 3
    assert result["chunk_size"] == 800
    assert result["chunk_overlap"] == 120
    assert result["offset"] == 1
    assert len(result["chunks"]) == 1
    assert result["chunks"][0]["chunk_index"] == 1
    assert result["chunks"][0]["start_char"] == 680
    assert client.get(chunks_url(doc), params={"offset": 99}).json()["chunks"] == []


def test_authentication_required(client, stored_document):
    assert client.get(chunks_url(stored_document)).status_code == 401
    assert stored_document.reads == [] and stored_document.downloads == []


def test_cross_organization_is_hidden_before_storage(client, login_as, stored_document):
    outsider = login_as("admin")
    assert client.get(chunks_url(stored_document)).status_code == 404
    assert stored_document.reads == [(outsider.organization_id, stored_document.document_id)]
    assert stored_document.downloads == []


def test_missing_document(client, login_as, stored_document):
    login_as("manager", organization_id=stored_document.organization_id)
    assert client.get(f"{URL}/{uuid4()}/chunks").status_code == 404
    assert stored_document.downloads == []


@pytest.mark.parametrize("status", ["uploading", "deleting"])
@pytest.mark.parametrize("role,code", [("manager", 409), ("employee", 404)])
def test_not_ready_is_never_processed(client, login_as, stored_document, status, role, code):
    doc = stored_document
    login_as(role, organization_id=doc.organization_id)
    doc.row["status"] = status
    assert client.get(chunks_url(doc)).status_code == code
    assert doc.downloads == []


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_bad_pagination(client, login_as, stored_document, params):
    login_as("manager", organization_id=stored_document.organization_id)
    assert client.get(chunks_url(stored_document), params=params).status_code == 422
    assert stored_document.downloads == []


def test_storage_failure_uses_shared_error_format(client, login_as, stored_document):
    doc = stored_document
    login_as("manager", organization_id=doc.organization_id)
    doc.error = httpx.ConnectError("private details")
    response = client.get(chunks_url(doc))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "private details" not in response.text


def test_storage_size_mismatch(client, login_as, stored_document):
    doc = stored_document
    login_as("manager", organization_id=doc.organization_id)
    doc.content = b"truncated"
    assert client.get(chunks_url(doc)).status_code == 503


def test_blank_document_returns_stable_error(client, login_as, stored_document):
    doc = stored_document
    login_as("manager", organization_id=doc.organization_id)
    set_content(doc, b"  \n\t")
    response = client.get(chunks_url(doc))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_extractable_text"


def test_corrupt_pdf_returns_stable_error(client, login_as, stored_document):
    doc = stored_document
    login_as("manager", organization_id=doc.organization_id)
    set_content(doc, b"%PDF-1.7 broken", "application/pdf")
    response = client.get(chunks_url(doc))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "document_processing_error"


def test_download_repository_forwards_user_jwt(monkeypatch):
    requests = []

    def fake_send(self, request, *args, **kwargs):
        requests.append(request)
        return httpx.Response(200, content=b"private text", request=request)

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    settings = Settings(
        _env_file=None,
        environment="test",
        supabase_url="https://test.supabase.co",
        supabase_publishable_key="sb_publishable_test",
    )
    db = make_client(settings, "user-token")
    assert repository.download_file(db, "org/doc.txt") == b"private text"
    assert len(requests) == 1
    assert requests[0].headers["authorization"] == "Bearer user-token"
    assert requests[0].headers["apikey"] == "sb_publishable_test"
    assert requests[0].url.path.endswith("/documents/org/doc.txt")
