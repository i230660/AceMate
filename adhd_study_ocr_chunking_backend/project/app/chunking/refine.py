"""
The narrow model task: polish ONE chunk that the rules have already cut.

The rule-based chunker does all segmentation. A small self-hosted model is
then asked, one chunk at a time, for the four things rules cannot write:

    title         short, verb-first, specific to this chunk
    summary       a shorter restatement that keeps every requirement
    done_when     the one-line finish condition
    needs_split / split_points
                  whether the chunk asks for two outputs, and where to cut

The model never replaces the task text: the summary is stored beside it
(`Chunk.summary`), and `content` stays what the rules produced. It sees the
chunk as numbered units and answers with unit numbers, so a split only ever
re-groups text the rules produced.

Nothing in this module runs a model. `refine_chunks` takes a `generate`
function (prompt in, raw text out), so the same code serves the few-shot
baseline, a fine-tuned model, and the tests. The model's answer is parsed
strictly; any chunk whose answer is malformed or breaks a chunk rule keeps
its rule-based title and text, with a generic "Done when" line.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from typing import Callable, Dict, List, Optional, Sequence

from app.chunking.chunker import _split_line_into_sentences, generate_title
from app.chunking.structure import _INSTRUCTION_VERBS
from app.chunking.validator import (
    MAX_TITLE_WORDS,
    MIN_DONE_WHEN_WORDS,
    is_too_short,
    summary_reasons,
    title_reasons,
)
from app.chunking.worksheet import Draft, base_minutes
from app.models.schemas import Chunk

# Prompt in, the model's raw text out.
Generate = Callable[[str], str]

# The exact shape the model must return. Also usable as-is for
# schema-constrained decoding when the model is served.
REFINEMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "done_when": {"type": "string"},
        "needs_split": {"type": "boolean"},
        "split_points": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["title", "summary", "done_when", "needs_split", "split_points"],
    "additionalProperties": False,
}

INSTRUCTIONS = f"""\
You are helping turn a worksheet into small steps for a student with ADHD. \
Each step is shown alone on a screen with a title, the task text, a \
"Done when:" line and a timer.

Below is ONE step. Its text is split into numbered units. Return a JSON \
object with exactly these keys:

"title": at most {MAX_TITLE_WORDS} words, starting with an action verb, for \
example "Rewrite the survey question" or "Pick method: course sections case". \
It must be a short title in plain text (no Markdown), not a sentence copied \
from the step. Name what is specific to this step, so it differs from the \
other steps of the worksheet. Do not copy a phrase from the text and do not \
end with "...".

"summary": what the step says, shorter. A short step is restated in one \
sentence. A long step, such as assignment guidelines, is cut down to a few \
sentences or "- " bullets, one requirement per bullet, with a blank line \
between separate topics. Keep every requirement, deliverable, deadline, word \
limit, file format, grading rule, restriction and submission detail, and \
keep separate requirements separate. Keep it an instruction to the student: \
do not invent details and do not answer the task.

"done_when": one short line that completes the sentence "Done when: ...", \
saying what the student will have produced, for example "you've written one \
sentence naming the method and why". Describe the form of the finished work, \
never its content: do not give the answer or any part of it. A step that is \
only something to read gets one the student can check, for example "you can \
explain the main idea in your own words".

"needs_split": true if the step asks for two or more separate outputs, \
otherwise false. Choosing something and giving its reason is one output. \
Diagnosing a problem and saying how to reduce it is one output.

"split_points": if needs_split is true, the numbers of the units where a new \
step should begin, in ascending order (never 1). If needs_split is false, [].

If titles already used in this worksheet are listed, your title must differ \
from all of them.

