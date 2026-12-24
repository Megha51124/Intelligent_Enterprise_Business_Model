"""Response schemas for documents."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    """Document metadata. The storage path is deliberately not exposed."""

    id: UUID
    file_name: str
    mime_type: str
    size_bytes: int
    status: Literal["uploading", "ready", "deleting"]
    index_status: Literal["pending", "processing", "indexed", "failed"]
    uploaded_by: UUID
    created_at: datetime


class DownloadResponse(BaseModel):
    url: str
    expires_in: int
