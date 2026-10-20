from __future__ import annotations

import pytest

from app.chunking.validator import count_deliverables, validate_chunks
from app.models.schemas import Chunk


def _chunk(**overrides) -> dict:
    chunk = {
        "id": 1,
        "title": "Rewrite the survey question",
        "content": "Make this survey item neutral and give it a clear scale: How annoying is registration?",
        "done_when": "you have written one neutral question with a scale.",
        "summary": "Rewrite the survey item so that it is neutral and has a clear scale.",
    }
    chunk.update(overrides)
    return chunk


def _reasons(*chunks) -> list:
    return validate_chunks(list(chunks)).chunks[-1].reasons


def test_good_chunk_passes():
    report = validate_chunks([_chunk()])
    assert report.passed
    assert report.summary == {
        "total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0, "failures_by_reason": {},
    }


@pytest.mark.parametrize(
    "overrides, reason",
    [
        ({"content": "  \n "}, "empty"),
        ({"content": "# Case Method"}, "too_short"),
        ({"title": "Rewrite the weak survey question so it is neutral"}, "title_too_long"),
        ({"title": "Survey question rewrite"}, "title_not_verb_first"),
        ({"title": "Rewrite the survey question so..."}, "title_truncated"),
        ({"title": "Make this survey item neutral"}, "title_in_body"),
        ({"done_when": ""}, "missing_done_when"),
        ({"summary": ""}, "missing_summary"),
        ({"summary": "Rewrite the survey item in under 20 words."}, "summary_new_number"),
        ({"content": "Rewrite the survey item so it is neutral, and rewrite the mitigation so it names the bias."},
         "two_deliverables"),
    ],
)
def test_each_rule_is_reported_by_its_reason(overrides, reason):
    assert reason in _reasons(_chunk(**overrides))


def test_duplicate_text_and_duplicate_title_are_reported_on_the_later_chunk():
    report = validate_chunks([_chunk(id=1), _chunk(id=2)])
    assert report.chunks[0].passed
    assert {"duplicate", "duplicate_title"} <= set(report.chunks[1].reasons)


def test_cases_sharing_an_instruction_are_not_duplicates():
    first = _chunk(id=1, title="Pick method: course sections",
                   content="Pick the best method.\nCase: How common is difficulty finding course sections?")
    second = _chunk(id=2, title="Pick method: abandoned form",
                    content="Pick the best method.\nCase: Why do students abandon a university form halfway?")
    assert validate_chunks([first, second]).passed


@pytest.mark.parametrize(
    "text, count",
    [
        ("Pick the best method and justify it in one sentence.", 1),
        ("Diagnose the bias in this scenario and suggest how to mitigate it.", 1),
        ("Read the passage and write down the name of the process.", 1),
        ("Write down the name of the process. Then give one example of where it happens.", 2),
        ("Rewrite the survey item. Rewrite the mitigation.", 2),
        ("Photosynthesis is the process by which plants make food.", 0),
    ],
)
def test_count_deliverables(text, count):
    assert count_deliverables(text) == count


def test_summary_counts_failures_by_reason():
    report = validate_chunks([_chunk(id=1), _chunk(id=2, title="Notes", content="# Case", done_when="")])
    summary = report.summary
    assert (summary["total"], summary["passed"], summary["pass_rate"]) == (2, 1, 0.5)
    assert summary["failures_by_reason"]["too_short"] == 1
    assert summary["failures_by_reason"]["missing_done_when"] == 1


def test_accepts_chunk_objects_and_reports_missing_done_when():
    chunk = Chunk(id=7, title="Evaporation", content="Water turns into vapor when the Sun heats oceans and lakes.",
                  word_count=11, source_sentences=[0])
    report = validate_chunks([chunk])
    assert report.chunks[0].id == 7
    assert set(report.chunks[0].reasons) == {"title_not_verb_first", "missing_done_when", "missing_summary"}
    assert "FAIL  7  Evaporation" in report.to_text()
