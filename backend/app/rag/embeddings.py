"""Local, lazy-loaded Sentence Transformers encoder. Owner: Megha."""

import logging
import math
from threading import Lock
from typing import Protocol

from app.core.errors import AppError, ServiceUnavailableError

logger = logging.getLogger(__name__)

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DIMENSION = 384
MAX_SEQUENCE_TOKENS = 256
MAX_CONTENT_TOKENS = 254  # [CLS] and [SEP] occupy the other two slots.
BATCH_SIZE = 16


class QueryTooLongError(AppError):
    status_code = 422
    code = "query_too_long"


class Encoder(Protocol):
    def token_offsets(self, text: str) -> list[tuple[int, int]]: ...
    def token_count(self, text: str) -> int: ...
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class SentenceEncoder:
    """Use the same tokenizer and encoder for indexing and query embeddings."""

    def __init__(self):
        # Optional heavy package: Liza's base/ML install and mocked tests still
        # work without torch or the model. Import only when a RAG route runs.
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            MODEL_ID,
            revision=MODEL_REVISION,
            device="cpu",
            trust_remote_code=False,
            model_kwargs={"use_safetensors": True},
        )
        self.tokenizer = self.model.tokenizer
        self._lock = Lock()
        if (
            not self.tokenizer.is_fast
            or self.model.get_sentence_embedding_dimension() != DIMENSION
            or self.model.max_seq_length != MAX_SEQUENCE_TOKENS
            or self.tokenizer.num_special_tokens_to_add(pair=False) != 2
        ):
            raise RuntimeError("Unexpected tokenizer or model configuration")

    def token_offsets(self, text: str) -> list[tuple[int, int]]:
        with self._lock:
            encoded = self.tokenizer(
                text,
                add_special_tokens=False,
                return_offsets_mapping=True,
                truncation=False,
                verbose=False,
            )
        return [(int(start), int(end)) for start, end in encoded["offset_mapping"]]

    def token_count(self, text: str) -> int:
        with self._lock:
            encoded = self.tokenizer(
                text, add_special_tokens=False, truncation=False, verbose=False
            )
        return len(encoded["input_ids"])

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Never allow the library to silently truncate an input.
        for text in texts:
            count = self.token_count(text)
            if not 1 <= count <= MAX_CONTENT_TOKENS:
                raise ValueError("Text exceeds the encoder token budget")
        with self._lock:
            result = self.model.encode(
                texts,
                batch_size=BATCH_SIZE,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        return result.tolist()


_encoder: Encoder | None = None
_load_lock = Lock()


def get_encoder() -> Encoder:
    """Load once per process, not on every request or at app startup."""
    global _encoder
    with _load_lock:
        if _encoder is None:
            try:
                _encoder = SentenceEncoder()
            except Exception as exc:
                logger.warning("Embedding model could not load (%s)", type(exc).__name__)
                raise ServiceUnavailableError(
                    "Embedding model unavailable; install requirements-rag.txt and warm up the model"
                ) from None
        return _encoder


def embed_texts(encoder: Encoder, texts: list[str]) -> list[list[float]]:
    """Check vector count, shape, finite values and unit length before SQL."""
    try:
        vectors = encoder.embed(texts)
        if len(vectors) != len(texts):
            raise ValueError("Embedding count mismatch")
        result = []
        for vector in vectors:
            if len(vector) != DIMENSION:
                raise ValueError("Embedding dimension mismatch")
            values = [float(value) for value in vector]
            if not all(math.isfinite(value) for value in values):
                raise ValueError("Nonfinite embedding")
            norm = math.sqrt(sum(value * value for value in values))
            if not math.isclose(norm, 1.0, rel_tol=0.01):
                raise ValueError("Embedding is not normalized")
            result.append(values)
        return result
    except Exception as exc:
        logger.warning("Embedding generation failed (%s)", type(exc).__name__)
        raise ServiceUnavailableError("Embedding generation failed") from None
