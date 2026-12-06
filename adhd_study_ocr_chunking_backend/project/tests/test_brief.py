# Tests for assignment briefs and the cleaner rules they rely on

from __future__ import annotations

import numpy as np
import pytest

from app.chunking import chunker
from app.chunking.brief import CHECKLIST_TITLE, OVERVIEW_TITLE
from app.chunking.refine import refine_chunks
from app.chunking.validator import validate_chunks
from app.models.schemas import Chunk
from app.preprocessing.text_cleaner import clean_text


@pytest.fixture(autouse=True)
def _identical_embeddings(monkeypatch):
    monkeypatch.setattr(
        chunker, "embed_sentences",
        lambda sentences: np.tile(np.array([1, 0, 0, 0], dtype=np.float32), (len(sentences), 1)),
    )


BRIEF = """ENG201 — Technical Writing
Report 2 — Usability Test Plan
Due
Week 9 (before testing starts)
Weight
5% of final grade
Format
One team document
Graded On
How testable the plan is

Why This Report Exists
This report makes sure your test plan is sound before you book any participants.
Required Components
1. Test Goals
Two measurable test goals tied to your requirements.
Each goal must name the metric you will record.
2. Task Script and Consent Form
A task script: the tasks participants attempt, written as realistic scenarios.
A consent form: what is recorded and how a participant can withdraw.
3. Pilot Report
A short pilot note on what the pilot changed.

What Strong Submissions Do
Component
Strong Submission
Common Weakness
Test goals
Each goal names a metric and a target value
Goals that cannot be measured at all
Task script
Scenarios read like real situations, not instructions
Tasks that give away the answer

Submission Checklist
Two measurable goals stated.
Task script and consent form attached.
Addendum to Report 2: Piloting the Task Script
1. How to Pilot
Step-by-step process:
1.   Draft your task script from your test goals.
2.   Recruit a classmate from another team to act as a participant.
3.   Run the session and note where they hesitate or ask for help.
4.   Write a short pilot note describing what you changed and why.
2. Sample Task Script
Scenario 1: You need to renew your library book before Friday, from your phone.
"""


def _chunks(text=BRIEF):
    return chunker.generate_chunks(clean_text(text))


# --- Cleaning copied PDF layouts ---------------------------------------------------

def test_metadata_block_becomes_one_fact_per_line():
    lines = clean_text(BRIEF).split("\n")
    assert lines[2:6] == [
        "Due: Week 9 (before testing starts)", "Weight: 5% of final grade",
        "Format: One team document", "Graded On: How testable the plan is",
    ]


def test_table_copied_one_cell_per_line_is_rebuilt_row_by_row():
    lines = clean_text(BRIEF).split("\n")
    assert "Component\tStrong Submission\tCommon Weakness" in lines
    assert "Test goals\tEach goal names a metric and a target value\tGoals that cannot be measured at all" in lines


def test_list_markers_with_wide_gaps_stay_list_items():
    assert "1. Draft your task script from your test goals." in clean_text(BRIEF).split("\n")


def test_maths_broken_across_lines_is_not_taken_for_a_table():
    raw = "Evaluate each limit.\n1) lim\nx→−1\n5\n2) lim\nx→2\n(x\n3\n− x\n2\n− 4)\n"
    assert "\t" not in clean_text(raw)


# --- Brief structure ------------------------------------------------------------------

def test_brief_is_recognised_and_a_worksheet_is_not():
    assert _chunks().doc_type == "brief"
    assert _chunks("1. Name the pigment that absorbs light.\n2. Describe what it does.\n").doc_type == "worksheet"


def test_overview_comes_first_with_the_deadline_on_its_first_line():
    overview = _chunks().chunks[0]
    assert overview.title == OVERVIEW_TITLE and overview.done_when
    assert overview.content.split("\n")[0] == "Due: Week 9 (before testing starts)"
    assert "Why This Report Exists" in overview.content and "Weight: 5% of final grade" in overview.content
    assert overview.type == "concept"


def test_one_chunk_per_deliverable_in_working_order():
    bodies = [c.content.split("\n")[0] for c in _chunks().chunks]
    assert bodies == [
        "Due: Week 9 (before testing starts)",
        "Two measurable test goals tied to your requirements.",
        "A task script: the tasks participants attempt, written as realistic scenarios.",
        "2. Recruit a classmate from another team to act as a participant.",
        "A short pilot note on what the pilot changed.",
        "A consent form: what is recorded and how a participant can withdraw.",
        "Two measurable goals stated.",
    ]


