"""
OFFLINE DATASET GENERATION - NOT PART OF THE SHIPPED SYSTEM.

Builds the training/evaluation dataset for the chunk-refinement model. This
script only reads and writes local files. It never calls a model: the two
steps that need a "teacher" LLM are done by you, by running the prompt files
it writes through any LLM (hosted or local) and saving the answers.

    python -m data_gen.pipeline plan            write the plan + worksheet prompts
        -> you: run work/prompts/worksheets/*.txt, save each answer as
                work/raw/worksheets/<same name>
    python -m data_gen.pipeline noise           add noisy copies of some worksheets
    python -m data_gen.pipeline label-prompts   chunk the worksheets, write label prompts
        -> you: run work/prompts/labels/*.txt, save each answer as
                work/raw/labels/<id>.json
    python -m data_gen.pipeline assemble        validate, split, write dataset/

Run from the project directory. See data_gen/README.md for the full spec.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from app.chunking import brief, chunker
from app.chunking.refine import (
    INSTRUCTIONS,
    RefinementError,
    _split_parts,
    build_prompt,
    chunk_body,
    parse_refinement,
    refine_chunks,
    split_units,
)
from app.chunking.roles import MAX_SECTIONS, RoleError, build_role_prompt, labelled, parse_roles
from app.chunking.validator import title_reasons, validate_chunks
from app.models.schemas import Chunk
from app.preprocessing.text_cleaner import clean_text
from data_gen.noise import apply_noise

HERE = Path(__file__).parent
WORK = HERE / "work"
DATASET = HERE / "dataset"

# --- What gets generated ----------------------------------------------------------

SUBJECTS = [
    "human-computer interaction", "databases", "operating systems", "calculus",
    "essay writing", "chemistry lab reports", "statistics", "biology",
    "physics (mechanics)", "Python programming", "geography",
    "economics", "history source analysis", "psychology",
]

# Briefs come in many layouts on purpose: the section-role model has to judge
# sections by what they say, not by one course's headings.
BRIEF_TEMPLATES = {
    "brief_prose_deadline": (
        "An assignment brief with no metadata block: the deadline, weighting and team size are stated in "
        "an opening paragraph. Then sections such as 'Overview', 'Your Tasks' (a bulleted list where each "
        "bullet is one thing to produce), 'Marking Scheme' (a table with columns like Criterion, Marks, "
        "What we look for) and 'How to Hand In' (file format, where to upload, a late-work policy)."
    ),
    "brief_numbered_tasks": (
        "A project specification with a short 'Background' section, then 'Task 1', 'Task 2', 'Task 3' "
        "headings, each with a paragraph and two to four sub-bullets naming what to produce. Then "
        "'Assessment Criteria' as a bulleted list (no table) and 'Submission Requirements' with word "
        "limits, file naming and referencing rules."
    ),
    "brief_lab_report": (
        "A lab report brief: 'Aims', 'Equipment', a numbered 'Procedure' to carry out in the lab, 'What "
        "Your Report Must Include' (a list of report sections), a rubric written as prose paragraphs for "
        "excellent, adequate and weak reports, and 'Formatting and Submission'."
    ),
    "brief_essay_rubric": (
        "An essay assignment: the essay question in a short paragraph, 'Requirements' (word count, number "
        "of sources, citation style), a grading rubric table whose columns are levels (Excellent, Good, "
        "Needs Work) and whose rows are criteria, 'Example Thesis Statements' as reference, and a "
        "'Before You Submit' checklist."
    ),
    "brief_no_headings": (
        "A short assignment brief written as plain paragraphs with no headings at all: what to produce, "
        "how it will be graded, when and how to hand it in, all in prose, one topic per paragraph."
    ),
}

TEMPLATES = {
    **BRIEF_TEMPLATES,
    "assignment_brief": (
        "An assignment brief for a multi-week team deliverable, not a question sheet. Open with the "
        "course name and deliverable title, then a metadata block with one label per line and its "
        "value on the next line (Due, Weight, Format, Graded On, and two or three more). Then a short "
        "'why this exists' section; a 'Required Components' section with three or four numbered "
        "components, each listing one to three things to hand in (one per line, some lines adding a "
        "condition to the one above); a table comparing strong and weak submissions per component; "
        "and a submission checklist. Then an addendum with its own title and numbered sections: what "
        "one of the components must contain (a bulleted list after '... includes:'), a step-by-step "
        "process of five to seven numbered steps, a worked before/after example, and a short "
        "self-check list. Write every table one cell per line, as text copied out of a PDF does."
    ),
    "sections_with_tables": "Several labelled sections (S0, S1, S2 ...). Most sections hold one table of cases; each row is one case to work on.",
    "instruction_then_table": "An instruction block of two or three sentences, then a table the instruction applies to. Use different column names from the usual (not Case/Method/Justification).",
    "instruction_inside_table": "A table whose first row, after the header, is a merged instruction row telling the student what to do with the rows below it.",
    "numbered_dot": "A numbered list of tasks in the style '1.', '2.', '3.', some with a line of context above them.",
    "numbered_paren": "Tasks numbered '1)', '2)', with sub-parts '(a)', '(b)' under some of them.",
    "q_style": "Questions labelled 'Q1', 'Q2:', 'Question 3', grouped under two or three headings.",
    "free_text_prompts": "Free-text prompts: sentence starters ending in '...', and short paragraphs asking for a written response. No tables.",
    "reading_then_questions": "A reading passage of 120-200 words, then questions about it, then one small table to complete.",
    "lettered_parts": "One scenario described in a paragraph, followed by parts (a), (b), (c) ... that all refer back to it.",
    "checklist_bullets": "A checklist of steps written as bullets, mixing things to read, things to prepare and things to write.",
}

TASK_TYPES = {
    "choose_justify": "choose one option and justify it in one sentence",
    "rewrite": "rewrite or correct a given piece of text, code or working",
    "diagnose_mitigate": "identify what is wrong or risky, and say how to fix or reduce it",
    "write_paragraph": "write a full paragraph (state a word count for at least one)",
    "reading_only": "something to read or study, with nothing to write",
    "calculate": "work out a numerical or symbolic answer, showing the steps",
    "short_answer": "a one-line factual answer or definition",
    "overview": "background and logistics with nothing to do but read (only in a brief: deadline, weight, why it exists)",
    "long_guidelines": "assignment guidelines of 80 words or more in one block: requirements, a deadline, a word limit, a file format, grading and a restriction",
    "checklist": "a list of things to check before handing in (file format, filename, attachments, deadline)",
    "reference_table": "a table of strong versus weak examples or criteria that the student checks their work against",
}

HARD_CASES = {
    "two_deliverables_one_sentence": "At least two tasks must ask for two different outputs in a single sentence (for example 'Rewrite the heading and draw the revised layout').",
    "instruction_separated_from_table": "Put the instruction for a table several lines above it, with other text in between.",
    "very_short_tasks": "Include at least three tasks of six words or fewer.",
    "very_long_task": "Include one task whose description runs to 80 words or more, with several conditions.",
    "tempting_non_split": "Include two tasks that look like two outputs but are one: choose-and-justify, or diagnose-and-mitigate, in a single sentence.",
    "stated_times": "Give a time allowance in at least two section headings, for example '(5 min)'.",
}

NUMBERING = ["1. 2. 3.", "1) 2) 3)", "Q1 Q2 Q3", "(a) (b) (c)", "no numbers, one task per line"]
LEVELS = ["upper secondary school", "first-year university", "final-year university"]

HARD_CASE_RATE = 0.6  # hard cases are deliberately over-represented
WORKED_RATE = 0.15    # share of worksheets that arrive with the answers filled in

# Held out by subject AND by layout, so nothing the model is tested on shares
# a subject or a layout with what it was trained on.
TEST_SUBJECTS = {"economics", "history source analysis"}
TEST_TEMPLATES = {"lettered_parts", "brief_lab_report"}
VAL_SUBJECTS = {"psychology"}
VAL_TEMPLATES = {"checklist_bullets", "brief_essay_rubric"}


def split_for(subject: str, template: str) -> str:
    if subject in TEST_SUBJECTS or template in TEST_TEMPLATES:
        return "test"
    if subject in VAL_SUBJECTS or template in VAL_TEMPLATES:
        return "val"
    return "train"


def make_plan(count: int, seed: int) -> List[dict]:
    """One spec per worksheet, cycling through every subject x layout pair."""
    rng = random.Random(seed)
    combos = [(s, t) for s in SUBJECTS for t in TEMPLATES]
    rng.shuffle(combos)

    plan = []
    for i in range(count):
        subject, template = combos[i % len(combos)]
        hard = rng.sample(sorted(HARD_CASES), k=rng.choice([1, 2])) if rng.random() < HARD_CASE_RATE else []
        plan.append({
            "id": f"w{i:04d}",
            "subject": subject,
            "template": template,
            "level": rng.choice(LEVELS),
            "task_types": rng.sample(sorted(TASK_TYPES), k=rng.choice([2, 3])),
            "hard_cases": hard,
            "numbering": rng.choice(NUMBERING),
            "sections": rng.choice([1, 2, 3, 4]),
            "answers": "worked" if rng.random() < WORKED_RATE else "blank",
            "split": split_for(subject, template),
            "noisy_of": None,
        })
    return plan


# --- Files ------------------------------------------------------------------------

def _read_plan(required: bool = True) -> List[dict]:
    path = WORK / "plan.jsonl"
    if not path.exists():
        if not required:
            return []
        sys.exit("No plan yet. Run: python -m data_gen.pipeline plan")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _write_jsonl(path: Path, rows: List[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def _render(template_name: str, values: Dict[str, str]) -> str:
    text = (HERE / "templates" / template_name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def _worksheet_path(spec: dict) -> Path:
    return WORK / "raw" / "worksheets" / f"{spec['id']}.txt"


def load_seeds() -> List[dict]:
    lines = (HERE / "seeds.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


# --- Seeds ------------------------------------------------------------------------

def check_seeds(seeds: List[dict]) -> None:
    """
    Fail loudly if a hand-written seed breaks the rules the dataset is held
    to. Seeds are the few-shot examples, so a bad one teaches the teacher.
    """
    titles = Counter()
    for number, seed in enumerate(seeds, start=1):
        where = f"seed {number} ({seed['answer']['title']!r})"
        if seed["subject"] in TEST_SUBJECTS | VAL_SUBJECTS:
            raise ValueError(f"{where}: uses a held-out subject")
        units = split_units(seed["body"])
        try:
            answer = parse_refinement(json.dumps(seed["answer"]), len(units))
            checks = [(answer.title, seed["body"])]
            if answer.needs_split:
                parts = _split_parts(units, answer.split_points)
                if len(parts) != len(seed.get("parts", [])):
                    raise RefinementError("needs one entry in 'parts' per resulting part")
                checks = [(p["title"], seed["body"]) for p in seed["parts"]]
                for part in seed["parts"]:
                    parse_refinement(json.dumps({**part, "needs_split": False, "split_points": []}), 1)
            for title, body in checks:
                reasons = title_reasons(title, body)
                if reasons:
                    raise RefinementError(f"title {title!r}: {', '.join(reasons)}")
                titles[title.lower()] += 1
        except RefinementError as exc:
            raise ValueError(f"{where}: {exc}") from exc
    repeated = [t for t, n in titles.items() if n > 1]
    if repeated:
        raise ValueError(f"seed titles are not unique: {repeated}")


# --- Chunking ---------------------------------------------------------------------

def _use_stub_embeddings() -> None:
    """Dry runs only: skip loading MiniLM, so splits come from the rules alone."""
    import numpy as np

    def identical(sentences):
        vectors = np.zeros((len(sentences), 4), dtype=np.float32)
        vectors[:, 0] = 1.0
        return vectors

    chunker.embed_sentences = identical


def chunk_worksheet(text: str, roles_answer: Optional[str] = None) -> List[Chunk]:
    """
    Exactly what the shipped system does to a document before the chunk
    model. With a labelled role answer, the document is cut the way the
    system cuts it when the role model gives that answer.
    """
    role_model = (lambda prompt: roles_answer) if roles_answer else None
    return chunker.generate_chunks(clean_text(text), role_model=role_model).chunks


def _roles_path(spec: dict) -> Path:
    return WORK / "raw" / "roles" / f"{spec['id']}.json"


def _strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return text.strip()


def load_roles_answer(spec: dict) -> Optional[str]:
    """The teacher's role answer for a document, if it has been saved."""
    path = _roles_path(spec)
    return _strip_fence(path.read_text(encoding="utf-8")) if path.exists() else None


