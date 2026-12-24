"""Module 6: pure text extraction, normalization and chunking.

No HTTP, Storage, database, embedding model or global mutable state. Module 7
can reuse the same extraction functions with its model-specific tokenizer.
"""

import logging
import re
import unicodedata
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader

from app.core.errors import AppError
from app.documents.schemas import TextChunk

logger = logging.getLogger(__name__)

MAX_PDF_PAGES = 200
MAX_EXTRACTED_CHARACTERS = 1_000_000
CHUNK_SIZE = 800
CHUNK_OVERLAP = 120


class DocumentProcessingError(AppError):
    status_code = 422
    code = "document_processing_error"


class NoExtractableTextError(DocumentProcessingError):
    code = "no_extractable_text"


class ProcessingLimitError(DocumentProcessingError):
    code = "processing_limit_exceeded"


@dataclass(frozen=True)
class ExtractedPage:
    """A normalized PDF page, or one unpaginated TXT section."""

    page_number: int | None
    text: str


def normalize_text(text: str) -> str:
    """Preserve words, punctuation, case and Unicode; collapse whitespace."""
    text = unicodedata.normalize("NFC", text)
    # Replace controls with spaces rather than joining adjacent words.
    text = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", text)
    return " ".join(text.split())


def _check_character_limit(count: int) -> None:
    if count > MAX_EXTRACTED_CHARACTERS:
        raise ProcessingLimitError(
            f"Document processing supports at most {MAX_EXTRACTED_CHARACTERS:,} text characters"
        )


def _extract_txt(content: bytes) -> list[ExtractedPage]:
    try:
        raw = content.decode("utf-8-sig")  # also accepts normal UTF-8
    except UnicodeDecodeError:
        raise DocumentProcessingError("Text files must be UTF-8") from None
    if "\x00" in raw:
        raise DocumentProcessingError("The file is not a valid text file")
    _check_character_limit(len(raw))
    normalized = normalize_text(raw)
    _check_character_limit(len(normalized))
    # TXT has no physical page numbers.
    return [ExtractedPage(None, normalized)]


def _extract_pdf(content: bytes) -> list[ExtractedPage]:
    if not content.startswith(b"%PDF-"):
        raise DocumentProcessingError("The file is not a valid PDF")
    pages = []
    raw_count = 0
    normalized_count = 0

    # Treat parser failures from untrusted PDF bytes as a controlled error.
    # Do not return parser internals or document content to the client.
    try:
        with BytesIO(content) as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted:
                raise DocumentProcessingError("Encrypted PDFs are not supported")
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ProcessingLimitError(
                    f"Document processing supports PDFs of at most {MAX_PDF_PAGES} pages"
                )

            for page_number, page in enumerate(reader.pages, start=1):
                raw = page.extract_text() or ""
                raw_count += len(raw)
                _check_character_limit(raw_count)
                normalized = normalize_text(raw)
                normalized_count += len(normalized)
                _check_character_limit(normalized_count)
                # Keep blank pages so page references remain accurate.
                pages.append(ExtractedPage(page_number, normalized))
    except DocumentProcessingError:
        raise
    except Exception as error:
        logger.warning("PDF extraction failed (%s)", type(error).__name__)
        raise DocumentProcessingError("PDF text extraction failed; check that the PDF is valid") from None

    return pages


def extract_pages(content: bytes, mime_type: str) -> list[ExtractedPage]:
    """Extract normalized text, retaining the source PDF page numbers."""
    if not content:
        raise DocumentProcessingError("The document is empty")
    if mime_type == "text/plain":
        pages = _extract_txt(content)
    elif mime_type == "application/pdf":
        pages = _extract_pdf(content)
    else:
        raise DocumentProcessingError("Only PDF and UTF-8 TXT files can be processed")

    if not any(page.text for page in pages):
        raise NoExtractableTextError(
            "No extractable text found; the document may be blank or scanned (OCR is not supported)"
        )
    return pages


def chunk_pages(
    pages: list[ExtractedPage],
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[TextChunk]:
    """Split normalized text into page-local, overlapping character windows.

    Chunk indexes are global and zero-based. Offsets are zero-based and
    relative to the normalized page/section; end_char is exclusive.
    """
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Require chunk_size > 0 and 0 <= overlap < chunk_size")

    chunks = []
    for page in pages:
        start = 0
        while start < len(page.text):
            end = min(start + chunk_size, len(page.text))
            chunks.append(TextChunk(
                chunk_index=len(chunks),
                page_number=page.page_number,
                start_char=start,
                end_char=end,
                text=page.text[start:end],
            ))
            if end == len(page.text):
                break
            start = end - overlap
    return chunks