Return only the JSON object."""

# How a served model's answer is started. The generation code appends this to
# the prompt and puts it back in front of the model's continuation, so the
# answer can only be a bare JSON object: no preamble, no code fence.
ANSWER_PREFILL = "{"

# How many earlier titles to show the model, newest last.
_MAX_TITLES_SHOWN = 15


class RefinementError(ValueError):
    """
    The model's answer is malformed or breaks a chunk rule. `reasons` holds
    short codes for counting failures: "bad_format" for anything the strict
    parser refuses, otherwise the rule that was broken.
    """

    def __init__(self, message: str, reasons: Sequence[str] = ("bad_format",)):
        super().__init__(message)
        self.reasons = list(reasons)


# Called with the chunk and the error each time an answer is refused.
OnError = Callable[[Chunk, RefinementError], None]


@dataclass
class Refinement:
    title: str
    summary: str
    done_when: str
    needs_split: bool
    split_points: List[int]


@dataclass
class Unit:
    """One numbered piece of a chunk's text, and the line it sits on."""

    text: str
    line: int


# --- Units ------------------------------------------------------------------------

# A second instruction chained onto a sentence: "..., and rewrite the ...".
_CLAUSE_BREAK_RE = re.compile(
    r",?\s+(?=(?:and|then|also)\s+(?:then\s+)?(?:" + "|".join(sorted(_INSTRUCTION_VERBS)) + r")\b)",
    re.IGNORECASE,
)
_LEADING_CONJUNCTION_RE = re.compile(r"^(?:and|then|also)\s+(?:then\s+)?", re.IGNORECASE)


def chunk_body(chunk: Chunk) -> str:
    """The chunk's own text, without the shared instruction shown above it."""
    shared = chunk.shared_instruction
    if shared and chunk.content.startswith(shared):
        return chunk.content[len(shared):].lstrip("\n")
    return chunk.content


def split_units(body: str) -> List[Unit]:
    """
    Cut a chunk's text into the smallest pieces a split may fall between:
    lines, then sentences, then instructions chained with "and" / "then".
    """
    units: List[Unit] = []
    for line_number, line in enumerate(body.split("\n")):
        for sentence in _split_line_into_sentences(line):
            units.extend(
                Unit(text=clause.strip(), line=line_number)
                for clause in _CLAUSE_BREAK_RE.split(sentence)
                if clause.strip()
            )
    return units


def _join_units(units: Sequence[Unit]) -> str:
    """Rebuild text from consecutive units, keeping the original line breaks."""
    text = ""
    for position, unit in enumerate(units):
        if position:
            text += " " if unit.line == units[position - 1].line else "\n"
        text += unit.text
    # A part cut out of the middle of a sentence is tidied into a sentence
    # of its own: no dangling "and" in front, no dangling comma behind.
    text = _LEADING_CONJUNCTION_RE.sub("", text).rstrip(",; ")
    if text and text[-1] not in ".!?:\"')…":
        text += "."
    return text[:1].upper() + text[1:]


# --- Prompt -----------------------------------------------------------------------

def build_prompt(
    units: Sequence[Unit], shared_instruction: str = "", used_titles: Sequence[str] = ()
) -> str:
    """The full model input for one chunk."""
    lines = [INSTRUCTIONS, ""]
    if used_titles:
        lines.append(f"Titles already used: {'; '.join(used_titles[-_MAX_TITLES_SHOWN:])}")
    if shared_instruction:
        lines.append(f"Shared instruction: {shared_instruction}")
    lines.append("Step:")
    lines.extend(f"[{number}] {unit.text}" for number, unit in enumerate(units, start=1))
    return "\n".join(lines)


def first_json_object(text: str) -> str:
    """
    `text` cut just after its first complete top-level JSON object.

    Used by the generation code as a stop rule: with greedy decoding, cutting
    the output here gives exactly what stopping generation here would have,
    so anything the model adds after closing the object is never part of the
    answer. Text *before* the object is left in place, for the strict parser
    to refuse.
    """
    start = text.find("{")
    if start < 0:
        return text
    depth, in_string, escaped = 0, False, False
    for position in range(start, len(text)):
        char = text[position]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[: position + 1]
    return text