def role_example(text: str, answer: str) -> tuple:
    """
    (prompt, canonical answer, reasons) for one document's role label. The
    answer must pass the shipped role parser, and a brief must have at least
    one deliverable.
    """
    cleaned = clean_text(text)
    front, sections = brief.sections(cleaned)
    count = len(labelled(sections))
    prompt = build_role_prompt(front, sections)
    try:
        doc_type, roles = parse_roles(answer, count)
    except RoleError:
        return prompt, "", ["bad_roles"]
    if doc_type == "brief" and "deliverable" not in roles:
        return prompt, "", ["brief_without_deliverable"]
    return prompt, json.dumps({"doc_type": doc_type, "roles": roles}), []


def _step_block(chunk: Chunk) -> str:
    """A chunk as the model sees it, without the instructions above it."""
    return build_prompt(split_units(chunk_body(chunk)), chunk.shared_instruction)[len(INSTRUCTIONS):].strip()


# --- Commands ---------------------------------------------------------------------

def cmd_plan(args: argparse.Namespace) -> None:
    plan = make_plan(args.count, args.seed)
    _write_jsonl(WORK / "plan.jsonl", plan)

    out = WORK / "prompts" / "worksheets"
    out.mkdir(parents=True, exist_ok=True)
    for spec in plan:
        hard = "\n".join(f"- {HARD_CASES[h]}" for h in spec["hard_cases"])
        prompt = _render("worksheet_prompt.md", {
            "subject": spec["subject"],
            "level": spec["level"],
            "template": TEMPLATES[spec["template"]],
            "sections": str(spec["sections"]),
            "numbering": spec["numbering"],
            "task_types": "\n".join(f"- {TASK_TYPES[t]}" for t in spec["task_types"]),
            "hard_cases": f"The worksheet must also contain these, worked in naturally:\n{hard}" if hard else "",
            "answers": (
                "Fill in model answers, as a teacher's answer key would have them."
                if spec["answers"] == "worked"
                else "Leave every answer space empty: this is the blank sheet handed to students."
            ),
        })
        (out / f"{spec['id']}.txt").write_text(prompt, encoding="utf-8")

    (WORK / "raw" / "worksheets").mkdir(parents=True, exist_ok=True)
    (WORK / "raw" / "labels").mkdir(parents=True, exist_ok=True)
    print(f"{len(plan)} worksheet prompts in {out}")
    print(f"splits: {dict(Counter(s['split'] for s in plan))}")
    print(f"Run each prompt through your LLM and save the answer as {WORK / 'raw' / 'worksheets'}/<same name>")


