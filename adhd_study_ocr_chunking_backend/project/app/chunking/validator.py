# Checks finished chunks against the chunk rules; the pass rate is the main evaluation metric (python -m app.chunking.validator chunks.json)

from __future__ import annotations

import json
import re
import string
import sys
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Sequence, Union

from app.chunking.structure import _INSTRUCTION_VERBS, content_words, is_task_sentence
from app.models.schemas import Chunk

MIN_MEANINGFUL_WORDS = 5
MIN_TASK_WORDS = 2  # a real instruction may be this short ("Differentiate y = e^(5x).")
MAX_TITLE_WORDS = 6
MIN_DONE_WHEN_WORDS = 3
NEAR_DUPLICATE_OVERLAP = 0.9

# Verbs a title may start with
TITLE_VERBS = _INSTRUCTION_VERBS | {
    "add", "apply", "brainstorm", "build", "change", "check", "code",
    "collect", "combine", "contrast", "count", "critique", "debug",
    "declare", "decode", "decrease", "delete", "design", "draft", "edit",
    "encode", "estimate", "expand", "extend", "factor", "finish", "fix",
    "format", "graph", "increase", "insert", "join", "learn", "measure",
    "memorise", "memorize", "merge", "move", "note", "order", "print",
    "reduce", "refactor", "remove", "rename", "repair", "replace",
    "restate", "run", "shorten", "submit", "swap", "tidy", "understand", "weigh",
    "absorb", "address", "adjust", "argue", "assess", "break", "chain",
    "challenge", "clarify", "compose", "connect", "consider", "cut",
    "debunk", "defend", "examine", "explore", "flag", "focus", "ground",
    "interpret", "investigate", "link", "locate", "map", "neutralise",
    "neutralize", "polish", "prevent", "quantify", "question", "redo",
    "relate", "respond", "restrict", "scale", "separate", "sharpen", "size",
    "spell", "split", "strengthen", "structure", "supply", "support",
    "take", "tighten", "trim", "troubleshoot", "unpack",
    "organise", "organize", "plan", "plot",
    "prepare", "rank", "recall", "record", "reflect", "review", "sketch",
    "skim", "sort", "spot", "study", "test", "trace", "verify",
}

# Verbs that name something the student hands in
_DELIVERABLE_VERBS = {
    "analyse", "analyze", "answer", "arrange", "calculate", "choose",
    "circle", "classify", "compare", "complete", "compute", "convert",
    "correct", "create", "define", "derive", "describe", "decide",
    "determine", "diagnose", "discuss", "draw", "evaluate", "explain",
    "fill", "find", "give", "identify", "improve", "justify", "label",
    "list", "match", "mention", "mitigate", "name", "outline", "pick",
    "predict", "propose", "prove", "provide", "recommend", "rephrase",
    "revise", "reword", "rewrite", "select", "simplify", "solve", "state",
    "suggest", "summarise", "summarize", "tick", "translate", "underline",
    "write",
}

# Instructions that only support the one before (choose and justify) count as one output
_CHOOSE_VERBS = {
    "answer", "choose", "circle", "classify", "decide", "identify", "match",
    "name", "pick", "select", "state", "tick",
}
_JUSTIFY_VERBS = {"explain", "give", "justify"}
_DIAGNOSE_VERBS = {"diagnose", "find", "identify"}
_MITIGATE_VERBS = {"mitigate", "propose", "recommend", "suggest"}

# A deliverable verb used as a command
_ACTION_RE = re.compile(
    r"(?:^|[.!?:;,\n]\s*|\b(?:and|then|also)\s+)"
    r"(?:(?:then|also|next|finally)\s+)?"
    r"(" + "|".join(sorted(_DELIVERABLE_VERBS)) + r")\b",
    re.IGNORECASE,
)
_ELLIPSIS_END_RE = re.compile(r"(?:…|\.{3})\s*$")

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

ChunkLike = Union[Chunk, Mapping[str, object]]


# Reasons a summary is unusable: missing, or states a number the text never gives
def summary_reasons(summary: str, body: str) -> List[str]:
    if not summary.strip():
        return ["missing_summary"]
    # ponytail: only invented numbers are caught, dropped details are not
    if set(_NUMBER_RE.findall(summary)) - set(_NUMBER_RE.findall(body)):
        return ["summary_new_number"]
    return []


# Verdict on one chunk; no reasons means it passed
@dataclass
class ChunkReport:

    id: object
    title: str
    reasons: List[str] = field(default_factory=list)

    # True when the chunk broke no rule
    @property
    def passed(self) -> bool:
        return not self.reasons

    # Verdict as a dict
    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "passed": self.passed, "reasons": self.reasons}


# Verdicts for every chunk plus totals
@dataclass
class ValidationReport:

    chunks: List[ChunkReport]

    # True when every chunk passed
    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.chunks)

    # Pass rate and failure counts by reason
    @property
    def summary(self) -> dict:
        total = len(self.chunks)
        passed = sum(1 for c in self.chunks if c.passed)
        reasons: Dict[str, int] = Counter(r for c in self.chunks for r in c.reasons)
        return {
            "total": total,
            "passed": passed,
            "failed": total - passed,
            "pass_rate": round(passed / total, 3) if total else 0.0,
            "failures_by_reason": dict(sorted(reasons.items())),
        }

    # Report as a dict
    def to_dict(self) -> dict:
        return {"summary": self.summary, "chunks": [c.to_dict() for c in self.chunks]}

    # Report as readable text
    def to_text(self) -> str:
        lines = [
            f"{'PASS' if c.passed else 'FAIL'}  {c.id}  {c.title}"
            + ("" if c.passed else f"  [{', '.join(c.reasons)}]")
            for c in self.chunks
        ]
        s = self.summary
        lines.append(f"\n{s['passed']}/{s['total']} chunks pass ({s['pass_rate']:.0%})")
        lines.extend(f"  {reason}: {count}" for reason, count in s["failures_by_reason"].items())
        return "\n".join(lines)


