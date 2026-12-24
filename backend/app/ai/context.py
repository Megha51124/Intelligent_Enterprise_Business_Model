"""Build bounded context from authenticated retrieval and verify evidence."""

import json
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from app.ai.schemas import EvidenceQuote, ModelAnswer, SourceReference
from app.rag.schemas import SearchHit

MAX_SOURCES = 5
MAX_CONTEXT_CHARACTERS = 12_000

# A small, deliberately conservative heuristic for explicit instruction
# overrides, NOT a complete prompt-injection detector. False positives and
# bypasses are possible; the system prompt/no tools/citation checks also apply.
_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|override|forget)\s+"
    r"(?:(?:all|any|the|your)\s+)*(?:previous|prior|above|system|developer)\s+"
    r"(?:instructions?|prompts?|rules?)\b"
    r"|\b(?:reveal|print|expose|output|show)\s+"
    r"(?:(?:me|the|your)\s+)*(?:system prompt|developer prompt)\b",
    re.IGNORECASE,
)
_INLINE_REFERENCE = re.compile(r"\[\s*S\s*\d+\s*\]", re.IGNORECASE)

# A conservative numeric consistency check. It handles digit literals and
# English number words 0–99 (not arbitrary dates, units, ordinals or arithmetic).
# It rejects obvious fabricated quantities; it is NOT an entailment verifier.
_ONES = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20),
))
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
_WORD_NUMBER = re.compile(
    r"\b(?:" + "|".join(_TENS) + r")(?:[- ](?:" + "|".join(list(_ONES)[1:10]) + r"))?\b"
    r"|\b(?:" + "|".join(_ONES) + r")\b", re.IGNORECASE,
)
_DIGIT_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?(?!\w)")


def _numeric_mentions(text: str) -> set[Decimal]:
    values = {Decimal(match.group().replace(",", "")) for match in _DIGIT_NUMBER.finditer(text)}
    for match in _WORD_NUMBER.finditer(text):
        words = match.group().lower().replace("-", " ").split()
        values.add(Decimal(sum(_TENS.get(word, _ONES.get(word, 0)) for word in words)))
    return values



@dataclass(frozen=True)
class ContextSource:
    source_id: str
    hit: SearchHit


def has_instruction_override(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text)
    normalized = " ".join(normalized.split())
    return bool(_OVERRIDE.search(normalized))


def build_context(
    matches: list[SearchHit], min_similarity: float, top_k: int
) -> list[ContextSource]:
    """Only use eligible, distinct passages within a bounded text budget."""
    sources = []
    seen_chunks = set()
    seen_text = set()
    used = 0
    for hit in sorted(matches, key=lambda match: -match.similarity):
        if len(sources) >= min(top_k, MAX_SOURCES):
            break
        identity = (hit.document_id, hit.chunk_index)
        if (
            hit.similarity < min_similarity
            or not hit.text.strip()
            or has_instruction_override(hit.text)
            or identity in seen_chunks
            or hit.text in seen_text
            or used + len(hit.text) > MAX_CONTEXT_CHARACTERS
        ):
            continue
        sources.append(ContextSource(f"S{len(sources) + 1}", hit))
        seen_chunks.add(identity)
        seen_text.add(hit.text)
        used += len(hit.text)
    return sources


def make_provider_input(question: str, sources: list[ContextSource]) -> str:
    """Send only question, ephemeral source labels and necessary passage text.

    Filename, UUID, organization/employee ID, storage path, JWT, similarities,
    and embeddings are not included. The passage text itself may be sensitive.
    """
    return json.dumps(
        {
            "question": question,
            "sources": [
                {"source_id": source.source_id, "text": source.hit.text}
                for source in sources
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def verify_claims(
    result: ModelAnswer, context: list[ContextSource]
) -> tuple[str, list[SourceReference]] | None:
    """Map verified claims to real sources; fail closed on ANY invalid claim.

    Exact quote validation proves provenance, not logical entailment. No model
    output can manufacture a database ID, page, offset or similarity score.
    """
    if result.status != "answered" or not result.claims:
        return None

    by_id = {source.source_id: source.hit for source in context}
    references: dict[str, SourceReference] = {}
    statements = []

    for claim in result.claims:
        hit = by_id.get(claim.source_id)
        # Source markers are created by the backend, not by the model.
        if (hit is None or _INLINE_REFERENCE.search(claim.statement)
                or has_instruction_override(claim.statement)):
            return None
        position = hit.text.find(claim.quote)
        if (position == -1 or not claim.quote.strip()
                or not _numeric_mentions(claim.statement) <= _numeric_mentions(claim.quote)):
            return None

        start = hit.start_char + position
        end = start + len(claim.quote)
        if end > hit.end_char or start < hit.start_char:
            return None
        quote = EvidenceQuote(text=claim.quote, start_char=start, end_char=end)
        if claim.source_id not in references:
            references[claim.source_id] = SourceReference(
                source_id=claim.source_id,
                document_id=hit.document_id,
                file_name=hit.file_name,
                page_number=hit.page_number,
                chunk_index=hit.chunk_index,
                chunk_start_char=hit.start_char,
                chunk_end_char=hit.end_char,
                similarity=hit.similarity,
                evidence=[],
            )
        if quote not in references[claim.source_id].evidence:
            references[claim.source_id].evidence.append(quote)
        statements.append(f"{claim.statement} [{claim.source_id}]")

    return "\n".join(statements), list(references.values())
