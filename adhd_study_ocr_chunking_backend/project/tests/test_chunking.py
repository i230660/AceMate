"""
Chunking tests use a fake embedding function instead of the real MiniLM
model so the test suite runs fast and fully offline. The fake embedder maps
each sentence to a one-hot-ish vector based on which "topic" it belongs to
(sentences are written so the topic is obvious from a keyword), which lets
us deterministically control similarity between sentences without needing
network access to download model weights.

The real embedding path (app.chunking.embeddings.embed_sentences with the
actual all-MiniLM-L6-v2 model) is exercised by test_embeddings_smoke.py,
which is skipped automatically if the model cannot be downloaded/loaded.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.chunking import chunker
from app.chunking.chunker import (
    generate_chunks,
    generate_title,
    group_sentences,
    segment_sentences,
)

_CLUSTERS = {
    "biology": ["photosynthesis", "chlorophyll", "roots", "glucose"],
    "geology": ["volcano", "magma"],
}
_CLUSTER_DIM = {"biology": 0, "geology": 1}
_KEYWORD_DIM = {
    word: 2 + i
    for i, word in enumerate(w for words in _CLUSTERS.values() for w in words)
}
_VECTOR_SIZE = 2 + len(_KEYWORD_DIM)
_JITTER = 0.5  # within-cluster sentences are similar but not identical


def _fake_embed(sentences):
    """
    Deterministic stand-in for real sentence embeddings: sentences whose
    keyword belongs to the same cluster (e.g. "photosynthesis" and
    "chlorophyll" are both biology terms) get vectors that are close but not
    identical (high cosine similarity); sentences from different clusters
    get near-orthogonal vectors (low cosine similarity). This mimics how a
    real embedding model relates topically-similar-but-differently-worded
    sentences, which a pure keyword one-hot cannot.
    """
    vectors = np.zeros((len(sentences), _VECTOR_SIZE), dtype=np.float32)
    for i, sentence in enumerate(sentences):
        lowered = sentence.lower()
        cluster = None
        keyword = None
        for cluster_name, words in _CLUSTERS.items():
            for word in words:
                if word in lowered:
                    cluster = cluster_name
                    keyword = word
                    break
            if cluster:
                break
        if cluster is None:
            # Unrecognized sentence: give it its own unique, unrelated axis.
            vectors[i, (2 + len(_KEYWORD_DIM) + i) % _VECTOR_SIZE] = 1.0
            continue
        vectors[i, _CLUSTER_DIM[cluster]] = 1.0
        vectors[i, _KEYWORD_DIM[keyword]] = _JITTER
    return vectors


@pytest.fixture(autouse=True)
def _patch_embeddings(monkeypatch):
    monkeypatch.setattr(chunker, "embed_sentences", _fake_embed)


def test_short_paragraph_produces_at_least_one_chunk():
    text = "Photosynthesis is the process by which green plants convert light into energy."
    result = generate_chunks(text)
    assert len(result.chunks) >= 1
    assert result.chunks[0].content


def test_long_text_with_two_topics_splits_into_multiple_chunks():
    text = (
        "Photosynthesis is the process by which green plants convert light energy into chemical energy. "
        "Chlorophyll absorbs sunlight and provides the energy required for the reaction. "
        "A volcano is an opening in the Earth's crust that allows molten rock to escape. "
        "Magma rises through the volcano and is released as lava during an eruption."
    )
    result = generate_chunks(text)
    assert len(result.chunks) >= 2


def test_related_sentences_tend_to_remain_together():
    text = (
        "Photosynthesis is the process by which green plants convert light energy into chemical energy. "
        "Chlorophyll absorbs sunlight and provides the energy required for the reaction. "
        "A volcano is an opening in the Earth's crust that allows molten rock to escape."
    )
    result = generate_chunks(text)
    photosynthesis_chunk = next(
        c for c in result.chunks if "photosynthesis" in c.content.lower()
    )
    assert "chlorophyll" in photosynthesis_chunk.content.lower()


def test_unrelated_topics_can_be_separated():
    text = (
        "Photosynthesis is the process by which green plants convert light energy into chemical energy. "
        "A volcano is an opening in the Earth's crust that allows molten rock to escape."
    )
    result = generate_chunks(text)
    contents = [c.content.lower() for c in result.chunks]
    assert not any("photosynthesis" in c and "volcano" in c for c in contents)


def test_no_chunk_becomes_excessively_large():
    # All sentences share the same fake topic vector (no semantic boundary),
    # so size limits alone must keep chunks bounded.
    sentence = "Plants take in carbon dioxide from the atmosphere and water through their roots system today"
    sentences = [sentence] * 10
    embeddings = _fake_embed(sentences)
    groups = group_sentences(sentences, embeddings, max_words=40, max_sentences=3)
    for group in groups:
        assert len(group) <= 3
        total_words = sum(len(sentences[i].split()) for i in group)
        assert total_words <= 40 + len(sentence.split())  # allow the group's own sentence size


def test_empty_text_is_handled_correctly():
    result = generate_chunks("")
    assert result.chunks == []
    assert result.source_text == ""

    result_whitespace = generate_chunks("   \n\n  ")
    assert result_whitespace.chunks == []


def test_heading_becomes_chunk_title():
    text = "THE RESPIRATORY SYSTEM\nThe respiratory system is responsible for breathing."
    result = generate_chunks(text)
    assert result.chunks[0].title == "THE RESPIRATORY SYSTEM"


def test_segment_sentences_flags_headings_separately():
    text = "THE RESPIRATORY SYSTEM\nThe respiratory system is responsible for breathing."
    sentences = segment_sentences(text)
    assert sentences[0].is_heading is True
    assert sentences[1].is_heading is False


def test_generate_title_uses_subject_before_linking_verb():
    title = generate_title("Photosynthesis is the process by which plants make food.")
    assert title == "Photosynthesis"


def test_generate_title_falls_back_to_first_words_without_linking_verb():
    title = generate_title("Chlorophyll absorbs sunlight and provides the energy required.")
    assert title.lower().startswith("chlorophyll absorbs")
