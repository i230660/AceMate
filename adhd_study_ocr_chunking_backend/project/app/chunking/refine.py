# Model task 1: give one rule-made chunk a title, summary and "Done when", and say where to split it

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

# JSON shape the model must return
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

# The answer is started with "{" so the model can only reply with bare JSON
ANSWER_PREFILL = "{"

# How many earlier titles to show the model, newest last.
_MAX_TITLES_SHOWN = 15


# Raised when the model's answer is unusable; reasons are short codes for counting
class RefinementError(ValueError):

    def __init__(self, message: str, reasons: Sequence[str] = ("bad_format",)):
        super().__init__(message)
        self.reasons = list(reasons)


# Called with the chunk and the error each time an answer is refused.
OnError = Callable[[Chunk, RefinementError], None]


# One parsed model answer
@dataclass
class Refinement:
    title: str
    summary: str
    done_when: str
    needs_split: bool
    split_points: List[int]


# One numbered piece of a chunk's text and the line it sits on
@dataclass
class Unit:

    text: str
    line: int


# --- Units ------------------------------------------------------------------------

# A second instruction chained onto a sentence: "..., and rewrite the ...".
_CLAUSE_BREAK_RE = re.compile(
    r",?\s+(?=(?:and|then|also)\s+(?:then\s+)?(?:" + "|".join(sorted(_INSTRUCTION_VERBS)) + r")\b)",
    re.IGNORECASE,
)
_LEADING_CONJUNCTION_RE = re.compile(r"^(?:and|then|also)\s+(?:then\s+)?", re.IGNORECASE)


# Chunk text without the shared instruction above it
def chunk_body(chunk: Chunk) -> str:
    shared = chunk.shared_instruction
    if shared and chunk.content.startswith(shared):
        return chunk.content[len(shared):].lstrip("\n")
    return chunk.content


# Cut text into the pieces a split may fall between: lines, sentences, chained instructions
def split_units(body: str) -> List[Unit]:
    units: List[Unit] = []
    for line_number, line in enumerate(body.split("\n")):
        for sentence in _split_line_into_sentences(line):
            units.extend(
                Unit(text=clause.strip(), line=line_number)
                for clause in _CLAUSE_BREAK_RE.split(sentence)
                if clause.strip()
            )
    return units


# Rejoin units into text, keeping line breaks
def _join_units(units: Sequence[Unit]) -> str:
    text = ""
    for position, unit in enumerate(units):
        if position:
            text += " " if unit.line == units[position - 1].line else "\n"
        text += unit.text
    # Tidy a piece cut mid-sentence: no leading "and", no trailing comma
    text = _LEADING_CONJUNCTION_RE.sub("", text).rstrip(",; ")
    if text and text[-1] not in ".!?:\"')…":
        text += "."
    return text[:1].upper() + text[1:]


# --- Prompt -----------------------------------------------------------------------

# Build the model prompt for one chunk
def build_prompt(
    units: Sequence[Unit], shared_instruction: str = "", used_titles: Sequence[str] = ()
) -> str:
    lines = [INSTRUCTIONS, ""]
    if used_titles:
        lines.append(f"Titles already used: {'; '.join(used_titles[-_MAX_TITLES_SHOWN:])}")
    if shared_instruction:
        lines.append(f"Shared instruction: {shared_instruction}")
    lines.append("Step:")
    lines.extend(f"[{number}] {unit.text}" for number, unit in enumerate(units, start=1))
    return "\n".join(lines)


# Cut text right after its first complete JSON object (stop rule)
def first_json_object(text: str) -> str:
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


# Parse the model's answer strictly, or raise RefinementError
def parse_refinement(raw: str, unit_count: int) -> Refinement:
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

# One model call for one chunk; raises unless the answer passes the rules
def _ask(
    generate: Generate,
    units: Sequence[Unit],
    body: str,
    chunk: Chunk,
    used_titles: List[str],
    first_answer: Optional[str] = None,
) -> Refinement:
    # A batched answer (asked without the used titles) is tried first; if it breaks a rule
    # and the titles list would change the prompt, the chunk is asked again on its own.
    if first_answer is not None:
        try:
            return _check(parse_refinement(first_answer, len(units)), body, chunk, used_titles)
        except RefinementError:
            if not used_titles:
                raise
    prompt = build_prompt(units, chunk.shared_instruction, used_titles)
    return _check(parse_refinement(generate(prompt), len(units)), body, chunk, used_titles)


