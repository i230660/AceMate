"""
Tests for the document-type and section-role task (app/chunking/roles.py).
No model runs: `role_model` is a plain function returning canned answers.

The brief here is deliberately unlike the one the keyword rules were built
on: no metadata block (the deadline is in a sentence), and headings the
rules do not know ("Your Tasks", "Marking Scheme", "How to Hand In").
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from app.chunking import brief, chunker, roles
from app.chunking.brief import CHECKLIST_TITLE, OVERVIEW_TITLE
from app.chunking.roles import RoleError, build_role_prompt, decide, parse_roles
from app.chunking.validator import validate_chunks
from app.preprocessing.text_cleaner import clean_text


@pytest.fixture(autouse=True)
def _identical_embeddings(monkeypatch):
    monkeypatch.setattr(
        chunker, "embed_sentences",
        lambda sentences: np.tile(np.array([1, 0, 0, 0], dtype=np.float32), (len(sentences), 1)),
    )


PROJECT = """Group Project: Campus Recycling App
This project is worth 30% of your module mark and is due on Friday 12 December at 5pm.

Background
Students on campus throw recyclable waste into general bins because the recycling points are hard to find.
Your Tasks
• Write a two-page problem statement describing who struggles to recycle and why.
• Produce three low-fidelity wireframes of the main screens.
• Record a five-minute video walkthrough of your prototype.
Marking Scheme
Criterion
Marks
What we look for
Problem statement
30
Names who struggles and backs it with evidence from at least two sources
Wireframes
40
Every screen supports one clear task and labels are readable
Video walkthrough
30
Shows the main task end to end in under five minutes

How to Hand In
Upload a single PDF and the video link to the course page.
Late work loses 10% of the mark per day.
"""

GOOD = {"doc_type": "brief", "roles": ["overview", "overview", "deliverable", "criteria", "submission"]}


def _answer(data=GOOD):
    return lambda prompt: json.dumps(data)


def test_outline_shows_heading_shape_and_first_words_but_not_the_whole_text():
    front, sections = brief.sections(clean_text(PROJECT))
    prompt = build_role_prompt(front, sections)
    assert prompt.startswith(roles.ROLE_INSTRUCTIONS)
    assert '[3] "Your Tasks" (3 lines, 3 bullets): • Write a two-page problem statement' in prompt
    assert "table with columns Criterion | Marks | What we look for; 3 rows" in prompt
    assert "[5]" in prompt and "[6]" not in prompt


@pytest.mark.parametrize(
    "raw",
    [
        "```json\n" + json.dumps(GOOD) + "\n```",
        json.dumps({**GOOD, "note": "extra"}),
        json.dumps({**GOOD, "doc_type": "essay"}),
        json.dumps({**GOOD, "roles": ["overview", "deliverable", "criteria", "submission"]}),
        json.dumps({**GOOD, "roles": ["overview", "overview", "deliverable", "criteria", "homework"]}),
    ],
)
def test_parser_refuses_anything_off_format(raw):
    with pytest.raises(RoleError):
        parse_roles(raw, 5)


def test_rules_alone_misread_this_layout_as_a_worksheet():
    # The failure the model is there to fix: no metadata block, unknown headings.
    assert chunker.generate_chunks(clean_text(PROJECT)).doc_type == "worksheet"


def test_model_roles_turn_it_into_a_brief():
    result = chunker.generate_chunks(clean_text(PROJECT), role_model=_answer())
    chunks = result.chunks
    assert result.doc_type == "brief"
    assert chunks[0].title == OVERVIEW_TITLE and "due on Friday 12 December" in chunks[0].content
    assert "Students on campus" in chunks[0].content
    assert [c.content.split("\n")[0] for c in chunks[1:4]] == [
        "• Write a two-page problem statement describing who struggles to recycle and why.",
        "• Produce three low-fidelity wireframes of the main screens.",
        "• Record a five-minute video walkthrough of your prototype.",
    ]
    assert chunks[-1].title == CHECKLIST_TITLE
    assert "Late work loses 10% of the mark per day." in chunks[-1].content


def test_marking_scheme_rows_become_checks_on_the_deliverables_they_name():
    chunks = chunker.generate_chunks(clean_text(PROJECT), role_model=_answer()).chunks
    assert "Check: Names who struggles and backs it with evidence from at least two sources" in chunks[1].content
    assert "Check: Every screen supports one clear task and labels are readable" in chunks[2].content
    assert "Check: Shows the main task end to end in under five minutes" in chunks[3].content
    assert not any("Marks" in c.content.split("\n") for c in chunks)


def test_model_brief_passes_the_structural_checks():
    chunks = chunker.generate_chunks(clean_text(PROJECT), role_model=_answer()).chunks
    reasons = validate_chunks(chunks, doc_type="brief").summary["failures_by_reason"]
    for structural in ("extra_reading_chunk", "flattened_table", "too_short", "duplicate", "two_deliverables"):
        assert structural not in reasons


def test_unusable_answer_falls_back_to_the_rules_and_is_reported():
    errors = []
    decision = decide(clean_text(PROJECT), lambda prompt: "I think this is a brief.", errors.append)
    assert decision.source == "rules" and decision.doc_type == "worksheet"
    assert len(errors) == 1


def test_model_failure_falls_back_to_the_rules():
    def unavailable(prompt):
        raise TimeoutError("GPU still loading")

    assert decide(clean_text(PROJECT), unavailable).source == "rules"


def test_document_without_headings_is_cut_into_paragraphs():
    text = "Write a 500-word essay on renewable energy.\n\nCite at least three sources.\n\nSubmit by Monday."
    front, sections = brief.sections(clean_text(text))
    assert [s.lines for s in sections] == [
        ["Write a 500-word essay on renewable energy."], ["Cite at least three sources."], ["Submit by Monday."],
    ]
