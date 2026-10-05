"""
Sentence embedding model used to measure semantic similarity between
adjacent sentences for concept-boundary detection.

Model: sentence-transformers/all-MiniLM-L6-v2
  - Small (~80MB), fast on CPU, no GPU required.
  - Produces 384-dim embeddings that work well with cosine similarity for
    short educational sentences.
  - Runs fully locally after the first download (no paid API calls).

The model is loaded lazily and cached as a module-level singleton so the
(relatively expensive) load only happens once per process, not once per
request.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

import numpy as np

_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def _get_model():
    # Imported lazily so importing this module (and the rest of the chunking
    # package) doesn't require torch/sentence-transformers unless embeddings
    # are actually needed (keeps unit tests for other layers lightweight).
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(_MODEL_NAME)


def embed_sentences(sentences: List[str]) -> np.ndarray:
    """
    Embed a list of sentences.

    Returns
    -------
    np.ndarray of shape (len(sentences), 384)
    """
    if not sentences:
        return np.zeros((0, 384), dtype=np.float32)

    model = _get_model()
    embeddings = model.encode(
        sentences,
        convert_to_numpy=True,
        normalize_embeddings=True,  # so dot product == cosine similarity
        show_progress_bar=False,
    )
    return embeddings


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """
    Cosine similarity between two already-normalized embedding vectors.
    Falls back to explicit normalization if vectors aren't unit length.
    """
    norm_a = np.linalg.norm(vec_a)
    norm_b = np.linalg.norm(vec_b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


def adjacent_similarities(embeddings: np.ndarray) -> List[float]:
    """
    Cosine similarity between every pair of adjacent embeddings.

    Returns a list of length len(embeddings) - 1 (empty if fewer than 2).
    """
    if len(embeddings) < 2:
        return []
    return [
        cosine_similarity(embeddings[i], embeddings[i + 1])
        for i in range(len(embeddings) - 1)
    ]
