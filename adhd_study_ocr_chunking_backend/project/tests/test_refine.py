# Tests for chunk refinement, using canned model answers

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from app.chunking.refine import (
    ANSWER_PREFILL,
    first_json_object,
    RefinementError,
    build_prompt,
    parse_refinement,
    refine_chunks,
    split_units,
)
from app.chunking.validator import validate_chunks
from app.models.schemas import Chunk


def _chunk(content: str, **overrides) -> Chunk:
    fields = dict(
        id=1, title="Rule title...", content=content, word_count=len(content.split()),
        source_sentences=[0], type="task", estimated_minutes=3.0,
    )
    fields.update(overrides)
    return Chunk(**fields)


def _answer(**overrides) -> str:
    answer = {
        "title": "Rewrite the survey question",
        "summary": "Rewrite the survey item so that it is neutral.",
        "done_when": "you've written one neutral question with a scale.",
        "needs_split": False,
        "split_points": [],
    }
    answer.update(overrides)
    return json.dumps(answer)


ONE_TASK = "Make this survey item neutral: How annoying is course registration this semester?"
TWO_TASKS = "Rewrite the weak survey item so that it is neutral, and rewrite the weak mitigation so that it names the bias."


# --- Units and prompt -----------------------------------------------------------

def test_units_split_lines_sentences_and_chained_instructions():
    units = split_units(TWO_TASKS + "\nUse full sentences. Keep it short.")
    assert [u.text for u in units] == [
        "Rewrite the weak survey item so that it is neutral",
        "and rewrite the weak mitigation so that it names the bias.",
        "Use full sentences.",
        "Keep it short.",
    ]
    assert [u.line for u in units] == [0, 0, 1, 1]


def test_prompt_numbers_the_units_and_carries_the_shared_instruction():
    prompt = build_prompt(split_units(TWO_TASKS), shared_instruction="Pick the best method.")
    assert "Shared instruction: Pick the best method." in prompt
    assert "[1] Rewrite the weak survey item so that it is neutral" in prompt
    assert "[2] and rewrite the weak mitigation" in prompt


# --- Strict parser ----------------------------------------------------------------

def test_parser_accepts_a_well_formed_answer():
    refinement = parse_refinement(_answer(done_when="Done when: you've written one question."), unit_count=1)
    assert refinement.title == "Rewrite the survey question"
    assert refinement.done_when == "you've written one question."
    assert refinement.split_points == []


@pytest.mark.parametrize(
    "raw",
    [
        "Sure! Here is the JSON: " + _answer(),
        "```json\n" + _answer() + "\n```",
        "[" + _answer() + "]",
        json.dumps({"title": "Rewrite it", "done_when": "you have rewritten it."}),
        json.dumps({k: v for k, v in json.loads(_answer()).items() if k != "summary"}),
        _answer(note="extra key"),
        _answer(title=""),
        _answer(done_when="done"),
        _answer(needs_split=1, split_points=[2]),
        _answer(needs_split=True, split_points=[]),
        _answer(needs_split=False, split_points=[2]),
        _answer(needs_split=True, split_points=[1]),
        _answer(needs_split=True, split_points=[3]),
        _answer(needs_split=True, split_points=[2, 2]),
        _answer(needs_split=True, split_points=["2"]),
    ],
)
def test_parser_rejects_anything_off_format(raw):
    with pytest.raises(RefinementError):
        parse_refinement(raw, unit_count=2)


# --- Applying the answer -----------------------------------------------------------

def test_valid_answer_sets_title_and_done_when_and_passes_the_validator():
    refined = refine_chunks([_chunk(ONE_TASK)], lambda prompt: _answer())
    assert len(refined) == 1
    assert refined[0].title == "Rewrite the survey question"
    assert refined[0].done_when == "you've written one neutral question with a scale."
    assert refined[0].summary == "Rewrite the survey item so that it is neutral."
    assert refined[0].content == ONE_TASK  # the summary never replaces the task text
    assert validate_chunks(refined).passed


@pytest.mark.parametrize(
    "raw",
    [
        "not json at all",
        _answer(title="Survey question rewrite"),            # not verb-first
        _answer(title="Rewrite this weak survey item so it is neutral"),  # too long
        _answer(title="Make this survey item neutral"),      # copied from the text
        _answer(title="Rewrite the survey..."),              # truncated
        _answer(summary=""),
        _answer(summary="Rewrite the survey item in 15 words."),  # a number the task never gives
    ],
)
def test_unusable_answer_keeps_the_rule_based_chunk(raw):
    original = _chunk(ONE_TASK)
    refined = refine_chunks([original], lambda prompt: raw)
    # Untouched apart from a generic "Done when", so no step is shown without one.
    assert refined == [replace(original, done_when=refined[0].done_when)] and refined[0].done_when


def test_repeated_title_falls_back_for_the_later_chunk():
    first = _chunk(ONE_TASK, id=1)
    second = _chunk("Make this other survey item neutral: Don't you agree the form is too long?", id=2)
    refined = refine_chunks([first, second], lambda prompt: _answer())
    assert refined[0].title == "Rewrite the survey question"
    assert refined[1].title == "Rule title..."
    assert refined[1].summary == ""


