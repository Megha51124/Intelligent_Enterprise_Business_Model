"""Pydantic validation and metadata for document indexing and retrieval."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.documents.schemas import TextChunk


class TokenChunk(TextChunk):
    token_count: int = Field(ge=1, le=254)


class IndexResponse(BaseModel):
    document_id: UUID
    index_status: Literal["indexed"] = "indexed"
    chunk_count: int
    embedding_model: str
    embedding_revision: str
    embedding_dimensions: int


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(min_length=1, max_length=2048)
    top_k: int = Field(default=5, ge=1, le=20)
    min_similarity: float = Field(default=0.30, ge=-1.0, le=1.0, allow_inf_nan=False)
    document_id: UUID | None = None


class SearchHit(TokenChunk):
    document_id: UUID
    file_name: str
    similarity: float = Field(ge=-1.0, le=1.0)


class SearchResponse(BaseModel):
    query: str
    embedding_model: str
    embedding_revision: str
    total_matches: int
    matches: list[SearchHit]
