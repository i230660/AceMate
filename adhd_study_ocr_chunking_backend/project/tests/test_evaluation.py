"""
Tests for the offline evaluation in evaluation/ (not shipped). The "model"
here is a plain function, so the whole prepare -> answer -> report loop runs
on local files.
"""

from __future__ import annotations

import json
import zipfile

from app.chunking.refine import build_prompt, split_units
from evaluation import core, run

ONE = "Convert the binary number 1011 to decimal and show your working."
TWO = ("Write pseudocode that finds the largest number in a list. "
       "Then explain in one sentence why you start from the first item.")


def _row(row_id, body, gold):
    return {"id": row_id, "prompt": build_prompt(split_units(body)), "completion": json.dumps(gold)}


def _answer(title, done_when="you've written it out in full.", points=()):
    return json.dumps({"title": title, "summary": "Do the step as it is written.", "done_when": done_when,
                       "needs_split": bool(points), "split_points": list(points)})


INPUTS = {
    "examples": "Step:\n[1] An example step.\n" + _answer("Draft an example"),
    "simulated": [
        _row("a-001.0", ONE, json.loads(_answer("Decode a binary number"))),
        _row("a-002.0", TWO, json.loads(_answer("Write and justify pseudocode", points=[2]))),
    ],
    "real": [],
}


def fake_model(prompt: str) -> str:
    """Splits the two-sentence step, titles everything else by its first verb."""
    if "Now the step to label:" not in prompt:
        return "not a role answer"  # the role prompt: refused, so the rules decide
    step = prompt.split("Now the step to label:")[1].split("Step:")[1]
    if "[2] Then explain" in step:
        return _answer("Write and justify pseudocode", points=[2])
    if "pseudocode" in step:
        return _answer("Draft the largest-number pseudocode")
    if "explain" in step.lower():
        return _answer("Justify the starting item")
    return "```json\n" + _answer("Decode a binary number") + "\n```"  # fenced: must be refused


def test_prompt_round_trips_through_chunk_reconstruction():
    chunk = core.chunk_from_prompt(build_prompt(split_units(TWO), "Shared line."))
    assert chunk.shared_instruction == "Shared line."
    assert chunk.content == "Shared line.\n" + TWO.replace(". Then", ".\nThen")


def test_few_shot_prompt_keeps_instructions_first_and_step_last():
    prompt = core.with_examples(INPUTS["simulated"][0]["prompt"], INPUTS["examples"])
    assert prompt.startswith(core.INSTRUCTIONS)
    assert prompt.index("Examples:") < prompt.index("Now the step to label:") < prompt.index("[1] Convert")


def test_rule_only_system_never_splits_and_fails_the_validator():
    summary = core.evaluate(INPUTS, None)["simulated"]["summary"]
    assert summary["validator_pass_rate"] == 0.0
    assert summary["model_calls"] == 0
    assert (summary["split_accuracy"], summary["split_recall"]) == (0.5, 0.0)


def test_model_system_is_scored_on_format_splits_and_validator():
    summary = core.evaluate(INPUTS, fake_model)["simulated"]["summary"]
    # 3 final chunks: the fenced answer fell back (fails), the two split parts pass.
    assert summary["chunks_out"] == 3
    assert summary["validator_pass_rate"] == round(2 / 3, 3)
    assert summary["refused_by_reason"] == {"bad_format": 1}
    assert summary["model_calls"] == 4
    assert (summary["split_accuracy"], summary["split_precision"], summary["split_recall"]) == (1.0, 1.0, 1.0)
    assert summary["split_points_exact"] == 1.0


def test_saved_answers_replay_to_the_same_scores(tmp_path):
    path = tmp_path / "responses.jsonl"
    assert core.fill_cache(INPUTS, fake_model, str(path)) == 4
    # A second run sends nothing new to the model.
    assert core.fill_cache(INPUTS, lambda prompt: 1 / 0, str(path)) == 4

    live = core.evaluate(INPUTS, fake_model)["simulated"]["summary"]
    replayed = core.evaluate(INPUTS, core.replay(core.load_cache(path)))["simulated"]["summary"]
    assert replayed == live


