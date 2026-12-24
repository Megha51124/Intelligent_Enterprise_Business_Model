"""Business rules for documents: validation and the upload/delete steps.

PostgreSQL and Storage are separate services with no shared transaction, so
each multi-step operation records its progress in documents.status.
"""

import logging
from contextlib import contextmanager
from uuid import UUID, uuid4

import httpx
from storage3.exceptions import StorageApiError
from supabase import Client, PostgrestAPIError

from app.core.auth import CurrentUser
from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.documents import processing, repository
from app.documents.schemas import DocumentChunksResponse, DocumentResponse, DownloadResponse

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 10 * 1024 * 1024  # keep equal to the bucket limit
SIGNED_URL_SECONDS = 60
MIME_TYPES = {".pdf": "application/pdf", ".txt": "text/plain"}
MANAGER_ROLES = ("admin", "manager")


class FileTooLargeError(AppError):
    status_code = 413
    code = "file_too_large"


class UnsupportedFileError(AppError):
    status_code = 415
    code = "unsupported_file"


def require_manager(user: CurrentUser) -> None:
    if user.role not in MANAGER_ROLES:
        raise ForbiddenError("Only admins and managers can change documents")


@contextmanager
def handle_errors():
    """Convert database, Storage and network errors into application errors."""
    try:
        yield
    except PostgrestAPIError as error:
        if error.code == "42501":
            raise ForbiddenError("You do not have permission to do this") from None
        raise
    except StorageApiError as error:
        logger.warning("Storage request failed: %s", error.message)
        raise ServiceUnavailableError("File storage request failed") from None
    except httpx.RequestError:
        raise ServiceUnavailableError("Cannot reach the data service") from None


# Validation -------------------------------------------------------------------

def clean_file_name(raw: str | None) -> str:
    """Drop any folder part and control characters. Used for display only."""
    name = (raw or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    if not name:
        raise UnsupportedFileError("The file needs a name")
    if len(name) > 255:
        raise UnsupportedFileError("The file name is longer than 255 characters")
    return name


def validate_file(file_name: str, content: bytes) -> tuple[str, str]:
    """Return (extension, mime_type). The client's Content-Type is not trusted."""
    extension = next((e for e in MIME_TYPES if file_name.lower().endswith(e)), None)
    if extension is None:
        raise UnsupportedFileError("Only .pdf and .txt files are accepted")
    if not content:
        raise UnsupportedFileError("The file is empty")
    if len(content) > MAX_FILE_BYTES:
        raise FileTooLargeError("The file is larger than 10 MB")

    if extension == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise UnsupportedFileError("The file is not a valid PDF")
    else:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            raise UnsupportedFileError("Text files must be UTF-8") from None
        if "\x00" in text:
            raise UnsupportedFileError("The file is not a text file")

    return extension, MIME_TYPES[extension]


# Operations -------------------------------------------------------------------

def discard_failed_upload(db: Client, user: CurrentUser, document_id: UUID, path: str) -> None:
    """Best-effort cleanup. The row is removed only after the file is."""
    try:
        repository.remove_file(db, path)
        repository.delete_document(db, user.organization_id, document_id)
    except Exception:
        # The row stays as 'uploading' so an admin can see and delete it.
        logger.exception("Cleanup failed for document %s", document_id)


def upload_document(
    db: Client, user: CurrentUser, raw_name: str | None, content: bytes
) -> DocumentResponse:
    require_manager(user)
    file_name = clean_file_name(raw_name)
    extension, mime_type = validate_file(file_name, content)

    document_id = uuid4()
    path = f"{user.organization_id}/{document_id}{extension}"

    # 1. Record the intent. The Storage policy requires this row.
    with handle_errors():
        repository.insert_document(db, {
            "id": str(document_id),
            "organization_id": str(user.organization_id),
            "uploaded_by": str(user.employee_id),
            "file_name": file_name,
            "storage_path": path,
            "mime_type": mime_type,
            "size_bytes": len(content),
        })

    # 2. Upload the file, then 3. mark it ready. Undo both if either fails.
    try:
        with handle_errors():
            repository.upload_file(db, path, content, mime_type)
            document = repository.set_status(db, user.organization_id, document_id, "ready")
        if document is None:
            raise ServiceUnavailableError("The upload could not be confirmed")
    except Exception:
        discard_failed_upload(db, user, document_id, path)
        raise

    return DocumentResponse.model_validate(document)


def list_documents(
    db: Client, user: CurrentUser, limit: int, offset: int
) -> list[DocumentResponse]:
    with handle_errors():
        rows = repository.list_documents(
            db,
            user.organization_id,
            ready_only=user.role not in MANAGER_ROLES,
            limit=limit,
            offset=offset,
        )
    return [DocumentResponse.model_validate(row) for row in rows]


def find_document(db: Client, user: CurrentUser, document_id: UUID) -> dict:
    """The one access check, shared by get, download and delete."""
    with handle_errors():
        row = repository.get_document(db, user.organization_id, document_id)

    hidden = row is not None and row["status"] != "ready" and user.role not in MANAGER_ROLES
    if row is None or hidden:
        # Same answer for "missing" and "another organisation's".
        raise NotFoundError("Document not found")
    return row


def get_document(db: Client, user: CurrentUser, document_id: UUID) -> DocumentResponse:
    return DocumentResponse.model_validate(find_document(db, user, document_id))


def get_download_url(db: Client, user: CurrentUser, document_id: UUID) -> DownloadResponse:
    row = find_document(db, user, document_id)
    if row["status"] != "ready":
        raise ConflictError("This document is not available for download")

    with handle_errors():
        url = repository.create_download_url(
            db, row["storage_path"], SIGNED_URL_SECONDS, row["file_name"]
        )
    return DownloadResponse(url=url, expires_in=SIGNED_URL_SECONDS)


def delete_document(db: Client, user: CurrentUser, document_id: UUID) -> None:
    require_manager(user)
    row = find_document(db, user, document_id)

    with handle_errors():
        # Hide it first, so a half-deleted document is never downloaded or searched.
        if repository.set_status(db, user.organization_id, document_id, "deleting") is None:
            raise NotFoundError("Document not found")
        repository.remove_file(db, row["storage_path"])
        repository.delete_document(db, user.organization_id, document_id)

def preview_chunks(
    db: Client, user: CurrentUser, document_id: UUID, limit: int, offset: int
) -> DocumentChunksResponse:
    """Extract a ready document without writing to metadata, Storage or an index."""
    row = find_document(db, user, document_id)
    if row["status"] != "ready":
        raise ConflictError("This document is not available for processing")

    # The path and MIME type come from trusted, organization-scoped metadata,
    # not from a user-supplied path or URL.
    with handle_errors():
        content = repository.download_file(db, row["storage_path"])
    if len(content) > MAX_FILE_BYTES:
        raise FileTooLargeError("The file is larger than 10 MB")
    if len(content) != row["size_bytes"]:
        raise ServiceUnavailableError("Stored file size does not match document metadata")

    pages = processing.extract_pages(content, row["mime_type"])
    chunks = processing.chunk_pages(pages)

    return DocumentChunksResponse(
        document_id=document_id,
        file_name=row["file_name"],
        page_count=len(pages) if row["mime_type"] == "application/pdf" else None,
        pages_without_text=[
            page.page_number for page in pages
            if page.page_number is not None and not page.text
        ],
        chunk_size=processing.CHUNK_SIZE,
        chunk_overlap=processing.CHUNK_OVERLAP,
        total_chunks=len(chunks),
        limit=limit,
        offset=offset,
        chunks=chunks[offset:offset + limit],
    )