def test_qualifying_line_stays_with_its_deliverable():
    goals = _chunks().chunks[1]
    assert "Each goal must name the metric you will record." in goals.content


def test_process_steps_join_the_deliverable_they_make():
    chunks = _chunks().chunks
    assert "1. Draft your task script from your test goals." in chunks[2].content
    assert "4. Write a short pilot note describing what you changed and why." in chunks[4].content


def test_steps_no_deliverable_covers_form_one_external_chunk_with_no_timer():
    pilot = _chunks().chunks[3]
    assert pilot.external and pilot.estimated_minutes == 0
    assert "3. Run the session" in pilot.content


def test_strong_column_becomes_a_check_on_the_chunk_it_describes():
    chunks = _chunks().chunks
    assert "Check: Each goal names a metric and a target value" in chunks[1].content
    assert "Check: Scenarios read like real situations, not instructions" in chunks[2].content
    assert not any("Common Weakness" in c.content for c in chunks)


def test_sample_is_attached_as_an_example_not_a_chunk():
    chunks = _chunks().chunks
    assert chunks[2].example.startswith("2. Sample Task Script")
    assert not any("Scenario 1:" in c.content for c in chunks)


def test_submission_checklist_is_last():
    last = _chunks().chunks[-1]
    assert (last.title, last.content) == (CHECKLIST_TITLE, "Two measurable goals stated.\nTask script and consent form attached.")


def test_time_follows_the_effort_of_each_deliverable():
    minutes = [c.estimated_minutes for c in _chunks().chunks]
    assert minutes == [2, 10, 15, 0, 10, 15, 5]
    assert all(m != 1 for m in minutes)


def test_brief_has_no_reading_chunk_after_the_overview_and_no_flat_table():
    reasons = validate_chunks(_chunks().chunks, doc_type="brief").summary["failures_by_reason"]
    assert "extra_reading_chunk" not in reasons and "flattened_table" not in reasons


# --- Validator and refinement --------------------------------------------------------

def _chunk(content, chunk_id=1, **fields):
    return Chunk(id=chunk_id, title=f"Write plan part {chunk_id}", content=content, word_count=len(content.split()),
                 source_sentences=[], type=fields.pop("type", "task"), done_when="you have a written plan.",
                 summary="Write this part of the plan.",
                 **fields)


def test_validator_rejects_reading_only_chunks_after_a_briefs_overview():
    chunks = [_chunk("Due: Week 9. Read this overview of the whole report first.", type="concept"),
              _chunk("Background on why usability testing matters for products.", 2, type="concept")]
    report = validate_chunks(chunks, doc_type="brief")
    assert report.chunks[0].passed and "extra_reading_chunk" in report.chunks[1].reasons
    assert validate_chunks(chunks).chunks[1].passed  # fine on a worksheet


def test_validator_rejects_a_flattened_table():
    flat = "Compare the options below.\nComponent\nStrong Submission\nCommon Weakness\nTest goals\nTraces to a goal."
    assert "flattened_table" in validate_chunks([_chunk(flat)]).chunks[0].reasons


def test_rule_complete_chunks_get_a_summary_and_keep_their_done_when_if_the_model_fails():
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        if "Due: Week 9" in prompt:
            return "not json"
        return '{"title": "Draft the task script", "summary": "Write the tasks participants will attempt.", ' \
               '"done_when": "you have a full script.", "needs_split": false, "split_points": []}'

    overview = Chunk(id=1, title=OVERVIEW_TITLE, content="Due: Week 9. Read the brief.", word_count=6,
                     source_sentences=[], type="concept", done_when="you can say the deadline.")
    task = Chunk(id=2, title="A task script...", content="A task script: the tasks participants attempt.",
                 word_count=7, source_sentences=[])
    refined = refine_chunks([overview, task], generate)
    assert len(prompts) == 2
    assert refined[0] == overview and refined[1].title == "Draft the task script"
    assert refined[1].summary == "Write the tasks participants will attempt." and refined[1].content == task.content


def test_a_single_pasted_deliverable_gets_no_empty_overview_step():
    from app.chunking.chunker import generate_chunks
    text = ("3. Technical Report (PDF): Maximum 5-6 pages (excluding references/appendices), covering the problem, "
            "selected paper, methodology, baseline, parallel implementation, correctness validation, "
            "experimental results, and conclusion.")
    result = generate_chunks(text, role_model=lambda prompt: '{"doc_type": "brief", "roles": ["deliverable"]}')
    assert result.doc_type == "brief"
    assert result.chunks and all(c.content.strip() for c in result.chunks)