def cmd_noise(args: argparse.Namespace) -> None:
    plan = _read_plan()
    have = {spec["id"] for spec in plan}
    added = 0
    for spec in list(plan):
        path = _worksheet_path(spec)
        noisy_id = f"{spec['id']}n"
        if spec["noisy_of"] or noisy_id in have or not path.exists():
            continue
        rng = random.Random(f"{args.seed}:{spec['id']}")
        if rng.random() >= args.fraction:
            continue
        text, kinds = apply_noise(path.read_text(encoding="utf-8"), rng)
        # The noisy copy keeps its source's split, or it would leak across it.
        noisy = {**spec, "id": noisy_id, "noisy_of": spec["id"], "noise": kinds}
        _worksheet_path(noisy).write_text(text, encoding="utf-8")
        plan.append(noisy)
        added += 1
    _write_jsonl(WORK / "plan.jsonl", plan)
    print(f"{added} noisy worksheets added")


def cmd_role_prompts(args: argparse.Namespace) -> None:
    out = WORK / "prompts" / "roles"
    out.mkdir(parents=True, exist_ok=True)
    (WORK / "raw" / "roles").mkdir(parents=True, exist_ok=True)
    written, skipped = 0, Counter()
    for spec in _read_plan():
        path = _worksheet_path(spec)
        if not path.exists():
            continue
        front, sections = brief.sections(clean_text(path.read_text(encoding="utf-8")))
        count = len(labelled(sections))
        if not 0 < count <= MAX_SECTIONS:
            skipped[f"{'no' if not count else 'too many'} sections"] += 1
            continue
        (out / f"{spec['id']}.txt").write_text(build_role_prompt(front, sections), encoding="utf-8")
        written += 1
    print(f"{written} role prompts in {out}" + (f" (skipped: {dict(skipped)})" if skipped else ""))
    print(f"Run each prompt through your LLM and save the answer as {WORK / 'raw' / 'roles'}/<id>.json")
    print("Then run label-prompts: documents are cut using these role labels.")