def test_split_makes_one_chunk_per_deliverable_each_with_its_own_title():
    def generate(prompt: str) -> str:
        if "[2]" in prompt:
            return _answer(needs_split=True, split_points=[2])
        if "survey item" in prompt.split("Step:")[1]:
            return _answer(title="Rewrite the survey item", done_when="the survey item is neutral.")
        return _answer(title="Rewrite the mitigation", done_when="the mitigation names the bias.")

    refined = refine_chunks([_chunk("S0: Warm-Up\n" + TWO_TASKS, shared_instruction="S0: Warm-Up")], generate)
    assert [c.title for c in refined] == ["Rewrite the survey item", "Rewrite the mitigation"]
    assert refined[0].content == "S0: Warm-Up\nRewrite the weak survey item so that it is neutral."
    assert refined[1].content == "S0: Warm-Up\nRewrite the weak mitigation so that it names the bias."
    assert [c.id for c in refined] == [1, 2]
    assert all(c.done_when for c in refined)


def test_split_that_leaves_a_fragment_is_refused():
    original = _chunk("Rewrite the weak survey item so that it is neutral, and rewrite it.")
    refined = refine_chunks([original], lambda prompt: _answer(needs_split=True, split_points=[2]))
    assert refined == [replace(original, done_when=refined[0].done_when)]


def test_ids_and_dependencies_follow_a_split():
    concept = _chunk("Evaporation turns liquid water into vapor when the Sun heats it.", id=1, type="concept")
    task = _chunk(TWO_TASKS, id=2)
    after = _chunk(ONE_TASK, id=3, depends_on=[2])

    def generate(prompt: str) -> str:
        if "[2] and rewrite" in prompt:
            return _answer(needs_split=True, split_points=[2])
        return "no answer"

    refined = refine_chunks([concept, task, after], generate)
    assert [c.id for c in refined] == [1, 2, 3, 4]
    assert refined[3].content == ONE_TASK
    assert refined[3].depends_on == [2]


# --- Serving helpers and used titles ----------------------------------------------

@pytest.mark.parametrize(
    "text, expected",
    [
        ('{"a": "x"}\n```\nThat is my answer.', '{"a": "x"}'),
        ('{"a": "a } inside a string", "b": {"c": 1}} trailing', '{"a": "a } inside a string", "b": {"c": 1}}'),
        ('{"a": "escaped \\" quote }"} more', '{"a": "escaped \\" quote }"}'),
        ('```json\n{"a": 1}\n```', '```json\n{"a": 1}'),  # text before the object is kept, for the parser to refuse
        ("no object at all", "no object at all"),
    ],
)
def test_first_json_object_stops_after_the_object(text, expected):
    assert first_json_object(text) == expected


def test_prefill_and_stop_rule_turn_a_continuation_into_a_parseable_answer():
    continuation = '"title": "Rewrite the survey question", "summary": "Rewrite it.", ' \
                   '"done_when": "you have one neutral question.", ' \
                   '"needs_split": false, "split_points": []}\n```'
    answer = first_json_object(ANSWER_PREFILL + continuation)
    assert parse_refinement(answer, unit_count=1).title == "Rewrite the survey question"


def test_later_chunks_are_told_which_titles_are_taken():
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return _answer(title=f"Rewrite survey item {len(prompts)}")

    first = _chunk(ONE_TASK, id=1)
    second = _chunk("Make this other survey item neutral: Don't you agree the form is too long?", id=2)
    refine_chunks([first, second], generate)
    assert "Titles already used" not in prompts[0]
    assert "Titles already used: Rewrite survey item 1\n" in prompts[1]


def test_batched_answers_are_used_and_only_a_repeated_title_is_asked_again():
    batches, single = [], []

    def generate_many(prompts):
        batches.append(prompts)
        return [_answer() for _ in prompts]  # both chunks get the same title in the batch

    def generate(prompt):
        single.append(prompt)
        return _answer(title="Rewrite survey item two")

    first = _chunk(ONE_TASK, id=1)
    second = _chunk("Make this other survey item neutral: Don't you agree the form is too long?", id=2)
    refined = refine_chunks([first, second], generate, generate_many=generate_many)
    assert len(batches) == 1 and len(batches[0]) == 2
    assert [c.title for c in refined] == ["Rewrite the survey question", "Rewrite survey item two"]
    # only the repeat was re-asked, and it was told which title is taken
    assert len(single) == 1 and "Titles already used: Rewrite the survey question\n" in single[0]


def test_batched_unusable_answer_without_used_titles_falls_back_without_a_second_call():
    calls = []
    original = _chunk(ONE_TASK)
    refined = refine_chunks([original], lambda p: calls.append(p) or _answer(), generate_many=lambda ps: ["no answer"])
    assert calls == [] and refined[0].title == original.title and refined[0].done_when


def test_an_empty_chunk_is_never_sent_to_the_model():
    calls = []
    empty = _chunk("", id=1)
    refined = refine_chunks([empty], lambda p: calls.append(p) or _answer())
    assert calls == [] and refined[0].title == empty.title and refined[0].summary == ""