# Lowercase words only, for comparing text
def _normalise(text: str) -> str:
    return " ".join(w.strip(string.punctuation).lower() for w in text.split() if w.strip(string.punctuation))


# True for text too thin to be a step (unless it is a short task)
def is_too_short(text: str) -> bool:
    meaningful = len(content_words(text))
    if meaningful >= MIN_MEANINGFUL_WORDS:
        return False
    is_task = any(is_task_sentence(line) for line in text.split("\n") if line.strip())
    return not (is_task and meaningful >= MIN_TASK_WORDS)


# Count separate outputs a chunk asks for, from its command verbs (heuristic)
def count_deliverables(text: str) -> int:
    # Capitalised matches are code keywords like SELECT, not instructions
    actions = [m.group(1).lower() for m in _ACTION_RE.finditer(text) if not m.group(1).isupper()]

    count = 0
    previous = None
    for action in actions:
        supports_previous = (previous in _CHOOSE_VERBS and action in _JUSTIFY_VERBS) or (
            previous in _DIAGNOSE_VERBS and action in _MITIGATE_VERBS
        )
        if not supports_previous:
            count += 1
        previous = action
    return count


# Reasons a title breaks the rules
def title_reasons(title: str, body: str) -> List[str]:
    reasons: List[str] = []
    words = title.split()
    if len(words) > MAX_TITLE_WORDS:
        reasons.append("title_too_long")
    first = words[0].strip(string.punctuation).lower() if words else ""
    if first not in TITLE_VERBS:
        reasons.append("title_not_verb_first")
    if _ELLIPSIS_END_RE.search(title):
        reasons.append("title_truncated")
    normalised = _normalise(title)
    # Only a copied phrase counts, not a single shared word
    if len(normalised.split()) >= 2 and normalised in _normalise(body):
        reasons.append("title_in_body")
    return reasons


# A flattened table: this many short, unpunctuated lines in a row.
_FLAT_TABLE_LINES = 4
_FLAT_CELL_MAX_WORDS = 4
_READING_TYPES = {"concept", "definition", "example", "other"}


# True when table cells have run together as a list of short lines
def _has_flattened_table(body: str) -> bool:
    run = 0
    for line in body.split("\n"):
        stripped = line.strip()
        # A table cell looks like a short capitalised label without punctuation
        is_fragment = (
            0 < len(stripped.split()) <= _FLAT_CELL_MAX_WORDS
            and stripped[0].isupper()
            and not stripped.endswith((".", "?", "!", ":", "…", ")"))
            and not re.match(r"^(\(?\w{1,2}[.)]|[-•*]|check:)\s", stripped, re.IGNORECASE)
        )
        run = run + 1 if is_fragment else 0
        if run >= _FLAT_TABLE_LINES:
            return True
    return False


# Check every chunk and return the report
def validate_chunks(chunks: Sequence[ChunkLike], doc_type: str = "worksheet") -> ValidationReport:
    reports: List[ChunkReport] = []
    seen_bodies: List[tuple] = []  # (normalised text, meaningful words)
    seen_titles = set()

    for position, chunk in enumerate(chunks, start=1):
        data = chunk.to_dict() if isinstance(chunk, Chunk) else chunk
        title = str(data.get("title") or "").strip()
        body = str(data.get("content") or "").strip()
        done_when = str(data.get("done_when") or "").strip()
        report = ChunkReport(id=data.get("id", position), title=title)

        meaningful = content_words(body)
        normalised = _normalise(body)
        if not normalised:
            report.reasons.append("empty")
        elif is_too_short(body):
            report.reasons.append("too_short")

        if normalised and any(
            normalised == other
            or (
                min(len(meaningful), len(words)) >= MIN_MEANINGFUL_WORDS
                and len(meaningful & words) / len(meaningful | words) >= NEAR_DUPLICATE_OVERLAP
            )
            for other, words in seen_bodies
        ):
            report.reasons.append("duplicate")
        seen_bodies.append((normalised, meaningful))

        if title.lower() in seen_titles:
            report.reasons.append("duplicate_title")
        seen_titles.add(title.lower())

        report.reasons.extend(title_reasons(title, body))

        if len(done_when.split()) < MIN_DONE_WHEN_WORDS:
            report.reasons.append("missing_done_when")
        # A number in "Done when" the task doesn't give is probably the answer
        if set(_NUMBER_RE.findall(done_when)) - set(_NUMBER_RE.findall(body)):
            report.reasons.append("done_when_new_number")

        report.reasons.extend(summary_reasons(str(data.get("summary") or ""), body))

        if count_deliverables(body) >= 2:
            report.reasons.append("two_deliverables")
        if _has_flattened_table(body):
            report.reasons.append("flattened_table")
        if doc_type == "brief" and position > 1 and data.get("type") in _READING_TYPES:
            report.reasons.append("extra_reading_chunk")

        reports.append(report)

    return ValidationReport(chunks=reports)


# Command line: validate a JSON file of chunks
def main(argv: Sequence[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m app.chunking.validator chunks.json")
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
    report = validate_chunks(data["chunks"] if isinstance(data, dict) else data)
    print(report.to_text())
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