def cmd_label_prompts(args: argparse.Namespace) -> None:
    seeds = load_seeds()
    check_seeds(seeds)
    examples = "\n\n".join(
        _step_block(Chunk(id=0, title="", content=s["body"], word_count=0, source_sentences=[],
                          shared_instruction=s["shared_instruction"]))
        + "\nANSWER: "
        + json.dumps({**s["answer"], **({"parts": s["parts"]} if "parts" in s else {})}, ensure_ascii=False)
        for s in seeds
    )

    out = WORK / "prompts" / "labels"
    out.mkdir(parents=True, exist_ok=True)
    written = 0
    for spec in _read_plan():
        path = _worksheet_path(spec)
        if not path.exists():
            continue
        chunks = chunk_worksheet(path.read_text(encoding="utf-8"), load_roles_answer(spec))
        if not chunks:
            continue
        steps = "\n\n".join(f"STEP {n}\n{_step_block(c)}" for n, c in enumerate(chunks, start=1))
        prompt = _render("label_prompt.md", {"examples": examples, "count": str(len(chunks)), "steps": steps})
        (out / f"{spec['id']}.txt").write_text(prompt, encoding="utf-8")
        written += 1
    print(f"{written} label prompts in {out}")
    print(f"Run each prompt through your LLM and save the answer as {WORK / 'raw' / 'labels'}/<id>.json")


