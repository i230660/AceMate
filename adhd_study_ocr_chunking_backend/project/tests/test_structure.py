"""
Tests for the educational-structure heuristics (app/chunking/structure.py).

These need no embedding model at all: task/question detection and chunk
typing are rule-based, so they run instantly and offline.
"""

from __future__ import annotations

from app.chunking.structure import (
    classify_chunk_type,
    continues_previous_topic,
    detect_task_flags,
    is_question,
    is_task_sentence,
    naming_phrase,
    shares_subject,
    starts_enumerated_item,
)


# --- Task / question detection ----------------------------------------------

def test_imperative_sentence_is_a_task():
    assert is_task_sentence(
        "Read the description above and write down the name of the process."
    ) is True


def test_phrase_cue_is_a_task_even_without_leading_imperative():
    assert is_task_sentence("In your own words, explain why clouds form.") is True


def test_direct_question_is_a_task():
    assert is_task_sentence("Why do plants need chlorophyll?") is True


def test_fill_in_the_blank_is_a_task():
    assert is_task_sentence("When water falls from clouds it is called __________.") is True


def test_explanatory_sentence_is_not_a_task():
    assert is_task_sentence(
        "When the Sun heats water in oceans, lakes, and rivers, some of it "
        "changes from a liquid into water vapor."
    ) is False


def test_naming_sentence_is_not_a_task():
    assert is_task_sentence("This process is called evaporation.") is False


def test_declarative_starting_with_question_word_is_not_a_question():
    # "When ..." opens a normal explanatory sentence here, not a question.
    assert is_question(
        "When water vapour cools it condenses into droplets that gather "
        "around dust particles high in the atmosphere."
    ) is False


# --- Sequence-level resolution -----------------------------------------------

def test_consecutive_instruction_sentences_form_one_task():
    sentences = [
        "This process is called evaporation.",
        "Read the description above and write down the name of the process.",
        "Then give one example of where this process happens in nature.",
    ]
    assert detect_task_flags(sentences, [1, 2, 2]) == [False, True, True]


def test_qualifying_sentence_joins_the_instruction_before_it():
    sentences = [
        "In your own words, explain why clouds form.",
        "Your answer should mention what happens to water vapor when it cools.",
    ]
    assert detect_task_flags(sentences, [1, 1]) == [True, True]


def test_continuation_does_not_leak_across_a_paragraph_break():
    # An explanation that merely opens with "Then" must not be swallowed
    # into a task that ended in the previous paragraph.
    sentences = [
        "Explain why clouds form.",
        "Then the droplets grow heavier until they fall as rain.",
    ]
    assert detect_task_flags(sentences, [1, 2]) == [True, False]


def test_enumerated_item_marker_is_detected():
    assert starts_enumerated_item("2. Describe what happens to the plant.") is True
    assert starts_enumerated_item("Water travels up from the roots.") is False


# --- Topic-continuity cues ---------------------------------------------------

def test_anaphoric_sentence_continues_previous_topic():
    assert continues_previous_topic("This process is known as condensation.") is True
    assert continues_previous_topic("These droplets gather around particles.") is True
    assert continues_previous_topic("Water vapor rises into the atmosphere.") is False


def test_shares_subject_detects_repeated_topic_words():
    assert shares_subject(
        "Water vapor rises into the atmosphere where temperatures are lower.",
        "As the water vapor cools, it changes into tiny droplets of liquid water.",
    ) is True


def test_shares_subject_is_false_for_unrelated_sentences():
    assert shares_subject(
        "Photosynthesis is the process by which green plants make food.",
        "A volcano is an opening in the Earth's crust that releases magma.",
    ) is False


def test_naming_phrase_extracts_the_named_term():
    assert naming_phrase("This process is called evaporation.") == "Evaporation"
    assert naming_phrase("This process is known as condensation.") == "Condensation"
    assert naming_phrase("Water vapor rises into the atmosphere.") is None


# --- Chunk typing -------------------------------------------------------------

def test_instruction_chunk_is_typed_task():
    assert classify_chunk_type(
        ["Read the description above and write down the name of the process."],
        is_task=True,
    ) == "task"


def test_pure_question_chunk_is_typed_question():
    assert classify_chunk_type(
        ["Why do you think a plant in a dark cupboard produces no starch?"],
        is_task=True,
    ) == "question"


def test_leading_definition_is_typed_definition():
    assert classify_chunk_type(
        ["Photosynthesis is the process by which green plants make their own food."],
        is_task=False,
    ) == "definition"


def test_worked_example_is_typed_example():
    assert classify_chunk_type(
        ["For example, a variegated leaf has pale patches with little chlorophyll."],
        is_task=False,
    ) == "example"


def test_multi_sentence_explanation_is_typed_concept_not_definition():
    # Naming the term in the *last* line does not make the passage a
    # definition - it is still an explanation.
    assert classify_chunk_type(
        [
            "Water vapor rises into the atmosphere where temperatures are lower.",
            "As the water vapor cools, it changes into tiny droplets of water.",
            "These droplets gather around small particles and form clouds.",
            "This process is known as condensation.",
        ],
        is_task=False,
    ) == "concept"


def test_empty_chunk_is_typed_other():
    assert classify_chunk_type([], is_task=False) == "other"
    assert classify_chunk_type(["   "], is_task=False) == "other"
