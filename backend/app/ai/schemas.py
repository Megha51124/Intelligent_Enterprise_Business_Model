"""Module 8 request, model-output and API-response contracts."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=2048)
    top_k: int = Field(default=5, ge=1, le=10)
    min_similarity: float = Field(default=0.20, ge=0.10, le=1.0, allow_inf_nan=False)
    document_id: UUID | None = None


class ModelClaim(BaseModel):
    """Untrusted structured model output. Never expose it without validation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)

    statement: str = Field(min_length=1, max_length=400)
    source_id: str = Field(min_length=2, max_length=8)
    quote: str = Field(min_length=4, max_length=500)


class ModelAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["answered", "insufficient_evidence"]
    claims: list[ModelClaim] = Field(max_length=5)


class EvidenceQuote(BaseModel):
    text: str
    start_char: int
    end_char: int


class SourceReference(BaseModel):
    source_id: str
    document_id: UUID
    file_name: str
    page_number: int | None
    chunk_index: int
    chunk_start_char: int
    chunk_end_char: int
    similarity: float
    evidence: list[EvidenceQuote]


InsufficientReason = Literal[
    "instruction_override", "no_relevant_context",
    "model_insufficient_evidence", "unverified_model_output",
]


class AskResponse(BaseModel):
    question: str
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    reason: InsufficientReason | None = None
    generation_model: str | None = None
    served_model: str | None = None
    embedding_model: str
    embedding_revision: str
    retrieved_count: int
    context_source_count: int
    sources: list[SourceReference]