def test_prepare_and_report_on_local_files(tmp_path, monkeypatch, capsys):
    real = tmp_path / "real_test"
    real.mkdir()
    (real / "sheet1.txt").write_text(
        "S1: Rewrite (5 min)\n1. Rewrite the weak survey item so that it is neutral and has a clear scale.\n"
        "2. State the null hypothesis for the fertiliser crop yield test.\n", encoding="utf-8")
    test_set = tmp_path / "test.jsonl"
    test_set.write_text("\n".join(json.dumps(r) for r in INPUTS["simulated"]), encoding="utf-8")
    monkeypatch.setattr(run, "WORK", tmp_path / "work")
    monkeypatch.setattr(run, "REAL", real)
    monkeypatch.setattr(run, "TEST_SET", test_set)

    run.main(["--stub-embeddings", "prepare"])
    names = zipfile.ZipFile(tmp_path / "work" / "bundle.zip").namelist()
    assert {"eval_input.json", "evaluation/core.py", "app/chunking/refine.py"} <= set(names)
    assert not any(name.startswith(("data_gen", "tests", "evaluation/real_test")) for name in names)

    inputs = json.loads((tmp_path / "work" / "eval_input.json").read_text(encoding="utf-8"))
    assert len(inputs["real"][0]["worksheet_chunks"]) == 2 and "Pick method: course sections case" in inputs["examples"]

    run.main(["report"])
    assert "only the rule-only system is shown" in capsys.readouterr().out

    core.fill_cache(inputs, lambda prompt: _answer("Rewrite the survey question")
                    if "survey item" in prompt.split("Now the step to label:")[-1] else fake_model(prompt),
                    str(tmp_path / "work" / "responses_baseline.jsonl"))
    run.main(["report", "--name", "baseline"])
    out = capsys.readouterr().out
    assert "Simulated-to-real gap in validator pass rate (baseline)" in out and "WARNING" not in out
    report = json.loads((tmp_path / "work" / "report_baseline.json").read_text(encoding="utf-8"))
    assert report["rules"]["real"]["validator_pass_rate"] == 0.0
    assert report["baseline"]["real"]["has_model_title_and_done_when"] == 0.5
    assert "Rewrite the survey question" in (tmp_path / "work" / "review_baseline.md").read_text(encoding="utf-8")


def test_rows_built_with_older_instructions_still_read_correctly():
    old_prompt = "Some older wording of the instructions.\n\nShared instruction: Pick one.\nStep:\n[1] Case: a long one."
    chunk = core.chunk_from_prompt(old_prompt)
    assert (chunk.shared_instruction, chunk.content) == ("Pick one.", "Pick one.\nCase: a long one.")


def test_role_task_is_scored_against_gold_labels_for_rules_and_model():
    from app.preprocessing.text_cleaner import clean_text

    cleaned = clean_text(
        "Group Project: Campus Recycling App\nThis project is worth 30% and is due on Friday.\n\n"
        "Your Tasks\n• Write a two-page problem statement about recycling on campus.\n"
        "How to Hand In\nUpload a single PDF to the course page before the deadline.\n"
    )
    gold = {"doc_type": "brief", "roles": ["overview", "deliverable", "submission"]}
    inputs = {**INPUTS, "simulated": [], "roles": [{"id": "d#roles", "cleaned": cleaned, "completion": json.dumps(gold)}]}

    rules = core.evaluate(inputs, None)["roles"]["summary"]
    assert rules["doc_type_accuracy"] == 0.0  # no metadata block: the rules call it a worksheet

    model = core.evaluate(inputs, lambda prompt: json.dumps(gold) if "Sections:" in prompt else "{}")["roles"]["summary"]
    assert (model["doc_type_accuracy"], model["role_accuracy"]) == (1.0, 1.0)