def _check(refinement: Refinement, body: str, chunk: Chunk, used_titles: List[str]) -> Refinement:
    if refinement.needs_split:
        # The title of a chunk about to be split is never used.
        return refinement

    reasons = title_reasons(refinement.title, body) + summary_reasons(refinement.summary, chunk.content)
    if refinement.title.lower() in {t.lower() for t in used_titles}:
        reasons.append("duplicate_title")
    if reasons:
        raise RefinementError(f"answer breaks the rules: {', '.join(reasons)}", reasons)
    return refinement


# Generic "Done when" for a chunk the model couldn't handle
def _fallback_done_when(chunk: Chunk) -> str:
    if chunk.type in {"task", "question"}:
        return "you have completed the required work and checked it"
    if chunk.type in {"concept", "definition", "example"}:
        return "you can explain the main idea in your own words"
    return "you have reviewed this section and identified its key points"


# Split units at the given points; refuse if a part is too short
def _split_parts(units: Sequence[Unit], split_points: Sequence[int]) -> List[List[Unit]]:
    starts = [1, *split_points, len(units) + 1]
    parts = [list(units[a - 1 : b - 1]) for a, b in zip(starts, starts[1:])]
    if any(is_too_short(_join_units(p)) for p in parts):
        raise RefinementError("a split would leave a part too short to stand alone", ["split_part_too_short"])
    return parts


# Apply the model's answer to one chunk: retitle it or split it
def _refine_one(
    chunk: Chunk, generate: Generate, used_titles: List[str], on_error: Optional[OnError],
    first_answer: Optional[str] = None,
) -> List[Chunk]:
    body = chunk_body(chunk)
    units = split_units(body)
    refinement = _ask(generate, units, body, chunk, used_titles, first_answer)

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
            # ponytail: parts are timed alone, so a section's stated total can drift
            estimated_minutes=float(base_minutes(Draft(content=content, type=chunk.type, is_task=is_task))),
        )
        # Each part gets its own title, summary and "Done when"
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


# Refine every chunk; a refused answer keeps the rule-made chunk
# generate_many (optional) answers many prompts in one GPU batch: every chunk is asked at once,
# then the answers are checked in order exactly as before.
def refine_chunks(
    chunks: Sequence[Chunk], generate: Generate, on_error: Optional[OnError] = None,
    generate_many: Optional[Callable[[List[str]], List[str]]] = None,
) -> List[Chunk]:
    used_titles: List[str] = []
    groups: List[List[Chunk]] = []
    first: List[Optional[str]] = [None] * len(chunks)
    if generate_many and chunks:
        prompts = [build_prompt(split_units(chunk_body(c)), c.shared_instruction) for c in chunks]
        first = list(generate_many(prompts))
    for chunk, answer in zip(chunks, first):
        if not chunk_body(chunk).strip():
            groups.append([chunk])  # nothing to rewrite; the model would only invent text
            continue
        try:
            groups.append(_refine_one(chunk, generate, used_titles, on_error, answer))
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


# Wrap a Hugging Face model as a prompt-in, text-out function
def make_generate(model, tokenizer, max_new_tokens: int = 700) -> Generate:
    import torch  # only where a model actually runs

    # Generate one answer greedily, starting from "{"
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


# Batched version for the server: answers several prompts per GPU pass (left padding, greedy)
def make_generate_many(model, tokenizer, max_new_tokens: int = 700, batch_size: int = 16):
    import torch

    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    def generate_many(prompts: List[str]) -> List[str]:
        answers: List[str] = []
        for start in range(0, len(prompts), batch_size):
            texts = [
                tokenizer.apply_chat_template([{"role": "user", "content": p}], add_generation_prompt=True, tokenize=False)
                + ANSWER_PREFILL
                for p in prompts[start : start + batch_size]
            ]
            inputs = tokenizer(texts, return_tensors="pt", padding=True).to(model.device)
            with torch.no_grad():
                out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False,
                                     pad_token_id=tokenizer.pad_token_id)
            for row in out:
                continuation = tokenizer.decode(row[inputs["input_ids"].shape[1]:], skip_special_tokens=True)
                answers.append(first_json_object(ANSWER_PREFILL + continuation))
        return answers

    return generate_many
