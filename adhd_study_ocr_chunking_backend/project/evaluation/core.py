# OFFLINE EVALUATION - NOT PART OF THE SHIPPED SYSTEM. Scoring shared by the Colab notebook and the local report

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Dict, List, Optional

from app.chunking.brief import brief_chunks
from app.chunking.refine import (
    INSTRUCTIONS,
    RefinementError,
    chunk_body,
    parse_refinement,
    refine_chunks,
    split_units,
)
from app.chunking.roles import decide
from app.chunking.validator import validate_chunks
from app.models.schemas import Chunk

Generate = Callable[[str], str]


# --- Prompts ----------------------------------------------------------------------

# Put few-shot examples between the instructions and the step
def with_examples(prompt: str, examples: str) -> str:
    if not examples:
        return prompt
    step = prompt[len(INSTRUCTIONS):].strip()
    return f"{INSTRUCTIONS}\n\nExamples:\n\n{examples}\n\nNow the step to label:\n\n{step}"


# Rebuild the chunk a test prompt was made from
def chunk_from_prompt(prompt: str, chunk_id: int = 1) -> Chunk:
    head, _, tail = prompt.rpartition("Step:\n")
    shared = ""
    if "Shared instruction: " in head:
        shared = head.rsplit("Shared instruction: ", 1)[1].strip()
    body = "\n".join(line.split("] ", 1)[1] for line in tail.splitlines() if "] " in line)
    content = f"{shared}\n{body}" if shared else body
    return Chunk(id=chunk_id, title="", content=content, word_count=len(content.split()),
                 source_sentences=[], type="task", shared_instruction=shared)


# --- Running a system ---------------------------------------------------------------

# Counts model calls and refused answers in one run
class Tally:

    # Start all counts at zero
    def __init__(self) -> None:
        self.calls = 0
        self.refused: Counter = Counter()
        self.roles_refused = 0

    # Wrap a model so every call is counted
    def wrap(self, generate: Generate) -> Generate:
        # Count the call, then pass it on
        def counted(prompt: str) -> str:
            self.calls += 1
            return generate(prompt)
        return counted

    # Count a refused chunk answer by reason
    def on_error(self, _chunk: Chunk, error: RefinementError) -> None:
        self.refused.update(error.reasons)

    # Count a refused role answer
    def on_role_error(self, _error) -> None:
        self.roles_refused += 1


# Score one simulated step against its gold label
def _score_simulated(row: dict, generate: Optional[Generate], tally: Tally) -> dict:
    chunk = chunk_from_prompt(row["prompt"])
    gold = json.loads(row["completion"])
    answers: List[str] = []

    # Keep the model's raw answers for split scoring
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


# Score one real document through the whole pipeline
def _score_real(sheet: dict, generate: Optional[Generate], role_model: Optional[Generate], tally: Tally) -> dict:
    decision = decide(sheet["cleaned"], role_model, tally.on_role_error)
    if decision.doc_type == "brief":
        chunks = brief_chunks(decision.front, decision.sections)
    else:
        chunks = [Chunk(**c) for c in sheet["worksheet_chunks"]]
    result = refine_chunks(chunks, tally.wrap(generate), tally.on_error) if generate else chunks
    report = validate_chunks(result, decision.doc_type)
    return {
        "id": sheet["id"],
        "doc_type": decision.doc_type,
        "chunks_before": len(chunks),
        "chunks": [asdict(c) for c in result],
        "passed": [c.passed for c in report.chunks],
        "reasons": [r for c in report.chunks for r in c.reasons],
    }


# Totals for one set: pass rate, refusals, split accuracy
def _summarise(items: List[dict], tally: Tally, simulated: bool) -> dict:
    passed = [p for item in items for p in item["passed"]]
    chunks = [c for item in items for c in item["chunks"]]
    summary = {
        "items": len(items),
        "chunks_out": len(chunks),
        "validator_pass_rate": _rate(sum(passed), len(passed)),
        # A refused answer leaves a generic "Done when" but never a summary.
        "has_model_title_and_done_when": _rate(sum(1 for c in chunks if c["summary"]), len(chunks)),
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
        summary["read_as_brief"] = sum(1 for i in items if i["doc_type"] == "brief")
        summary["role_answers_refused"] = tally.roles_refused
    return summary


# Score one document's type and section roles against gold
def _score_roles(row: dict, role_model: Optional[Generate], tally: Tally) -> dict:
    gold = json.loads(row["completion"])
    decision = decide(row["cleaned"], role_model, tally.on_role_error)
    roles = [s.role for s in decision.sections if not s.container]
    return {
        "id": row["id"],
        "source": decision.source,
        "doc_type_correct": decision.doc_type == gold["doc_type"],
        "roles_correct": sum(1 for p, g in zip(roles, gold["roles"]) if p == g),
        "roles_total": len(gold["roles"]),
        "confusions": [f"{g}->{p}" for p, g in zip(roles, gold["roles"]) if p != g],
    }


# Totals for the role task
def _summarise_roles(items: List[dict], tally: Tally) -> dict:
    return {
        "items": len(items),
        "doc_type_accuracy": _rate(sum(i["doc_type_correct"] for i in items), len(items)),
        "role_accuracy": _rate(sum(i["roles_correct"] for i in items), sum(i["roles_total"] for i in items)),
        "role_answers_refused": tally.roles_refused,
        "top_confusions": dict(Counter(c for i in items for c in i["confusions"]).most_common(8)),
    }


# part/whole rounded, or None if whole is 0
def _rate(part: int, whole: int) -> Optional[float]:
    return round(part / whole, 3) if whole else None


# Run one system (or rules only) over every test set
def evaluate(inputs: dict, generate: Optional[Generate]) -> dict:
    # Few-shot examples are only used for the chunk task
    model = (lambda prompt: generate(with_examples(prompt, inputs["examples"]))) if generate else None
    results = {}

    tally = Tally()
    items = [_score_simulated(row, model, tally) for row in inputs["simulated"]]
    results["simulated"] = {"summary": _summarise(items, tally, True), "items": items}

    tally = Tally()
    items = [_score_real(sheet, model, generate, tally) for sheet in inputs["real"]]
    results["real"] = {"summary": _summarise(items, tally, False), "items": items}

    tally = Tally()
    items = [_score_roles(row, generate, tally) for row in inputs.get("roles", [])]
    results["roles"] = {"summary": _summarise_roles(items, tally), "items": items}
    return results


# --- Saved answers ------------------------------------------------------------------

# Load saved model answers
def load_cache(path: Path) -> Dict[str, str]:
    if not Path(path).exists():
        return {}
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["prompt"]: row["completion"] for row in rows}


# Colab side: run the model on every prompt and save the answers
def fill_cache(inputs: dict, generate: Generate, path: str = "responses.jsonl") -> int:
    cache = load_cache(Path(path))

    # Answer a prompt and save it
    def remembering(prompt: str) -> str:
        if prompt not in cache:
            cache[prompt] = generate(prompt)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps({"prompt": prompt, "completion": cache[prompt]}, ensure_ascii=False) + "\n")
        return cache[prompt]

    evaluate(inputs, remembering)
    return len(cache)


# Local side: answer prompts from the saved file
def replay(cache: Dict[str, str]) -> Generate:
    return lambda prompt: cache.get(prompt, "")
