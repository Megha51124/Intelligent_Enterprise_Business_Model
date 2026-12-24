"""RPC calls only. The database derives organization from the caller's JWT."""

import json
from uuid import UUID

from supabase import Client


def claim_index(db: Client, document_id: UUID, run_id: UUID) -> bool:
    return db.rpc("begin_document_index", {
        "p_document_id": str(document_id),
        "p_run_id": str(run_id),
    }).execute().data is True


def finish_index(db: Client, document_id: UUID, run_id: UUID, chunks: list[dict]) -> int:
    result = db.rpc("finish_document_index", {
        "p_document_id": str(document_id),
        "p_run_id": str(run_id),
        "p_chunks": chunks,
    }).execute()
    return result.data


def fail_index(db: Client, document_id: UUID, run_id: UUID) -> bool:
    return db.rpc("fail_document_index", {
        "p_document_id": str(document_id),
        "p_run_id": str(run_id),
    }).execute().data is True


def match_chunks(
    db: Client, query_embedding: list[float], top_k: int,
    min_similarity: float, document_id: UUID | None,
) -> list[dict]:
    # pgvector's textual input format is [x,y,...]. PostgREST casts this to
    # extensions.vector. Do NOT use a service-role client.
    return db.rpc("match_document_chunks", {
        "p_query_embedding": json.dumps(query_embedding, allow_nan=False),
        "p_match_count": top_k,
        "p_min_similarity": min_similarity,
        "p_document_id": str(document_id) if document_id else None,
    }).execute().data
