"""
OFFLINE EVALUATION - NOT PART OF THE SHIPPED SYSTEM.

Scoring logic shared by the two places an evaluation runs:

  - the GPU notebook, where `fill_cache` drives a real model through every
    prompt the evaluation needs and saves its answers to a file;
  - your own machine, where `evaluate` replays those saved answers through
    the same code and computes the metrics.

Because both sides run this one module, the model only ever has to be run
once per system, and the numbers can be recomputed later without a GPU.
Nothing here calls a model API: `generate` is any function from a prompt to
text, supplied by the caller.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Dict, List, Optional

from app.chunking.refine import (
    INSTRUCTIONS,
    RefinementError,
    chunk_body,
    parse_refinement,
    refine_chunks,
    split_units,
)
from app.chunking.validator import validate_chunks
from app.models.schemas import Chunk

Generate = Callable[[str], str]


# --- Prompts ----------------------------------------------------------------------

def with_examples(prompt: str, examples: str) -> str:
    """Insert the few-shot examples between the instructions and the step."""
    if not examples:
        return prompt
    step = prompt[len(INSTRUCTIONS):].strip()
    return f"{INSTRUCTIONS}\n\nExamples:\n\n{examples}\n\nNow the step to label:\n\n{step}"


def chunk_from_prompt(prompt: str, chunk_id: int = 1) -> Chunk:
    """
    Rebuild the chunk a dataset row's prompt was made from. The step is found
    by its own markers rather than by the length of the current instructions,
    so a dataset built with an older wording of the instructions still reads
    correctly.
    """
    head, _, tail = prompt.rpartition("Step:\n")
    shared = ""
    if "Shared instruction: " in head:
        shared = head.rsplit("Shared instruction: ", 1)[1].strip()
    body = "\n".join(line.split("] ", 1)[1] for line in tail.splitlines() if "] " in line)
    content = f"{shared}\n{body}" if shared else body
    return Chunk(id=chunk_id, title="", content=content, word_count=len(content.split()),
                 source_sentences=[], type="task", shared_instruction=shared)


# --- Running a system ---------------------------------------------------------------

class Tally:
    """Counts what happened to the model's answers during one run."""

    def __init__(self) -> None:
        self.calls = 0
        self.refused: Counter = Counter()

    def wrap(self, generate: Generate) -> Generate:
        def counted(prompt: str) -> str:
            self.calls += 1
            return generate(prompt)
        return counted

    def on_error(self, _chunk: Chunk, error: RefinementError) -> None:
        self.refused.update(error.reasons)


def _score_simulated(row: dict, generate: Optional[Generate], tally: Tally) -> dict:
    """One simulated test step: refine it, then compare with its gold label."""
    chunk = chunk_from_prompt(row["prompt"])
    gold = json.loads(row["completion"])
    answers: List[str] = []

    def recording(prompt: str) -> str:
        answers.append(generate(prompt))
        return answers[-1]

    result = refine_chunks([chunk], tally.wrap(recording), tally.on_error) if generate else [chunk]

    predicted = None
    if answers:
        try:
            predicted = parse_refinement(answers[0], len(split_units(chunk_body(chunk))))
        except RefinementError:
            pass
    report = validate_chunks(result)
    return {
        "id": row["id"],
        "body": chunk.content,
        "gold": gold,
        "chunks": [asdict(c) for c in result],
        "format_ok": predicted is not None,
        "gold_split": gold["needs_split"],
        # An unusable answer leaves the chunk whole, so it counts as "no split".
        "pred_split": bool(predicted and predicted.needs_split),
        "points_match": bool(predicted) and predicted.split_points == gold["split_points"],
        "passed": [c.passed for c in report.chunks],
        "reasons": [r for c in report.chunks for r in c.reasons],
    }


def _score_real(sheet: dict, generate: Optional[Generate], tally: Tally) -> dict:
    """One real worksheet: refine every chunk, validate the whole sheet."""
    chunks = [Chunk(**c) for c in sheet["chunks"]]
    result = refine_chunks(chunks, tally.wrap(generate), tally.on_error) if generate else chunks
    report = validate_chunks(result)
    return {
        "id": sheet["id"],
        "chunks_before": len(chunks),
        "chunks": [asdict(c) for c in result],
        "passed": [c.passed for c in report.chunks],
        "reasons": [r for c in report.chunks for r in c.reasons],
    }


def _summarise(items: List[dict], tally: Tally, simulated: bool) -> dict:
    passed = [p for item in items for p in item["passed"]]
    chunks = [c for item in items for c in item["chunks"]]
    summary = {
        "items": len(items),
        "chunks_out": len(chunks),
        "validator_pass_rate": _rate(sum(passed), len(passed)),
        "has_model_title_and_done_when": _rate(sum(1 for c in chunks if c["done_when"]), len(chunks)),
        "model_calls": tally.calls,
        "answers_refused": _rate(sum(tally.refused.values()), tally.calls),
        "bad_format": _rate(tally.refused["bad_format"], tally.calls),
        "refused_by_reason": dict(sorted(tally.refused.items())),
        "validator_failures": dict(sorted(Counter(r for item in items for r in item["reasons"]).items())),
    }
    if simulated:
        gold_split = [i for i in items if i["gold_split"]]
        pred_split = [i for i in items if i["pred_split"]]
        both = [i for i in gold_split if i["pred_split"]]
        summary.update({
            "split_accuracy": _rate(sum(1 for i in items if i["gold_split"] == i["pred_split"]), len(items)),
            "split_precision": _rate(len(both), len(pred_split)),
            "split_recall": _rate(len(both), len(gold_split)),
            "split_points_exact": _rate(sum(1 for i in gold_split if i["points_match"]), len(gold_split)),
            "gold_splits": len(gold_split),
        })
    else:
        before = sum(i["chunks_before"] for i in items)
        summary["chunks_added_by_splits"] = len(chunks) - before
    return summary


def _rate(part: int, whole: int) -> Optional[float]:
    return round(part / whole, 3) if whole else None


def evaluate(inputs: dict, generate: Optional[Generate]) -> dict:
    """
    Run one system over the simulated test set and the real worksheets.
    `generate=None` is the rule-only system: no model, nothing refined.
    """
    model = (lambda prompt: generate(with_examples(prompt, inputs["examples"]))) if generate else None
    results = {}
    for name, score, simulated in (("simulated", _score_simulated, True), ("real", _score_real, False)):
        tally = Tally()
        items = [score(item, model, tally) for item in inputs[name]]
        results[name] = {"summary": _summarise(items, tally, simulated), "items": items}
    return results


# --- Saved answers ------------------------------------------------------------------

def load_cache(path: Path) -> Dict[str, str]:
    if not Path(path).exists():
        return {}
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["prompt"]: row["completion"] for row in rows}


def fill_cache(inputs: dict, generate: Generate, path: str = "responses.jsonl") -> int:
    """
    Notebook side: run the model on every prompt the evaluation asks for and
    append each answer to `path`. Safe to rerun after an interruption; prompts
    already answered are not sent again. Returns the number of answers saved.
    """
    cache = load_cache(Path(path))

    def remembering(prompt: str) -> str:
        if prompt not in cache:
            cache[prompt] = generate(prompt)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps({"prompt": prompt, "completion": cache[prompt]}, ensure_ascii=False) + "\n")
        return cache[prompt]

    evaluate(inputs, remembering)
    return len(cache)


def replay(cache: Dict[str, str]) -> Generate:
    """Local side: answer from the saved file. A prompt with no saved answer
    gets an empty one, which the parser refuses and the report counts."""
    return lambda prompt: cache.get(prompt, "")
