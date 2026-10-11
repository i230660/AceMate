"""
Worksheet-structure tests: tables, shared instructions, intro merging, time
estimates and line breaks.

As in test_chunking_structure.py, the embedding model is stubbed with
identical vectors, so every split seen here comes from the structural rules
alone.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.chunking import chunker
from app.chunking.chunker import generate_chunks
from app.preprocessing.text_cleaner import clean_text


def _identical_embeddings(sentences):
    vectors = np.zeros((len(sentences), 4), dtype=np.float32)
    vectors[:, 0] = 1.0
    return vectors


@pytest.fixture(autouse=True)
def _patch_embeddings(monkeypatch):
    monkeypatch.setattr(chunker, "embed_sentences", _identical_embeddings)


def _chunks(raw: str):
    return generate_chunks(clean_text(raw)).chunks


TABLE = (
    "S1: Pick the Evidence Source\n"
    "#    Case    Method    Justification\n"
    "1    How common is difficulty finding course sections?    Survey    Prevalence needs questions that can be counted.\n"
    "2    Why do students abandon a form halfway through?    Interview    Why needs probing into the person's reasoning.\n"
)


# --- Rule 1: tables -----------------------------------------------------------

def test_table_header_row_is_never_a_chunk():
    chunks = _chunks(TABLE)
    assert len(chunks) == 2
    assert all("#" not in c.content for c in chunks)
    assert all(not c.content.startswith("Case Method") for c in chunks)


def test_row_number_column_is_stripped_from_the_text():
    first = _chunks(TABLE)[0]
    assert "Case: How common is difficulty" in first.content
    assert "1 How common" not in first.content
    assert "1\t" not in first.content


def test_one_loosely_spaced_line_is_not_a_table():
    assert clean_text("Water    boils   at  100 degrees Celsius.") == "Water boils at 100 degrees Celsius."


def test_row_numbers_glued_to_text_get_their_punctuation_back():
    cleaned = clean_text("1 How common is it?\n2 Why do students leave?\n")
    assert cleaned.split("\n") == ["1. How common is it?", "2. Why do students leave?"]


# --- Rule 3: instructions stay with their cases ---------------------------------

def test_each_table_row_carries_its_columns_and_section():
    for chunk in _chunks(TABLE):
        assert chunk.content.startswith("Pick the Evidence Source")
        assert "Method:" in chunk.content and "Justification:" in chunk.content


def test_empty_cells_are_named_as_what_to_fill_in():
    raw = (
        "S1: Pick the Evidence Source\n"
        "#\tCase\tMethod\tJustification\n"
        "1\tHow common is difficulty finding course sections?\t\t\n"
        "2\tWhy do students abandon a form halfway through?\t\t\n"
    )
    for chunk in _chunks(raw):
        assert chunk.content.startswith("Pick the Evidence Source (fill in: Method, Justification)\n")


def test_instruction_above_a_table_is_repeated_on_every_row():
    raw = TABLE.replace(
        "#    Case", "For each case, pick the best method. Give a one-sentence reason.\n#    Case", 1
    )
    chunks = _chunks(raw)
    assert len(chunks) == 2
    assert chunks[0].content.startswith("For each case, pick the best method. Give a one-sentence reason.")
    assert chunks[1].content.startswith("For each case, pick the best method.\n")


def test_instruction_above_numbered_items_is_repeated_on_every_item():
    raw = (
        "Rewrite each of the following so that it is neutral:\n"
        "1. How annoying is the new portal?\n"
        "2. Don't you agree the form is too long?\n"
    )
    chunks = _chunks(raw)
    assert len(chunks) == 2
    for chunk in chunks:
        assert chunk.content.startswith("Rewrite each of the following so that it is neutral:")


# --- Rule 4: intro-only chunks ----------------------------------------------------

def test_line_ending_in_a_colon_joins_the_lines_it_introduces():
    raw = (
        "Rewrite: Split it into two neutral items with scales:\n"
        "\n"
        '"How much time did course registration take you?" (Under 15 min / Over 1 hour)\n'
        '"How easy or difficult was course registration?" (1 = Very difficult, 5 = Very easy)\n'
    )
    chunks = _chunks(raw)
    assert len(chunks) == 1
    assert chunks[0].content.count("\n") == 2


def test_real_explanation_is_not_treated_as_an_intro():
    raw = (
        "When the Sun heats water in oceans, lakes, and rivers, some of it changes "
        "from a liquid into water vapor. This process is called evaporation.\n"
        "\n"
        "Write down the name of the process described above.\n"
    )
    assert len(_chunks(raw)) == 2


# --- Rule 7: time by task type -------------------------------------------------

@pytest.mark.parametrize(
    "task, minutes",
    [
        ("Evaporation happens when the Sun heats water in oceans and lakes and it turns to vapor.", 1),
        ("Choose the best method for this case and justify it in one sentence.", 2),
        ("Rewrite the survey question so that it is neutral.", 3),
        ("Diagnose the bias in this scenario and suggest how to mitigate it.", 4),
        ("Write a paragraph explaining your primary method.", 5),
    ],
)
def test_time_follows_the_kind_of_task(task, minutes):
    assert _chunks(task)[0].estimated_minutes == minutes


def test_section_total_matches_the_time_stated_in_its_heading():
    raw = (
        "S0: Warm-Up (5 min)\n"
        "1. Rewrite the survey question so that it is neutral.\n"
        "2. Rewrite the mitigation so that it names the bias.\n"
    )
    chunks = _chunks(raw)
    assert len(chunks) == 2
    assert sum(c.estimated_minutes for c in chunks) == 5
    assert all(c.estimated_minutes >= 1 for c in chunks)


# --- Rule 8: numbering and line breaks --------------------------------------------

def test_list_inside_a_chunk_keeps_its_lines_and_numbers():
    raw = (
        "Describe the water cycle. Your answer should mention:\n"
        "(a) evaporation\n"
        "(b) condensation\n"
    )
    chunks = _chunks(raw)
    assert len(chunks) == 1
    assert "\n(a) evaporation\n(b) condensation" in chunks[0].content


def test_sentence_starter_is_a_task_kept_with_its_answer():
    raw = (
        "We need evidence about…\n"
        "What goes wrong when people choose gifts for others.\n"
        "\n"
        "Our primary method will be…\n"
        "Semi-structured interviews about the last gift each person bought.\n"
    )
    chunks = _chunks(raw)
    assert [c.type for c in chunks] == ["task", "task"]
    assert chunks[0].content == "We need evidence about…\nWhat goes wrong when people choose gifts for others."


# --- Page furniture and fragments ----------------------------------------------------

def test_page_numbers_and_running_footers_are_removed():
    footer = "This is part of a graded assignment (CS 3006)."
    raw = "\n".join([
        "Task 1", "Write a program that prints the first ten primes.", footer, "3",
        "Task 2", "Explain why your loop stops after ten primes.", footer, "Page 4 of 9",
        "Task 3", "Measure how long the program takes for one million numbers.", footer, "- 5 -",
    ])
    cleaned = clean_text(raw)
    assert cleaned.count(footer) == 1
    assert not any(line.strip() in {"3", "Page 4 of 9", "- 5 -"} for line in cleaned.split("\n"))


def test_short_labels_recurring_under_each_task_are_kept():
    raw = "1. Name the pigment.\nAnswer: ____\n2. Name the organelle.\nAnswer: ____\n3. Name the gas.\nAnswer: ____\n"
    assert clean_text(raw).count("Answer: ____") == 3


def test_fragments_join_their_neighbours_instead_of_becoming_chunks():
    raw = (
        "Implement the parallel version of the heat diffusion stencil with OpenMP.\n"
        "Validation.\n"
        "Compare every output value with the serial version and report the largest difference.\n"
        "Figure 3: A in ELLPACK.\n"
    )
    chunks = _chunks(raw)
    assert all(len(c.content.split()) > 4 for c in chunks)
    assert any(c.content.startswith("Validation.\nCompare every output value") for c in chunks)
    assert chunks[-1].content.endswith("Figure 3: A in ELLPACK.")