def load_labels(path: Path) -> List[dict]:
    """A teacher answer file: a JSON array, optionally inside a code fence."""
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    labels = json.loads(text)
    if not isinstance(labels, list):
        raise ValueError("labels must be a JSON array")
    return labels


def _answers(label: dict) -> Iterator[str]:
    """The model answers one label stands for: the whole step, then each part."""
    yield json.dumps({k: label.get(k) for k in ("title", "summary", "done_when", "needs_split", "split_points")},
                     ensure_ascii=False)
    for part in label.get("parts") or []:
        yield json.dumps({"title": part.get("title"), "summary": part.get("summary"),
                          "done_when": part.get("done_when"),
                          "needs_split": False, "split_points": []}, ensure_ascii=False)


def label_worksheet(chunks: List[Chunk], labels: List[dict]) -> tuple[List[Chunk], List[dict]]:
    """
    Apply teacher labels to rule chunks through the shipped refinement code,
    so a label is only ever accepted in the form the real system would
    accept from the model.

    Returns the gold chunk list and, per source chunk, the (prompt, answer)
    pairs it produced and whether every chunk it turned into passes the
    validator.
    """
    gold: List[Chunk] = []
    sources: List[dict] = []
    for chunk, label in zip(chunks, labels):
        queue = list(_answers(label)) if isinstance(label, dict) else []
        pairs: List[tuple] = []
        refused: List[str] = []

        def generate(prompt: str) -> str:
            answer = queue.pop(0) if queue else ""
            pairs.append((prompt, answer))
            return answer

        result = refine_chunks([chunk], generate, on_error=lambda _chunk, exc, r=refused: r.extend(exc.reasons))
        sources.append({"pairs": pairs, "span": (len(gold), len(gold) + len(result)), "refused": refused})
        gold.extend(result)

    gold = [replace(c, id=n) for n, c in enumerate(gold, start=1)]
    report = validate_chunks(gold)
    for source in sources:
        start, end = source.pop("span")
        failed = [r for r in report.chunks[start:end] if not r.passed]
        # A refused label leaves the rule-made chunk in place, whose own
        # failings (no "Done when", a truncated title) say nothing about the
        # label. Report why the label was refused instead.
        refused = source.pop("refused")
        source["reasons"] = sorted(set(refused) or {reason for r in failed for reason in r.reasons})
    return gold, sources


# --- Directly written examples -----------------------------------------------------

def _split_before(units, points: List[int]) -> List[str]:
    """The opening words of each unit a split starts at."""
    return [" ".join(units[p - 1].text.split()[:5]) for p in points]


def _anchor_points(units, anchors: List[str]) -> Optional[List[int]]:
    """
    Turn "split_before" anchors (the opening words of each new part) into
    unit numbers, or None if an anchor is not where a unit begins.
    """
    points = []
    for anchor in anchors:
        wanted = " ".join(str(anchor).lower().split())
        matches = [
            number for number, unit in enumerate(units, start=1)
            if number >= 2 and wanted and " ".join(unit.text.lower().split()).startswith(wanted)
        ]
        if len(matches) != 1:
            return None
        points.append(matches[0])
    return points if points == sorted(set(points)) else None


