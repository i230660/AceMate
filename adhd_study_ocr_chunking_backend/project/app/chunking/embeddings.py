# Local MiniLM sentence embeddings for finding topic changes

from __future__ import annotations

from functools import lru_cache
from typing import List

import numpy as np

_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


# Load the embedding model once, on first use
@lru_cache(maxsize=1)
def _get_model():
    # Imported here so modules that never embed don't need torch
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(_MODEL_NAME)


# Embed sentences as 384-dim vectors
def embed_sentences(sentences: List[str]) -> np.ndarray:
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


# Cosine similarity of two vectors
def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    norm_a = np.linalg.norm(vec_a)
    norm_b = np.linalg.norm(vec_b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


# Similarity of each sentence to the next one
def adjacent_similarities(embeddings: np.ndarray) -> List[float]:
    if len(embeddings) < 2:
        return []
    return [
        cosine_similarity(embeddings[i], embeddings[i + 1])
        for i in range(len(embeddings) - 1)
    ]
