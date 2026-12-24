"""Database and Storage calls for documents. No business rules here."""

from uuid import UUID

from supabase import Client

BUCKET = "documents"

COLUMNS = (
    "id, organization_id, uploaded_by, file_name, storage_path, "
    "mime_type, size_bytes, status, index_status, created_at"
)


# Metadata (PostgreSQL) -------------------------------------------------------

def insert_document(db: Client, row: dict) -> dict | None:
    response = db.table("documents").insert(row).execute()
    return response.data[0] if response.data else None


def list_documents(
    db: Client, organization_id: UUID, ready_only: bool, limit: int, offset: int
) -> list[dict]:
    query = (
        db.table("documents")
        .select(COLUMNS)
        .eq("organization_id", str(organization_id))
    )
    if ready_only:
        query = query.eq("status", "ready")

    return (
        query.order("created_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
        .data
    )


def get_document(db: Client, organization_id: UUID, document_id: UUID) -> dict | None:
    response = (
        db.table("documents")
        .select(COLUMNS)
        .eq("organization_id", str(organization_id))
        .eq("id", str(document_id))
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else None


def set_status(
    db: Client, organization_id: UUID, document_id: UUID, status: str
) -> dict | None:
    response = (
        db.table("documents")
        .update({"status": status})
        .eq("organization_id", str(organization_id))
        .eq("id", str(document_id))
        .execute()
    )
    return response.data[0] if response.data else None


def delete_document(db: Client, organization_id: UUID, document_id: UUID) -> None:
    (
        db.table("documents")
        .delete()
        .eq("organization_id", str(organization_id))
        .eq("id", str(document_id))
        .execute()
    )


# Files (Supabase Storage) ----------------------------------------------------

def upload_file(db: Client, path: str, content: bytes, mime_type: str) -> None:
    # Upsert is off by default, so an existing file is never overwritten.
    db.storage.from_(BUCKET).upload(path, content, {"content-type": mime_type})


def remove_file(db: Client, path: str) -> None:
    """Removing a file that is already gone succeeds, so retries are safe."""
    db.storage.from_(BUCKET).remove([path])


def create_download_url(db: Client, path: str, expires_in: int, file_name: str) -> str:
    result = db.storage.from_(BUCKET).create_signed_url(
        path, expires_in, {"download": file_name}
    )
    return result["signedURL"]


def download_file(db: Client, path: str) -> bytes:
    """Download private bytes using the existing JWT-scoped Storage client."""
    return db.storage.from_(BUCKET).download(path)
