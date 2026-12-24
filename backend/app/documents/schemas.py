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


class TextChunk(BaseModel):
    """Offsets refer to normalized text, not PDF byte positions."""

    chunk_index: int
    page_number: int | None
    start_char: int
    end_char: int
    text: str


class DocumentChunksResponse(BaseModel):
    """Paginated preview of the chunks; nothing is stored or indexed."""

    document_id: UUID
    file_name: str
    page_count: int | None
    pages_without_text: list[int]
    chunk_size: int
    chunk_overlap: int
    total_chunks: int
    limit: int
    offset: int
    chunks: list[TextChunk]