def read_examples() -> Iterator[tuple]:
    """(id, example or None) for every line of work/raw/examples/*.jsonl."""
    for path in sorted((WORK / "raw" / "examples").glob("*.jsonl")):
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        for number, line in enumerate(lines, start=1):
            # Chat interfaces often turn straight quotes into curly ones.
            for candidate in (line, line.replace("\u201c", '"').replace("\u201d", '"')):
                try:
                    example = json.loads(candidate)
                    break
                except ValueError:
                    example = None
            yield f"{path.stem}-{number:03d}", example if isinstance(example, dict) else None


def label_example(example: dict) -> tuple:
    """
    (prompt, answer) pairs and rejection reasons for one directly written
    example. The body must be something the rule chunker would hand the
    model as a single chunk; a body the rules would cut up never reaches the
    model in the real system, so it is not training data for it.
    """
    chunks = chunk_worksheet(str(example.get("body") or ""))
    if len(chunks) != 1:
        return [], ["rules_would_split" if chunks else "empty"]
    body = chunks[0].content
    shared = str(example.get("shared_instruction") or "").strip()
    answer = dict(example.get("answer") or {})

    if "split_before" in answer:
        points = _anchor_points(split_units(body), answer.pop("split_before") or [])
        if points is None:
            return [], ["split_not_on_unit_boundary"]
        answer["split_points"] = points

    chunk = replace(chunks[0], content=f"{shared}\n{body}" if shared else body,
                    shared_instruction=shared, type="task")
    _, sources = label_worksheet([chunk], [{**answer, "parts": example.get("parts")}])
    return sources[0]["pairs"], sources[0]["reasons"]


def cmd_example_prompts(args: argparse.Namespace) -> None:
    seeds = load_seeds()
    check_seeds(seeds)
    shown = []
    for seed in seeds:
        answer = dict(seed["answer"])
        answer["split_before"] = _split_before(split_units(seed["body"]), answer.pop("split_points"))
        shown.append(json.dumps({**seed, "answer": answer}, ensure_ascii=False))

    out = WORK / "prompts" / "examples"
    out.mkdir(parents=True, exist_ok=True)
    (WORK / "raw" / "examples").mkdir(parents=True, exist_ok=True)
    for number, subject in enumerate(SUBJECTS):
        prompt = _render("example_prompt.md", {
            "count": str(args.per_subject),
            "subject": subject,
            "task_types": "\n".join(f"- {name}: {text}" for name, text in TASK_TYPES.items()),
            "examples": "\n".join(shown),
        })
        (out / f"{number:02d}-{split_for(subject, 'direct')}.txt").write_text(prompt, encoding="utf-8")
    print(f"{len(SUBJECTS)} example prompts in {out}")
    print(f"Save each answer as a .jsonl file in {WORK / 'raw' / 'examples'}, then run: assemble")


