"""Question answering: reuse Module 7 retrieval, call Gemini, verify sources."""

from pydantic import ValidationError
from supabase import Client

from app.ai import context, gemini
from app.ai.schemas import AskRequest, AskResponse, InsufficientReason, ModelAnswer
from app.core.auth import CurrentUser
from app.core.config import Settings
from app.documents.processing import normalize_text
from app.rag import embeddings, service as retrieval
from app.rag.schemas import SearchRequest

MAX_MODEL_JSON_CHARACTERS = 20_000
ABSTENTION = "I could not find enough verified evidence in your organization's indexed documents to answer this question."


def _abstain(
    question: str,
    reason: InsufficientReason,
    retrieved_count: int = 0,
    context_source_count: int = 0,
    generation_model: str | None = None,
    served_model: str | None = None,
) -> AskResponse:
    return AskResponse(
        question=question,
        status="insufficient_evidence",
        answer=ABSTENTION,
        reason=reason,
        generation_model=generation_model,
        served_model=served_model,
        embedding_model=embeddings.MODEL_ID,
        embedding_revision=embeddings.MODEL_REVISION,
        retrieved_count=retrieved_count,
        context_source_count=context_source_count,
        sources=[],
    )


def ask(
    db: Client, user: CurrentUser, settings: Settings, payload: AskRequest
) -> AskResponse:
    question = normalize_text(payload.question)
    if not question:
        raise embeddings.QueryTooLongError("Question must contain 1 to 254 model tokens")

    # High-confidence instruction-override patterns are rejected before using
    # the database or provider. This only catches obvious attempts.
    if context.has_instruction_override(question):
        return _abstain(question, "instruction_override")

    retrieved = retrieval.search_documents(
        db,
        user,
        SearchRequest(
            query=question,
            top_k=payload.top_k,
            min_similarity=payload.min_similarity,
            document_id=payload.document_id,
        ),
    )
    sources = context.build_context(
        retrieved.matches, payload.min_similarity, payload.top_k
    )
    if not sources:
        # Important: zero Gemini calls (and zero provider charges) here.
        return _abstain(question, "no_relevant_context", len(retrieved.matches))

    generation = gemini.generate(settings, context.make_provider_input(question, sources))
    fallback = {
        "retrieved_count": len(retrieved.matches),
        "context_source_count": len(sources),
        "generation_model": settings.gemini_model,
        "served_model": generation.served_model,
    }
    if not generation.raw_json or len(generation.raw_json) > MAX_MODEL_JSON_CHARACTERS:
        return _abstain(question, "unverified_model_output", **fallback)
    try:
        parsed = ModelAnswer.model_validate_json(generation.raw_json)
    except (ValidationError, ValueError, TypeError):
        return _abstain(question, "unverified_model_output", **fallback)

    if parsed.status == "insufficient_evidence":
        # The backend supplies its own safe abstention text, never model text.
        return _abstain(question, "model_insufficient_evidence", **fallback)

    verified = context.verify_claims(parsed, sources)
    if verified is None:
        return _abstain(question, "unverified_model_output", **fallback)

    answer, references = verified
    return AskResponse(
        question=question,
        status="answered",
        answer=answer,
        embedding_model=embeddings.MODEL_ID,
        embedding_revision=embeddings.MODEL_REVISION,
        sources=references,
        **fallback,
    )