# --- Strict parser ----------------------------------------------------------------

_DONE_WHEN_PREFIX_RE = re.compile(r"^done when\s*:?\s*", re.IGNORECASE)


def parse_refinement(raw: str, unit_count: int) -> Refinement:
    """
    Parse the model's raw answer, or raise RefinementError.

    Strict on purpose: the whole answer must be one JSON object with exactly
    the five keys and the right types. Text around the JSON, a code fence, a
    missing or extra key, or 0/1 for a boolean are all rejected, so a model
    that drifts from the format is measured as failing rather than quietly
    repaired.
    """
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise RefinementError(f"not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise RefinementError("not a JSON object")
    expected = set(REFINEMENT_SCHEMA["required"])
    if set(data) != expected:
        raise RefinementError(f"keys must be exactly {sorted(expected)}, got {sorted(data)}")

    title, summary, done_when = data["title"], data["summary"], data["done_when"]
    needs_split, split_points = data["needs_split"], data["split_points"]

    if not isinstance(title, str) or not title.strip():
        raise RefinementError("title must be a non-empty string")
    if not isinstance(summary, str):
        raise RefinementError("summary must be a string")
    if not isinstance(done_when, str):
        raise RefinementError("done_when must be a string")
    if not isinstance(needs_split, bool):
        raise RefinementError("needs_split must be true or false")
    if not isinstance(split_points, list) or not all(type(p) is int for p in split_points):
        raise RefinementError("split_points must be a list of integers")
    if needs_split != bool(split_points):
        raise RefinementError("needs_split and split_points disagree")
    if split_points != sorted(set(split_points)):
        raise RefinementError("split_points must be ascending with no repeats")
    if any(p < 2 or p > unit_count for p in split_points):
        raise RefinementError(f"split_points must be between 2 and {unit_count}")

    done_when = _DONE_WHEN_PREFIX_RE.sub("", done_when.strip())
    if len(done_when.split()) < MIN_DONE_WHEN_WORDS:
        raise RefinementError("done_when is missing or too short", ["missing_done_when"])

    return Refinement(
        title=title.strip(),
        summary=summary.strip(),
        done_when=done_when,
        needs_split=needs_split,
        split_points=split_points,
    )


# --- Applying the model's answer ----------------------------------------------------

def _ask(
    generate: Generate,
    units: Sequence[Unit],
    body: str,
    chunk: Chunk,
    used_titles: List[str],
) -> Refinement:
    """One model call for one chunk; raises RefinementError unless usable."""
    prompt = build_prompt(units, chunk.shared_instruction, used_titles)
    refinement = parse_refinement(generate(prompt), len(units))
    if refinement.needs_split:
        # The title of a chunk about to be split is never used.
        return refinement

    reasons = title_reasons(refinement.title, body) + summary_reasons(refinement.summary, chunk.content)
    if refinement.title.lower() in {t.lower() for t in used_titles}:
        reasons.append("duplicate_title")
    if reasons:
        raise RefinementError(f"answer breaks the rules: {', '.join(reasons)}", reasons)
    return refinement


def _fallback_done_when(chunk: Chunk) -> str:
    """Provide a useful completion condition when the model answer is unusable."""
    if chunk.type in {"task", "question"}:
        return "you have completed the required work and checked it"
    if chunk.type in {"concept", "definition", "example"}:
        return "you can explain the main idea in your own words"
    return "you have reviewed this section and identified its key points"


def _split_parts(units: Sequence[Unit], split_points: Sequence[int]) -> List[List[Unit]]:
    starts = [1, *split_points, len(units) + 1]
    parts = [list(units[a - 1 : b - 1]) for a, b in zip(starts, starts[1:])]
    if any(is_too_short(_join_units(p)) for p in parts):
        raise RefinementError("a split would leave a part too short to stand alone", ["split_part_too_short"])
    return parts


def _refine_one(
    chunk: Chunk, generate: Generate, used_titles: List[str], on_error: Optional[OnError]
) -> List[Chunk]:
    """
    The chunk(s) that replace `chunk`: itself with a model title, summary
    and "Done when", or its parts if the model split it. Raises RefinementError
    when the model's answer for the chunk cannot be used.
    """
    body = chunk_body(chunk)
    units = split_units(body)
    refinement = _ask(generate, units, body, chunk, used_titles)

    if not refinement.needs_split:
        used_titles.append(refinement.title)
        return [
            replace(chunk, title=refinement.title, summary=refinement.summary, done_when=refinement.done_when)
        ]

    is_task = chunk.type in {"task", "question"}
    pieces: List[Chunk] = []
    for part in _split_parts(units, refinement.split_points):
        text = _join_units(part)
        content = f"{chunk.shared_instruction}\n{text}" if chunk.shared_instruction else text
        piece = replace(
            chunk,
            title=generate_title(text),
            done_when="",
            summary="",
            content=content,
            word_count=len(content.split()),
            # ponytail: a part is timed on its own, so a section's stated
            # total is no longer exact after a split; rescale per section
            # here if that starts to matter.
            estimated_minutes=float(base_minutes(Draft(content=content, type=chunk.type, is_task=is_task))),
        )
        # Each part is now a single step, so it gets its own title, summary
        # and "Done when". A part the model cannot title keeps the rule title.
        try:
            polished = _ask(generate, part, text, piece, used_titles)
            if not polished.needs_split:
                piece = replace(
                    piece, title=polished.title, summary=polished.summary, done_when=polished.done_when
                )
                used_titles.append(polished.title)
        except RefinementError as exc:
            if on_error:
                on_error(piece, exc)
            piece = replace(piece, done_when=piece.done_when or _fallback_done_when(piece))
        pieces.append(piece)
    return pieces


def refine_chunks(
    chunks: Sequence[Chunk], generate: Generate, on_error: Optional[OnError] = None
) -> List[Chunk]:
    """
    Run the model over each chunk in turn and return the refined list.

    Every chunk is sent, including the ones the rules already gave a "Done
    when" (a brief's overview and final check), because those need a summary
    too. A chunk whose model answer is malformed or breaks a rule keeps its
    rule-based title and text and gets a generic "Done when", so no step is
    ever shown without one. Ids are renumbered after any splits, and
    `depends_on` follows the chunks it pointed at. `on_error`, if given, is
    told about every refused answer, which is how an evaluation counts them.
    """
    used_titles: List[str] = []
    groups: List[List[Chunk]] = []
    for chunk in chunks:
        try:
            groups.append(_refine_one(chunk, generate, used_titles, on_error))
        except RefinementError as exc:
            if on_error:
                on_error(chunk, exc)
            groups.append([
                replace(
                    chunk,
                    done_when=chunk.done_when or _fallback_done_when(chunk),
                )
            ])

    new_id: Dict[int, int] = {}
    next_id = 1
    for original, group in zip(chunks, groups):
        new_id[original.id] = next_id
        next_id += len(group)

    refined: List[Chunk] = []
    for group in groups:
        for piece in group:
            refined.append(
                replace(
                    piece,
                    id=len(refined) + 1,
                    depends_on=[new_id[d] for d in piece.depends_on if d in new_id],
                )
            )
    return refined


def make_generate(model, tokenizer, max_new_tokens: int = 700) -> Generate:
    """
    Wrap a loaded Hugging Face model as a `generate` function. Used by the
    serving code and the training notebook, so the model is always prompted
    the same way it was evaluated: chat template, the answer started with
    ANSWER_PREFILL, greedy decoding, cut where the JSON object closes.
    """
    import torch  # only where a model actually runs

    def generate(prompt: str) -> str:
        text = tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}], add_generation_prompt=True, tokenize=False
        ) + ANSWER_PREFILL
        inputs = tokenizer(text, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        continuation = tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        return first_json_object(ANSWER_PREFILL + continuation)

    return generate
