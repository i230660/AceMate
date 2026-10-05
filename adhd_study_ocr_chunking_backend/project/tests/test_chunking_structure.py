"""
Chunk-grouping tests for educational structure.

These deliberately stub the embedding model with *identical* vectors, so
every adjacent similarity is 1.0 and no semantic boundary can ever fire.
Any split that still happens is therefore attributable to the structural
layer alone (task detection, headings, paragraphs, item numbers), which is
exactly what these tests are checking. Similarity-driven behaviour is
covered separately in test_chunking.py.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.chunking import chunker
from app.chunking.chunker import generate_chunks


def _identical_embeddings(sentences):
    """Every sentence maps to the same unit vector -> similarity 1.0."""
    vectors = np.zeros((len(sentences), 4), dtype=np.float32)
    vectors[:, 0] = 1.0
    return vectors


@pytest.fixture(autouse=True)
def _patch_embeddings(monkeypatch):
    monkeypatch.setattr(chunker, "embed_sentences", _identical_embeddings)


WATER_CYCLE = (
    "When the Sun heats water in oceans, lakes, and rivers, some of it changes "
    "from a liquid into water vapor. This process is called evaporation.\n"
    "\n"
    "Read the description above and write down the name of the process that "
    "occurs when liquid water changes into water vapor. Then give one example "
    "of where this process happens in nature.\n"
)


def _chunk_containing(result, needle):
    return next(c for c in result.chunks if needle.lower() in c.content.lower())


# --- Explanations and tasks are separate units -------------------------------

def test_explanation_and_its_task_are_separate_chunks():
    result = generate_chunks(WATER_CYCLE)
    explanation = _chunk_containing(result, "evaporation")
    assert "write down" not in explanation.content.lower()
    assert explanation.type == "concept"


def test_task_is_never_merged_into_the_explanation():
    result = generate_chunks(WATER_CYCLE)
    task = _chunk_containing(result, "write down")
    assert "the Sun heats water" not in task.content
    assert task.type == "task"


def test_multi_sentence_instruction_stays_one_chunk():
    result = generate_chunks(WATER_CYCLE)
    task = _chunk_containing(result, "write down")
    # Both halves of the instruction must live in the same chunk.
    assert "Then give one example" in task.content


def test_explanation_is_not_split_at_every_full_stop():
    text = (
        "Water vapor rises into the atmosphere where temperatures are usually "
        "lower. As the water vapor cools, it changes into tiny droplets of "
        "liquid water. These droplets gather around small particles in the "
        "atmosphere and form clouds. This process is known as condensation."
    )
    result = generate_chunks(text)
    assert len(result.chunks) == 1
    assert result.chunks[0].type == "concept"
    assert "condensation" in result.chunks[0].content.lower()


def test_coherent_explanation_may_exceed_the_old_word_guideline():
    # Six related sentences, >100 words: the old 100-word/4-sentence cap
    # would have cut this apart. Coherence now takes priority.
    text = (
        "The circulatory system moves blood around the body so that every "
        "cell receives what it needs to survive and function properly. "
        "The heart acts as a pump that pushes oxygenated blood out through "
        "the arteries towards the tissues that are waiting for it. "
        "Arteries branch into progressively smaller vessels until they "
        "become capillaries that are only one cell thick throughout. "
        "Oxygen and nutrients pass through those thin capillary walls into "
        "the surrounding cells that need them to release energy. "
        "Waste carbon dioxide moves the other way across the very same "
        "capillary walls and is carried away from those working cells. "
        "Deoxygenated blood then returns to the heart through the veins so "
        "that the whole journey can begin again without interruption."
    )
    result = generate_chunks(text)
    assert len(result.chunks) == 1
    assert result.chunks[0].word_count > 100


# --- Worksheet item numbering -------------------------------------------------

def test_item_number_does_not_become_its_own_chunk():
    text = (
        "Chlorophyll is the green pigment found inside chloroplasts.\n"
        "\n"
        "1. Name the green pigment that absorbs light energy in a leaf.\n"
    )
    result = generate_chunks(text)
    assert all(c.content.strip() not in {"1.", "1"} for c in result.chunks)
    assert all(c.word_count > 1 for c in result.chunks)


def test_separately_numbered_tasks_become_separate_chunks():
    text = (
        "1. Name the green pigment that absorbs light energy in a leaf.\n"
        "2. Describe what happens to a plant that loses its chlorophyll.\n"
    )
    result = generate_chunks(text)
    assert len(result.chunks) == 2
    assert all(c.type in {"task", "question"} for c in result.chunks)


# --- Types and titles ---------------------------------------------------------

def test_every_chunk_carries_a_type():
    result = generate_chunks(WATER_CYCLE)
    valid = {"concept", "task", "question", "definition", "example", "other"}
    assert result.chunks
    for chunk in result.chunks:
        assert chunk.type in valid


def test_type_is_present_in_serialized_output():
    result = generate_chunks(WATER_CYCLE)
    payload = result.to_dict()
    assert all("type" in chunk for chunk in payload["chunks"])


def test_concept_chunk_is_titled_by_the_term_it_names():
    result = generate_chunks(WATER_CYCLE)
    explanation = _chunk_containing(result, "evaporation")
    assert explanation.title == "Evaporation"


def test_task_is_titled_after_the_concept_it_belongs_to():
    result = generate_chunks(WATER_CYCLE)
    task = _chunk_containing(result, "write down")
    assert task.title == "Practice: Evaporation"


# --- Time estimates and reorder dependencies ----------------------------------

def test_every_chunk_carries_a_positive_time_estimate():
    result = generate_chunks(WATER_CYCLE)
    assert result.chunks
    for chunk in result.chunks:
        assert chunk.estimated_minutes >= 1.0


def test_task_depends_on_the_concept_it_belongs_to():
    result = generate_chunks(WATER_CYCLE)
    explanation = _chunk_containing(result, "evaporation")
    task = _chunk_containing(result, "write down")
    assert task.depends_on == [explanation.id]


def test_concept_chunk_has_no_dependencies():
    result = generate_chunks(WATER_CYCLE)
    explanation = _chunk_containing(result, "evaporation")
    assert explanation.depends_on == []


def test_task_estimate_is_present_in_serialized_output():
    result = generate_chunks(WATER_CYCLE)
    payload = result.to_dict()
    assert all("estimated_minutes" in chunk for chunk in payload["chunks"])
    assert all("depends_on" in chunk for chunk in payload["chunks"])
