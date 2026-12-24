"""Index lifecycle, embedding generation and reusable semantic retrieval."""

import logging
from contextlib import contextmanager
from uuid import UUID, uuid4

import httpx
from supabase import Client, PostgrestAPIError

from app.core.auth import CurrentUser
from app.core.errors import AppError, ConflictError, ForbiddenError, ServiceUnavailableError
from app.documents import processing, repository as document_repo, service as document_service
from app.rag import chunking, embeddings, repository
from app.rag.schemas import IndexResponse, SearchHit, SearchRequest, SearchResponse

logger = logging.getLogger(__name__)


@contextmanager
def handle_rpc_errors():
    try:
        yield
    except PostgrestAPIError as exc:
        if exc.code == "42501":
            raise ForbiddenError("You do not have permission to do this") from None
        if exc.code == "55000":
            raise ConflictError("The index operation is no longer active") from None
        logger.warning("Vector database request failed (%s)", exc.code)
        raise ServiceUnavailableError("Vector database request failed; check Module 7 migration") from None
    except httpx.RequestError:
        raise ServiceUnavailableError("Cannot reach the vector database") from None


def index_document(db: Client, user: CurrentUser, document_id: UUID) -> IndexResponse:
    """Claim one run; atomically publish all chunks or mark the run failed."""
    document_service.require_manager(user)
    row = document_service.find_document(db, user, document_id)
    if row["status"] != "ready":
        raise ConflictError("This document is not available for indexing")

    run_id = uuid4()
    with handle_rpc_errors():
        if not repository.claim_index(db, document_id, run_id):
            raise ConflictError("Document is not ready or another index run is active")

    try:
        with document_service.handle_errors():
            content = document_repo.download_file(db, row["storage_path"])
        if len(content) > document_service.MAX_FILE_BYTES:
            raise document_service.FileTooLargeError("The file is larger than 10 MB")
        if len(content) != row["size_bytes"]:
            raise ServiceUnavailableError("Stored file size does not match document metadata")

        pages = processing.extract_pages(content, row["mime_type"])
        encoder = embeddings.get_encoder()
        try:
            chunks = chunking.chunk_for_index(pages, encoder)
        except AppError:
            raise
        except Exception:
            raise ServiceUnavailableError("Document tokenization failed") from None
        vectors = embeddings.embed_texts(encoder, [chunk.text for chunk in chunks])
        payload = [
            {**chunk.model_dump(), "embedding": vector}
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        with handle_rpc_errors():
            count = repository.finish_index(db, document_id, run_id, payload)
            if count != len(chunks):
                raise ServiceUnavailableError("Index completion could not be confirmed")
    except Exception:
        # Best effort. A lost response may mean the finish RPC committed;
        # fail_document_index only updates the same still-processing run.
        try:
            with handle_rpc_errors():
                repository.fail_index(db, document_id, run_id)
        except Exception:
            logger.warning("Could not record indexing failure for document %s", document_id)
        raise

    return IndexResponse(
        document_id=document_id,
        chunk_count=count,
        embedding_model=embeddings.MODEL_ID,
        embedding_revision=embeddings.MODEL_REVISION,
        embedding_dimensions=embeddings.DIMENSION,
    )


def search_documents(db: Client, user: CurrentUser, request: SearchRequest) -> SearchResponse:
    """Retrieve matches. Module 8 can call this service for RAG context."""
    query = processing.normalize_text(request.query)
    encoder = embeddings.get_encoder()
    try:
        count = encoder.token_count(query)
    except Exception:
        raise ServiceUnavailableError("Query tokenization failed") from None
    if not 1 <= count <= embeddings.MAX_CONTENT_TOKENS:
        raise embeddings.QueryTooLongError("Query must contain 1 to 254 model tokens")

    vector = embeddings.embed_texts(encoder, [query])[0]
    with handle_rpc_errors():
        rows = repository.match_chunks(
            db, vector, request.top_k, request.min_similarity, request.document_id
        )
    matches = [SearchHit.model_validate(row) for row in rows]
    return SearchResponse(
        query=query,
        embedding_model=embeddings.MODEL_ID,
        embedding_revision=embeddings.MODEL_REVISION,
        total_matches=len(matches),
        matches=matches,
    )
