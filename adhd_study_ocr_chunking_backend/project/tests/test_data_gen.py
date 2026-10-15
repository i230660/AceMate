"""
Tests for the offline dataset tooling in data_gen/ (not shipped), plus the
guard on the project's hard rule: no code here calls a hosted model API.
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pytest

from data_gen import pipeline
from data_gen.noise import NOISE_KINDS, apply_noise

PROJECT = Path(__file__).parent.parent

SHEET = (
    "S1: Pick the Evidence Source (10 min)\n"
    "#\tCase\tMethod\tJustification\n"
    "1\tHow common is difficulty finding course sections?\t\t\n"
    "2\tWhy do students abandon a university form halfway through?\t\t\n"
    "\n"
    "S2: Rewrite\n"
    "1. Rewrite the weak survey item so that it is neutral and has a clear scale for every student to answer on the page.\n"
    "2. State the null hypothesis for the fertiliser crop yield test.\n"
)


# --- No hosted model API anywhere ------------------------------------------------

_FORBIDDEN_IMPORT = re.compile(
    r"^\s*(?:import|from)\s+(anthropic|openai|google\.generativeai|google\.genai|cohere|mistralai"
    r"|groq|together|replicate|requests|httpx|aiohttp|urllib\.request)\b",
    re.MULTILINE,
)


def test_no_code_imports_a_model_api_or_http_client():
    files = [PROJECT / "modal_app.py", *(PROJECT / "app").rglob("*.py"), *(PROJECT / "data_gen").rglob("*.py"),
             *(PROJECT / "evaluation").rglob("*.py")]
    offenders = {
        str(f.relative_to(PROJECT)): _FORBIDDEN_IMPORT.findall(f.read_text(encoding="utf-8"))
        for f in files
        if _FORBIDDEN_IMPORT.search(f.read_text(encoding="utf-8"))
    }
    assert offenders == {}


# --- Seeds ------------------------------------------------------------------------

def test_seed_examples_satisfy_the_rules_they_teach():
    seeds = pipeline.load_seeds()
    assert 10 <= len(seeds) <= 20
    pipeline.check_seeds(seeds)
    assert any(s["answer"]["needs_split"] for s in seeds)


def test_seed_check_catches_a_bad_seed():
    seeds = pipeline.load_seeds()
    seeds[0]["answer"]["title"] = "Course sections case"
    with pytest.raises(ValueError, match="title_not_verb_first"):
        pipeline.check_seeds(seeds)


# --- Plan and splits ----------------------------------------------------------------

def test_plan_is_reproducible_and_covers_every_subject_and_layout():
    plan = pipeline.make_plan(280, seed=7)
    assert plan == pipeline.make_plan(280, seed=7)
    assert {s["subject"] for s in plan} == set(pipeline.SUBJECTS)
    assert {s["template"] for s in plan} == set(pipeline.TEMPLATES)
    assert len(pipeline.SUBJECTS) >= 8
    assert sum(1 for s in plan if s["hard_cases"]) / len(plan) > 0.5


def test_splits_share_no_subject_or_layout_with_training():
    plan = pipeline.make_plan(280, seed=7)
    train = [s for s in plan if s["split"] == "train"]
    held_out_subjects = pipeline.TEST_SUBJECTS | pipeline.VAL_SUBJECTS
    held_out_templates = pipeline.TEST_TEMPLATES | pipeline.VAL_TEMPLATES
    assert not {s["subject"] for s in train} & held_out_subjects
    assert not {s["template"] for s in train} & held_out_templates
    assert {"train", "val", "test"} == {s["split"] for s in plan}


# --- Noise ------------------------------------------------------------------------

@pytest.mark.parametrize("kind", sorted(NOISE_KINDS))
def test_each_noise_kind_is_seeded_and_changes_the_text(kind):
    long_sheet = SHEET + "This is a long line of ordinary prose that runs well past the width of a page, on and on.\n"
    results = {apply_noise(long_sheet, random.Random(seed), [kind])[0] for seed in range(8)}
    assert any(text != long_sheet for text in results)
    again = apply_noise(long_sheet, random.Random(3), [kind])[0]
    assert again == apply_noise(long_sheet, random.Random(3), [kind])[0]


# --- End to end, on local files only -------------------------------------------------

def test_pipeline_from_plan_to_dataset(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK", tmp_path / "work")
    monkeypatch.setattr(pipeline, "DATASET", tmp_path / "dataset")

    pipeline.main(["plan", "--count", "3"])
    plan = pipeline._read_plan()
    assert len(list((tmp_path / "work" / "prompts" / "worksheets").glob("*.txt"))) == 3
    assert "TAB character" in (tmp_path / "work" / "prompts" / "worksheets" / "w0000.txt").read_text(encoding="utf-8")

    # Stand in for the teacher: save a worksheet and its labels by hand.
    spec = plan[0]
    pipeline._worksheet_path(spec).write_text(SHEET, encoding="utf-8")
    pipeline.main(["--stub-embeddings", "label-prompts"])
    prompt = (tmp_path / "work" / "prompts" / "labels" / "w0000.txt").read_text(encoding="utf-8")
    assert "label these 4 steps" in prompt
    assert "STEP 4" in prompt and "Pick method: course sections case" in prompt

    def label(title, done_when):
        return {"title": title, "summary": "Do the step as it is written.", "done_when": done_when,
                "needs_split": False, "split_points": []}

    labels = [
        label("Pick method: course sections", "you've named a method and written one sentence of justification."),
        label("Pick method: abandoned form", "you've named a method and written one sentence of justification."),
        label("Rewrite the survey question", "you've written one neutral question with a scale."),
        label("Null hypothesis", "you've written the null hypothesis."),  # not verb-first: must be rejected
    ]
    (tmp_path / "work" / "raw" / "labels" / "w0000.json").write_text(
        "```json\n" + json.dumps(labels) + "\n```", encoding="utf-8"
    )

    pipeline.main(["--stub-embeddings", "assemble"])
    dataset = tmp_path / "dataset"
    rows = [json.loads(line) for line in (dataset / f"{spec['split']}.jsonl").read_text(encoding="utf-8").splitlines()]
    rejected = [json.loads(line) for line in (dataset / "rejected.jsonl").read_text(encoding="utf-8").splitlines()]

    assert [json.loads(r["completion"])["title"] for r in rows] == [
        "Pick method: course sections", "Pick method: abandoned form", "Rewrite the survey question",
    ]
    assert all(r["prompt"].startswith(pipeline.INSTRUCTIONS) for r in rows)
    assert len(rejected) == 1 and "title_not_verb_first" in rejected[0]["reasons"]

    gold = json.loads((dataset / "gold" / "w0000.json").read_text(encoding="utf-8"))
    assert gold["all_passed"] is False and len(gold["chunks"]) == 4
    assert json.loads((dataset / "report.json").read_text(encoding="utf-8"))["rejected"] == 1
    assert "Review sample" in (dataset / "review_sample.md").read_text(encoding="utf-8")


# --- Directly written examples -----------------------------------------------------

def test_directly_written_examples_are_filtered_like_everything_else(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK", tmp_path / "work")
    monkeypatch.setattr(pipeline, "DATASET", tmp_path / "dataset")
    folder = tmp_path / "work" / "raw" / "examples"
    folder.mkdir(parents=True)

    def example(body, title, done_when, split_before=(), parts=None, subject="databases"):
        row = {"subject": subject, "task_type": "rewrite", "shared_instruction": "", "body": body,
               "answer": {"title": title, "summary": "Do the step as it is written.", "done_when": done_when,
                          "needs_split": bool(split_before), "split_before": list(split_before)}}
        return json.dumps({**row, **({"parts": parts} if parts else {})})

    good = example("Convert the binary number 1011 to decimal and show your working.",
                   "Decode a binary number", "you've written the decimal value with your working.")
    lines = [
        good,
        # curly quotes, as a chat window produces them
        example("Rewrite this condition so that it is simpler and still correct for every input.",
                "Simplify the redundant condition", "you've written a shorter condition.")
        .replace('{"', "{“").replace('": ', "”: ").replace(', "', ", “").replace(': "', ": “")
        .replace('", ', "”, ").replace('"}', "”}"),
        example("Write pseudocode that finds the largest number in a list. "
                "Then explain in one sentence why you start from the first item.",
                "Write and justify the pseudocode", "you've written the pseudocode and one sentence.",
                split_before=["Then explain in one sentence"],
                parts=[{"title": "Draft the largest-number pseudocode", "summary": "Do this part.", "done_when": "you've written the pseudocode."},
                       {"title": "Justify the starting item", "summary": "Do this part.", "done_when": "you've written one sentence of reasoning."}]),
        example("Convert the binary number 1011 to decimal and show your working.",
                "Decode binary into base ten", "you've written the decimal value 11."),
        example("1. Rename the variable x to a meaningful name in the area formula.\n"
                "2. Add a one-line comment explaining what the area formula computes.",
                "Rename variable and add comment", "you've renamed the variable and added a comment."),
        example("Work out the value Python gives for 2 + 3 * 4, then for 10 - 4 - 3.",
                "Evaluate two arithmetic expressions", "you've written both values.",
                split_before=["then for 10 - 4"],
                parts=[{"title": "Evaluate the first expression", "summary": "Do this part.", "done_when": "you've written the value."},
                       {"title": "Evaluate the second expression", "summary": "Do this part.", "done_when": "you've written the value."}]),
        example("State the law of demand in one sentence for a normal good.",
                "State the demand law", "you've written the law as one sentence.", subject="economics"),
        "not json",
    ]
    (folder / "batch1.jsonl").write_text("\n".join(lines), encoding="utf-8")

    pipeline.main(["--stub-embeddings", "assemble"])
    dataset = tmp_path / "dataset"

    def read(name):
        return [json.loads(line) for line in (dataset / name).read_text(encoding="utf-8").splitlines()]

    train = read("train.jsonl")
    # 2 plain examples + the split one (the whole step and its two parts)
    assert [r["worksheet"] for r in train] == ["batch1-001", "batch1-002"] + ["batch1-003"] * 3
    assert json.loads(train[2]["completion"])["split_points"] == [2]
    assert [r["subject"] for r in read("test.jsonl")] == ["economics"]
    assert {r["worksheet"]: r["reasons"] for r in read("rejected.jsonl")} == {
        "batch1-004": ["done_when_new_number"],
        "batch1-005": ["rules_would_split"],
        "batch1-006": ["split_not_on_unit_boundary"],
    }
    report = json.loads((dataset / "report.json").read_text(encoding="utf-8"))
    assert report["worksheets_skipped"] == {"unreadable example line": 1}


def test_example_prompts_show_split_anchors_not_unit_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK", tmp_path / "work")
    pipeline.main(["example-prompts"])
    prompts = sorted((tmp_path / "work" / "prompts" / "examples").glob("*.txt"))
    assert len(prompts) == len(pipeline.SUBJECTS)
    text = prompts[0].read_text(encoding="utf-8")
    assert '"split_before": ["Then list two events that"]' in text
    assert "split_points" not in text and "{{" not in text


# --- Section-role labels ----------------------------------------------------------

BRIEF_SHEET = (
    "Group Project: Campus Recycling App\n"
    "This project is worth 30% of your module mark and is due on Friday 12 December.\n\n"
    "Background\nStudents throw recyclable waste into general bins because recycling points are hard to find.\n"
    "Your Tasks\n"
    "• Write a two-page problem statement describing who struggles to recycle and why.\n"
    "• Produce three low-fidelity wireframes of the main screens of the app.\n"
    "How to Hand In\nUpload a single PDF to the course page. Late work loses 10% of the mark per day.\n"
)
BRIEF_ROLES = {"doc_type": "brief", "roles": ["overview", "overview", "deliverable", "submission"]}


def test_role_labels_are_checked_by_the_shipped_parser():
    prompt, completion, reasons = pipeline.role_example(BRIEF_SHEET, json.dumps(BRIEF_ROLES))
    assert reasons == [] and json.loads(completion) == BRIEF_ROLES
    assert prompt.startswith(pipeline.build_role_prompt.__globals__["ROLE_INSTRUCTIONS"])
    assert pipeline.role_example(BRIEF_SHEET, json.dumps({**BRIEF_ROLES, "roles": ["overview"]}))[2] == ["bad_roles"]
    no_deliverable = {**BRIEF_ROLES, "roles": ["overview", "overview", "reference", "submission"]}
    assert pipeline.role_example(BRIEF_SHEET, json.dumps(no_deliverable))[2] == ["brief_without_deliverable"]


def test_role_labels_decide_how_documents_are_cut_for_chunk_labelling(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK", tmp_path / "work")
    monkeypatch.setattr(pipeline, "DATASET", tmp_path / "dataset")
    pipeline.main(["plan", "--count", "2"])
    spec = pipeline._read_plan()[0]
    pipeline._worksheet_path(spec).write_text(BRIEF_SHEET, encoding="utf-8")

    pipeline.main(["--stub-embeddings", "role-prompts"])
    role_prompt = (tmp_path / "work" / "prompts" / "roles" / f"{spec['id']}.txt").read_text(encoding="utf-8")
    assert '"Your Tasks"' in role_prompt

    # Without role labels the rules read it as a worksheet; with them it is a brief.
    assert [c.title for c in pipeline.chunk_worksheet(BRIEF_SHEET)][0] != "Read the assignment overview"
    (tmp_path / "work" / "raw" / "roles" / f"{spec['id']}.json").write_text(
        "```json\n" + json.dumps(BRIEF_ROLES) + "\n```", encoding="utf-8")
    pipeline.main(["--stub-embeddings", "label-prompts"])
    label_prompt = (tmp_path / "work" / "prompts" / "labels" / f"{spec['id']}.txt").read_text(encoding="utf-8")
    assert "label these 4 steps" in label_prompt  # overview, two deliverables, final check: all need a summary

    pipeline.main(["--stub-embeddings", "assemble"])
    rows = [json.loads(line) for line in
            (tmp_path / "dataset" / f"{spec['split']}.jsonl").read_text(encoding="utf-8").splitlines()]
    role_rows = [r for r in rows if r["task"] == "roles"]
    assert len(role_rows) == 1 and json.loads(role_rows[0]["completion"]) == BRIEF_ROLES
    assert role_rows[0]["cleaned"].startswith("Group Project")


# --- Batching ---------------------------------------------------------------------

def test_batches_bundle_waiting_prompts_and_split_replies_back(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pipeline, "WORK", tmp_path / "work")
    pipeline.main(["plan", "--count", "5"])
    work = tmp_path / "work"
    (work / "raw" / "worksheets" / "w0000.txt").write_text("already answered", encoding="utf-8")

    pipeline.main(["batch", "worksheets", "--size", "3"])
    batches = sorted((work / "batches").glob("worksheets-*.txt"))
    assert [b.name for b in batches] == ["worksheets-001.txt", "worksheets-002.txt"]  # 4 waiting, 3 per file
    first = batches[0].read_text(encoding="utf-8")
    assert "===== w0001 =====" in first and "w0000" not in first

    reply = "===== w0001 =====\nSheet one.\n\n===== w0002 =====\n```\nSheet two.\n```\n===== w9999 =====\nStray.\n"
    (work / "batches" / "answers" / "worksheets-001.txt").write_text(reply, encoding="utf-8")
    pipeline.main(["unbatch", "worksheets"])

    assert (work / "raw" / "worksheets" / "w0001.txt").read_text(encoding="utf-8") == "Sheet one.\n"
    assert (work / "raw" / "worksheets" / "w0002.txt").read_text(encoding="utf-8") == "Sheet two.\n"
    out = capsys.readouterr().out
    assert "2 answers written" in out and "w9999" in out and "2 prompts still have no answer" in out