def cmd_assemble(args: argparse.Namespace) -> None:
    check_seeds(load_seeds())

    records: Dict[str, List[dict]] = {"train": [], "val": [], "test": []}
    rejected: List[dict] = []
    skipped = Counter()
    (DATASET / "gold").mkdir(parents=True, exist_ok=True)

    for spec in _read_plan(required=False):
        sheet, label_path = _worksheet_path(spec), WORK / "raw" / "labels" / f"{spec['id']}.json"
        if not sheet.exists():
            skipped["not generated yet"] += 1
            continue
        text = sheet.read_text(encoding="utf-8")
        roles_answer = load_roles_answer(spec)
        meta = {k: spec[k] for k in ("subject", "template", "split", "hard_cases", "answers")}
        meta["noisy"] = bool(spec["noisy_of"])
        if roles_answer is not None:
            prompt, completion, reasons = role_example(text, roles_answer)
            row = {"id": f"{spec['id']}#roles", "task": "roles", "worksheet": spec["id"], **meta,
                   "cleaned": clean_text(text), "prompt": prompt, "completion": completion}
            if reasons:
                rejected.append({**row, "reasons": reasons})
                roles_answer = None  # cut the document by the rules instead
            else:
                records[spec["split"]].append(row)

        if not label_path.exists():
            skipped["chunks not labelled yet"] += 1
            continue
        chunks = chunk_worksheet(text, roles_answer)
        try:
            labels = load_labels(label_path)
        except ValueError as exc:
            skipped[f"unreadable labels ({type(exc).__name__})"] += 1
            continue
        if len(labels) != len(chunks):
            skipped["label count does not match chunk count"] += 1
            continue

        gold, sources = label_worksheet(chunks, labels)
        for number, source in enumerate(sources, start=1):
            for part, (prompt, completion) in enumerate(source["pairs"]):
                row = {"id": f"{spec['id']}#{number}.{part}", "task": "refine", "worksheet": spec["id"], **meta,
                       "prompt": prompt, "completion": completion}
                if source["reasons"]:
                    rejected.append({**row, "reasons": source["reasons"]})
                else:
                    records[spec["split"]].append(row)

        (DATASET / "gold" / f"{spec['id']}.json").write_text(json.dumps({
            "worksheet": spec["id"], **meta,
            "all_passed": not any(s["reasons"] for s in sources),
            "chunks": [c.to_dict() for c in gold],
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    for example_id, example in read_examples():
        if example is None:
            skipped["unreadable example line"] += 1
            continue
        subject = str(example.get("subject") or "unknown")
        meta = {"subject": subject, "template": "direct", "split": split_for(subject, "direct"),
                "hard_cases": [], "answers": "blank", "noisy": False}
        pairs, reasons = label_example(example)
        for part, (prompt, completion) in enumerate(pairs or [("", "")]):
            row = {"id": f"{example_id}.{part}", "task": "refine", "worksheet": example_id, **meta,
                   "prompt": prompt, "completion": completion}
            if reasons:
                rejected.append({**row, "body": example.get("body"), "reasons": reasons})
            else:
                records[meta["split"]].append(row)

    for split, rows in records.items():
        # Guard the one property the split exists for.
        leaked = [r["id"] for r in rows if split_for(r["subject"], r["template"]) != split]
        assert not leaked, f"rows in the wrong split: {leaked[:5]}"
        _write_jsonl(DATASET / f"{split}.jsonl", rows)
    _write_jsonl(DATASET / "rejected.jsonl", rejected)

    accepted = [r for rows in records.values() for r in rows]
    refine_rows = [r for r in accepted if r["task"] == "refine"]
    role_rows = [r for r in accepted if r["task"] == "roles"]
    report = {
        "accepted": {split: len(rows) for split, rows in records.items()},
        "rejected": len(rejected),
        "rejected_by_reason": dict(Counter(reason for r in rejected for reason in r["reasons"])),
        "worksheets_skipped": dict(skipped),
        "by_task": {"refine": len(refine_rows), "roles": len(role_rows)},
        "role_rows_by_doc_type": dict(Counter(json.loads(r["completion"])["doc_type"] for r in role_rows)),
        "needs_split_share": round(
            sum(1 for r in refine_rows if json.loads(r["completion"])["needs_split"]) / len(refine_rows), 3
        ) if refine_rows else 0.0,
        "noisy_share": round(sum(1 for r in accepted if r["noisy"]) / len(accepted), 3) if accepted else 0.0,
        "by_subject": dict(Counter(r["subject"] for r in accepted)),
        "by_template": dict(Counter(r["template"] for r in accepted)),
    }
    (DATASET / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    rng = random.Random(args.seed)
    sample = rng.sample(accepted, k=min(args.review, len(accepted)))
    lines = ["# Review sample", "", "Tick each box that holds. See the checklist in data_gen/README.md.", ""]
    for row in sample:
        lines += [f"## {row['id']} ({row['subject']}, {row['template']}, {row['split']})", "",
                  "```", row["prompt"][len(INSTRUCTIONS):].strip(), "```", "",
                  f"`{row['completion']}`", "",
                  "- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible", ""]
    (DATASET / "review_sample.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps(report, indent=2))
    print(f"Review {len(sample)} examples in {DATASET / 'review_sample.md'}")


# --- Batching: fewer pastes ----------------------------------------------------------

# kind -> (prompt folder, answer folder, answer extension, prompts per batch)
BATCH_KINDS = {
    "worksheets": ("worksheets", "worksheets", ".txt", 4),
    "roles": ("roles", "roles", ".json", 10),
    "labels": ("labels", "labels", ".json", 4),
}
_ANSWER_MARK = re.compile(r"^\s*=====\s*(\S+?)\s*=====\s*$", re.MULTILINE)


def cmd_batch(args: argparse.Namespace) -> None:
    """
    Bundle the prompts still waiting for an answer into files of several
    prompts each, so one paste into a chat window covers a whole batch.
    """
    prompts, answers, extension, default_size = BATCH_KINDS[args.kind]
    size = args.size or default_size
    waiting = [
        path for path in sorted((WORK / "prompts" / prompts).glob("*.txt"))
        if not (WORK / "raw" / answers / f"{path.stem}{extension}").exists()
    ]
    out = WORK / "batches"
    (out / "answers").mkdir(parents=True, exist_ok=True)
    for old in out.glob(f"{args.kind}-*.txt"):
        old.unlink()
    for number, start in enumerate(range(0, len(waiting), size), start=1):
        batch = waiting[start:start + size]
        parts = [
            f"Below are {len(batch)} separate tasks. Do each one on its own, as if it were the only task; "
            "do not let one influence another.\n"
            "Before each answer, write a line containing only the task's marker, exactly as given "
            "(for example ===== w0007 =====). Write nothing before the first marker, nothing between "
            "an answer and the next marker, and nothing after the last answer.",
        ]
        for path in batch:
            parts.append(f"########## TASK {path.stem}: begin its answer with the line ===== {path.stem} =====\n\n"
                         + path.read_text(encoding="utf-8").strip())
        (out / f"{args.kind}-{number:03d}.txt").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    batches = -(-len(waiting) // size)
    print(f"{len(waiting)} prompts waiting, in {batches} batch files: {out}\\{args.kind}-NNN.txt")
    print(f"Paste each file into your LLM and save the whole reply as {out / 'answers'}\\<same file name>")
    print(f"Then run: unbatch {args.kind}")


def cmd_unbatch(args: argparse.Namespace) -> None:
    """Split saved batch replies back into one answer file per prompt."""
    prompts, answers, extension, _ = BATCH_KINDS[args.kind]
    expected = {path.stem for path in (WORK / "prompts" / prompts).glob("*.txt")}
    target = WORK / "raw" / answers
    target.mkdir(parents=True, exist_ok=True)
    written, unknown = 0, []
    for reply in sorted((WORK / "batches" / "answers").glob(f"{args.kind}-*.txt")):
        pieces = _ANSWER_MARK.split(reply.read_text(encoding="utf-8"))
        # pieces: [text before the first marker, id, answer, id, answer, ...]
        for task_id, answer in zip(pieces[1::2], pieces[2::2]):
            if task_id not in expected:
                unknown.append(f"{reply.name}: {task_id}")
            elif answer.strip():
                (target / f"{task_id}{extension}").write_text(_strip_fence(answer) + "\n", encoding="utf-8")
                written += 1
    missing = sorted(i for i in expected if not (target / f"{i}{extension}").exists())
    print(f"{written} answers written to {target}")
    if unknown:
        print(f"ignored {len(unknown)} markers that match no prompt: {unknown[:5]}")
    if missing:
        print(f"{len(missing)} prompts still have no answer (run 'batch {args.kind}' again for just these): "
              f"{', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stub-embeddings", action="store_true",
                        help="dry runs only: chunk without loading the MiniLM model")
    commands = parser.add_subparsers(dest="command", required=True)

    plan = commands.add_parser("plan")
    plan.add_argument("--count", type=int, default=280)
    plan.add_argument("--seed", type=int, default=7)
    plan.set_defaults(run=cmd_plan)

    noise = commands.add_parser("noise")
    noise.add_argument("--fraction", type=float, default=0.3)
    noise.add_argument("--seed", type=int, default=7)
    noise.set_defaults(run=cmd_noise)

    for name, run in (("batch", cmd_batch), ("unbatch", cmd_unbatch)):
        command = commands.add_parser(name)
        command.add_argument("kind", choices=sorted(BATCH_KINDS))
        if name == "batch":
            command.add_argument("--size", type=int, help="prompts per batch file")
        command.set_defaults(run=run)
    commands.add_parser("role-prompts").set_defaults(run=cmd_role_prompts)
    commands.add_parser("label-prompts").set_defaults(run=cmd_label_prompts)

    examples = commands.add_parser("example-prompts")
    examples.add_argument("--per-subject", type=int, default=25)
    examples.set_defaults(run=cmd_example_prompts)

    assemble = commands.add_parser("assemble")
    assemble.add_argument("--review", type=int, default=40, help="examples to put in the review sample")
    assemble.add_argument("--seed", type=int, default=7)
    assemble.set_defaults(run=cmd_assemble)

    args = parser.parse_args(argv)
    if args.stub_embeddings:
        _use_stub_embeddings()
    args.run(args)


if __name__ == "__main__":
    main()
