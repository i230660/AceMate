"""
Chunk validator: checks a finished list of chunks against the chunk rules
and reports, per chunk, whether it passes and why not.

The report doubles as an evaluation metric: the pass rate and the count of
each failure reason can be compared between the rule-only chunker, the
model-assisted one, and gold data. Nothing here calls a model; every check
is a deterministic rule, so the same chunks always get the same report.

Checks (reason codes):
    empty                 no text at all
    too_short             fewer than 5 meaningful words, unless it is a
                          recognisable task ("Expand the acronym CRUD.")
    duplicate             same (or nearly the same) text as an earlier chunk
    duplicate_title       same title as an earlier chunk
    title_too_long        more than 6 words
    title_not_verb_first  does not start with an action verb
    title_truncated       trails off in "..." (cut-off body text)
    title_in_body         the title's words appear verbatim in the body
    missing_done_when     no "Done when" line
    done_when_new_number  "Done when" states a number the task never gives,
                          which is usually the answer (heuristic)
    missing_summary       no summary
    summary_new_number    the summary states a number the text never gives:
                          an invented detail or the answer (heuristic)
    two_deliverables      asks for more than one output (heuristic)
    flattened_table       table cells run together as a list of fragments
    extra_reading_chunk   (briefs) a chunk with nothing to do, after the overview

Run on a JSON file of chunks (a list, or an object with a "chunks" list):
    python -m app.chunking.validator chunks.json
"""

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

# Verbs a title may open with: the worksheet instruction verbs plus the
# verbs that name a study step with no written output.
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

# Verbs that name a product the student hands in. Deliberately narrower than
# the instruction verbs: "Make the item neutral and give it a scale" has two
# imperatives but one output, so verbs that only shape an output ("make",
# "add", "set", "check", "show your working") are left out.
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

# An instruction that only supports the one before it is the same
# deliverable: choosing and giving the reason, diagnosing and mitigating.
_CHOOSE_VERBS = {
    "answer", "choose", "circle", "classify", "decide", "identify", "match",
    "name", "pick", "select", "state", "tick",
}
_JUSTIFY_VERBS = {"explain", "give", "justify"}
_DIAGNOSE_VERBS = {"diagnose", "find", "identify"}
_MITIGATE_VERBS = {"mitigate", "propose", "recommend", "suggest"}

# A deliverable verb in imperative position: at the start of a sentence,
# line or clause, or chained on with "and" / "then" / "also".
_ACTION_RE = re.compile(
    r"(?:^|[.!?:;,\n]\s*|\b(?:and|then|also)\s+)"
    r"(?:(?:then|also|next|finally)\s+)?"
    r"(" + "|".join(sorted(_DELIVERABLE_VERBS)) + r")\b",
    re.IGNORECASE,
)
_ELLIPSIS_END_RE = re.compile(r"(?:…|\.{3})\s*$")

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

ChunkLike = Union[Chunk, Mapping[str, object]]


def summary_reasons(summary: str, body: str) -> List[str]:
    """Why a chunk's summary is unusable, as reason codes (none if it is fine)."""
    if not summary.strip():
        return ["missing_summary"]
    # ponytail: only invented numbers are caught. A summary that drops a
    # deadline passes, which is why the original text is always kept beside
    # it; check that body numbers survive if dropped details show up in review.
    if set(_NUMBER_RE.findall(summary)) - set(_NUMBER_RE.findall(body)):
        return ["summary_new_number"]
    return []


@dataclass
class ChunkReport:
    """Verdict on one chunk. `reasons` is empty when it passes."""

    id: object
    title: str
    reasons: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.reasons

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "passed": self.passed, "reasons": self.reasons}


@dataclass
class ValidationReport:
    """Per-chunk verdicts plus the totals used as an evaluation metric."""

    chunks: List[ChunkReport]

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.chunks)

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

    def to_dict(self) -> dict:
        return {"summary": self.summary, "chunks": [c.to_dict() for c in self.chunks]}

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


def _normalise(text: str) -> str:
    """Lowercase words only, so layout and punctuation never hide a match."""
    return " ".join(w.strip(string.punctuation).lower() for w in text.split() if w.strip(string.punctuation))


def is_too_short(text: str) -> bool:
    """
    True for text too thin to be a step: a stray header or fragment. A short
    line is still a step when it is recognisably a task, since real
    worksheets ask one-line questions ("What does WCAG stand for?").
    """
    meaningful = len(content_words(text))
    if meaningful >= MIN_MEANINGFUL_WORDS:
        return False
    is_task = any(is_task_sentence(line) for line in text.split("\n") if line.strip())
    return not (is_task and meaningful >= MIN_TASK_WORDS)


def count_deliverables(text: str) -> int:
    """
    How many separate outputs a chunk asks for, judged from its instruction
    verbs. A heuristic: it reads imperatives, not meaning, so it can miss a
    second deliverable phrased without a verb and can over-count a worked
    answer that happens to contain instructions.
    """
    # An all-capitals match is a keyword in quoted code ("SELECT name FROM
    # ..."), not an instruction to the student.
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
    # A one-word title is bound to occur in its own body; only a phrase
    # lifted from the body counts as repeating it.
    if len(normalised.split()) >= 2 and normalised in _normalise(body):
        reasons.append("title_in_body")
    return reasons


# A flattened table: this many short, unpunctuated lines in a row.
_FLAT_TABLE_LINES = 4
_FLAT_CELL_MAX_WORDS = 4
_READING_TYPES = {"concept", "definition", "example", "other"}


def _has_flattened_table(body: str) -> bool:
    run = 0
    for line in body.split("\n"):
        stripped = line.strip()
        # A table cell reads like a label: capitalised words, no sentence
        # end. Commands ("docker ps") and bare markers ("a)") are not cells.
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


def validate_chunks(chunks: Sequence[ChunkLike], doc_type: str = "worksheet") -> ValidationReport:
    """
    Check every chunk and return the report. Accepts `Chunk` objects or
    plain dicts with the same fields (so saved JSON can be validated as is).
    For a brief, only the first chunk (the overview) may be reading-only.
    """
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
        # "you've written the value 11" hands the student the answer. A
        # number the task itself states ("120 words") is fine to repeat.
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


def main(argv: Sequence[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
    report = validate_chunks(data["chunks"] if isinstance(data, dict) else data)
    print(report.to_text())
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
