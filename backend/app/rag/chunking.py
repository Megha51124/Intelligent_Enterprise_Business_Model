"""Token-aware windows with source offsets in normalized PDF/TXT text."""

from app.documents.processing import (
    ExtractedPage, NoExtractableTextError, ProcessingLimitError,
)
from app.rag.embeddings import Encoder, MAX_CONTENT_TOKENS
from app.rag.schemas import TokenChunk

CHUNK_TOKENS = 200
OVERLAP_TOKENS = 40
MAX_INDEX_CHUNKS = 256
MAX_CHUNK_CHARACTERS = 4096


def chunk_for_index(
    pages: list[ExtractedPage],
    encoder: Encoder,
    chunk_tokens: int = CHUNK_TOKENS,
    overlap_tokens: int = OVERLAP_TOKENS,
) -> list[TokenChunk]:
    """Build page-local chunks using real tokenizer offsets, not word counts."""
    if not 0 <= overlap_tokens < chunk_tokens <= MAX_CONTENT_TOKENS:
        raise ValueError("Require 0 <= overlap < chunk size <= model token budget")

    chunks = []
    for page in pages:
        if not page.text:
            continue
        offsets = encoder.token_offsets(page.text)
        start = 0
        while start < len(offsets):
            end = min(start + chunk_tokens, len(offsets))
            # At page boundaries retain leading/trailing normalized text.
            # Re-tokenizing a substring can change its subword segmentation.
            # If needed shorten the window and measure the actual payload again.
            while end > start:
                start_char = 0 if start == 0 else offsets[start][0]
                end_char = len(page.text) if end == len(offsets) else offsets[end - 1][1]
                text = page.text[start_char:end_char]
                if len(text) <= MAX_CHUNK_CHARACTERS and text:
                    token_count = encoder.token_count(text)
                    if 1 <= token_count <= chunk_tokens:
                        break
                end -= 1
            else:
                raise ProcessingLimitError("A text segment cannot fit the model token budget")

            if len(chunks) >= MAX_INDEX_CHUNKS:
                raise ProcessingLimitError(
                    f"Indexing is limited to {MAX_INDEX_CHUNKS} chunks per document"
                )
            chunks.append(TokenChunk(
                chunk_index=len(chunks),
                page_number=page.page_number,
                start_char=start_char,
                end_char=end_char,
                text=text,
                token_count=token_count,
            ))
            if end == len(offsets):
                break
            # Shortened windows must still make progress, even if shorter
            # than the requested overlap.
            start = max(start + 1, end - overlap_tokens)

    if not chunks:
        raise NoExtractableTextError("No tokenizable text found")
    return chunks
