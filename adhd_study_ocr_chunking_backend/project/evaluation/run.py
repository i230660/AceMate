"""
OFFLINE EVALUATION - NOT PART OF THE SHIPPED SYSTEM.

Compares the rule-only chunker with a model-assisted system on two sets:
the simulated test set (data_gen/dataset/test.jsonl) and your real
worksheets (evaluation/real_test/). Only reads and writes local files; the
model itself runs in the Colab notebook, on open weights, with no API.

    python -m evaluation.run prepare
        -> writes evaluation/work/bundle.zip
        -> you: open baseline_runner.ipynb in Colab, upload bundle.zip, run
                all cells, save the downloaded file as
                evaluation/work/responses_baseline.jsonl
    python -m evaluation.run report --name baseline
        -> prints the comparison, writes report_baseline.json and
           review_baseline.md into evaluation/work/

Run from the project directory. See evaluation/README.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from app.chunking import chunker
from app.chunking.refine import INSTRUCTIONS, build_prompt, split_units
from app.preprocessing.text_cleaner import clean_text
from evaluation.core import evaluate, load_cache, replay

PROJECT = Path(__file__).parent.parent
HERE = Path(__file__).parent
WORK = HERE / "work"
REAL = HERE / "real_test"
TEST_SET = PROJECT / "data_gen" / "dataset" / "test.jsonl"
SEEDS = PROJECT / "data_gen" / "seeds.jsonl"

# Which seed examples go in the prompt (line numbers in seeds.jsonl, from 1):
# eight of the fourteen, covering every task type, two of them splits.
FEW_SHOT_SEEDS = [1, 2, 3, 5, 7, 8, 9, 12]

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}


def few_shot_examples() -> str:
    seeds = [json.loads(line) for line in SEEDS.read_text(encoding="utf-8").splitlines() if line.strip()]
    blocks = []
    for number in FEW_SHOT_SEEDS:
        seed = seeds[number - 1]
        step = build_prompt(split_units(seed["body"]), seed["shared_instruction"])[len(INSTRUCTIONS):].strip()
        blocks.append(f"{step}\n{json.dumps(seed['answer'], ensure_ascii=False)}")
    return "\n\n".join(blocks)


def _read_real(path: Path) -> str:
    if path.suffix.lower() in _IMAGE_SUFFIXES:
        from app.ocr.ocr_service import run_ocr  # heavy; only when a photo is present

        return run_ocr(str(path)).raw_text
    return path.read_text(encoding="utf-8")


def build_inputs(real_dir: Path = None) -> dict:
    """Everything a system is evaluated on, as plain data."""
    simulated = []
    if TEST_SET.exists():
        rows = [json.loads(line) for line in TEST_SET.read_text(encoding="utf-8").splitlines() if line.strip()]
        # Rows ending ".0" are whole steps; the others are the gold parts of a
        # split, which the evaluation reaches by splitting, not as inputs.
        simulated = [r for r in rows if r.get("task", "refine") == "refine" and r["id"].endswith(".0")]
        roles = [r for r in rows if r.get("task") == "roles"]
    else:
        roles = []

    real = []
    real_dir = real_dir or REAL
    real_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(p for p in real_dir.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES | {".txt"}):
        cleaned = clean_text(_read_real(path))
        # The worksheet path needs the embedding model, so it is run here; the
        # brief path is run at scoring time, from whatever roles are decided.
        worksheet = chunker.worksheet_chunks(cleaned).chunks
        real.append({"id": path.name, "cleaned": cleaned, "worksheet_chunks": [asdict(c) for c in worksheet]})

    return {"examples": few_shot_examples(), "simulated": simulated, "real": real, "roles": roles}


def cmd_prepare(args: argparse.Namespace) -> None:
    inputs = build_inputs(Path(args.real_dir) if args.real_dir else None)
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "eval_input.json").write_text(json.dumps(inputs, ensure_ascii=False), encoding="utf-8")

    bundle = WORK / "bundle.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
        for source in sorted((PROJECT / "app").rglob("*.py")):
            archive.write(source, source.relative_to(PROJECT).as_posix())
        archive.write(HERE / "core.py", "evaluation/core.py")
        archive.writestr("evaluation/__init__.py", "")
        archive.write(WORK / "eval_input.json", "eval_input.json")

    print(f"simulated test steps: {len(inputs['simulated'])}")
    print(f"labelled test documents (roles): {len(inputs['roles'])}")
    print(f"real documents: {len(inputs['real'])}")
    if not inputs["real"]:
        print(f"  none found: put .txt files or photos of real documents in {args.real_dir or REAL}")
    print(f"Upload {bundle} to the Colab notebook (evaluation/baseline_runner.ipynb)")


# --- Report -------------------------------------------------------------------------

_ROWS = [
    ("validator_pass_rate", "Validator pass rate"),
    ("has_model_title_and_done_when", "Chunks with model title + Done when"),
    ("answers_refused", "Model answers refused"),
    ("bad_format", "  of which bad format"),
    ("split_accuracy", "Split decision accuracy"),
    ("split_precision", "Split precision"),
    ("split_recall", "Split recall"),
    ("split_points_exact", "Split point exact (gold splits)"),
]


def _cell(value: Optional[float]) -> str:
    return "   n/a" if value is None else f"{value:6.1%}"


def comparison_table(rules: dict, model: Optional[dict], name: str) -> str:
    columns = [("rules", rules)] + ([(name, model)] if model else [])
    header = f"{'':38}" + "".join(f"{label + ' sim':>14}{label + ' real':>14}" for label, _ in columns)
    lines = [header, "-" * len(header)]
    for key, title in _ROWS:
        line = f"{title:38}"
        for _, result in columns:
            line += "".join(f"{_cell(result[part]['summary'].get(key)):>14}" for part in ("simulated", "real"))
        lines.append(line)
    lines.append("")
    for label, result in columns:
        r, real = result["roles"]["summary"], result["real"]["summary"]
        lines.append(
            f"{label:>10}: doc type accuracy {_cell(r['doc_type_accuracy']).strip()}, "
            f"section role accuracy {_cell(r['role_accuracy']).strip()} ({r['items']} labelled documents); "
            f"real documents read as briefs: {real['read_as_brief']} of {real['items']}"
        )
    if model:
        sim, real = (model[part]["summary"]["validator_pass_rate"] for part in ("simulated", "real"))
        if sim is not None and real is not None:
            lines.append(f"\nSimulated-to-real gap in validator pass rate ({name}): {sim - real:+.1%}")
    return "\n".join(lines)


def review_sheet(result: dict, name: str, limit: int) -> str:
    lines = [f"# Review: {name}", "",
             "Score each title and Done when: 2 = good, 1 = usable, 0 = wrong or misleading.", ""]
    for part in ("simulated", "real"):
        lines += [f"## {part}", ""]
        shown = 0
        for item in result[part]["items"]:
            for chunk in item["chunks"]:
                if shown >= limit or not chunk["done_when"]:
                    continue
                shown += 1
                lines += [f"### {item['id']} / chunk {chunk['id']}", "", "```", chunk["content"], "```", "",
                          f"- title: **{chunk['title']}**", f"- done when: **{chunk['done_when']}**"]
                if part == "simulated" and len(item["chunks"]) == 1:
                    lines.append(f"- gold: {item['gold']['title']} | {item['gold']['done_when']}")
                lines += ["- title score: __   done-when score: __   gives the answer away? __", ""]
    return "\n".join(lines)


def cmd_report(args: argparse.Namespace) -> None:
    input_path = WORK / "eval_input.json"
    if not input_path.exists():
        sys.exit("Nothing prepared yet. Run: python -m evaluation.run prepare")
    inputs = json.loads(input_path.read_text(encoding="utf-8"))
    if args.zero_shot:
        # A fine-tuned model is prompted without examples, as it is served.
        inputs["examples"] = ""

    rules = evaluate(inputs, None)
    model = None
    responses = WORK / f"responses_{args.name}.jsonl"
    if responses.exists():
        cache = load_cache(responses)
        missing: List[str] = []

        def generate(prompt: str) -> str:
            if prompt not in cache:
                missing.append(prompt)
            return replay(cache)(prompt)

        model = evaluate(inputs, generate)
        if missing:
            print(f"WARNING: {len(missing)} prompts have no saved answer in {responses.name}; "
                  "they count as refused. Was the notebook run on this exact bundle?\n")
        (WORK / f"report_{args.name}.json").write_text(json.dumps(
            {"rules": {p: rules[p]["summary"] for p in rules}, args.name: {p: model[p]["summary"] for p in model},
             # Per document, so a blind test can be reported without anyone reading it.
             "real_documents": [{"id": i["id"], "doc_type": i["doc_type"], "chunks": len(i["chunks"]),
                                 "passed": sum(i["passed"])} for i in model["real"]["items"]]},
            indent=2), encoding="utf-8")
        (WORK / f"review_{args.name}.md").write_text(review_sheet(model, args.name, args.review), encoding="utf-8")
    else:
        print(f"No {responses.name} yet, so only the rule-only system is shown.\n")

    print(comparison_table(rules, model, args.name))
    for label, result in [("rules", rules)] + ([(args.name, model)] if model else []):
        for part in ("simulated", "real"):
            summary = result[part]["summary"]
            print(f"\n{label} / {part}: {summary['items']} items, {summary['chunks_out']} chunks")
            print(f"  validator failures: {summary['validator_failures']}")
            if summary["refused_by_reason"]:
                print(f"  refused answers:    {summary['refused_by_reason']}")
    if model:
        print(f"\nReview sheet for manual scoring: {WORK / f'review_{args.name}.md'}")


def _use_stub_embeddings() -> None:
    """Dry runs only: chunk real worksheets without loading MiniLM."""
    import numpy as np

    def identical(sentences):
        vectors = np.zeros((len(sentences), 4), dtype=np.float32)
        vectors[:, 0] = 1.0
        return vectors

    chunker.embed_sentences = identical


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stub-embeddings", action="store_true",
                        help="dry runs only: chunk without loading the MiniLM model")
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--real-dir", help="folder of real documents to score (default: evaluation/real_test); "
                                            "use evaluation/blind_test for the blind test")
    prepare.set_defaults(run=cmd_prepare)
    report = commands.add_parser("report")
    report.add_argument("--name", default="baseline", help="which responses_<name>.jsonl to score")
    report.add_argument("--review", type=int, default=30, help="chunks per set in the review sheet")
    report.add_argument("--zero-shot", action="store_true",
                        help="score a model that was run without few-shot examples (the fine-tuned one)")
    report.set_defaults(run=cmd_report)

    args = parser.parse_args(argv)
    if args.stub_embeddings:
        _use_stub_embeddings()
    args.run(args)


if __name__ == "__main__":
    main()
