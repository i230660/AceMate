"""
The second narrow model task: what kind of document this is, and what each
of its sections is for.

The rules cut a document into sections (app/chunking/brief.py, structure
only: headings, lists, tables, metadata). The model then answers one
question per document, from a compact outline of those sections:

    {"doc_type": "brief" | "worksheet", "roles": ["overview", "deliverable", ...]}

A brief is then assembled from the roles (brief.brief_chunks); a worksheet
goes to the sentence chunker as before. The model never sees or rewrites
the full text, and an answer that is malformed, or has the wrong number of
roles, falls back to the keyword rules in `rule_roles`, which are what the
system used before this task existed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

from app.chunking import brief
from app.chunking.brief import Section
from app.preprocessing.text_cleaner import CELL_SEP, is_metadata_line

Generate = Callable[[str], str]

DOC_TYPES = ("worksheet", "brief")
ROLES = ("overview", "deliverable", "process", "criteria", "submission", "reference")

# Beyond this many sections the outline gets too long for the model, and the
# rules decide alone.
MAX_SECTIONS = 40
_PREVIEW_WORDS = 25
_HEADING_WORDS = 14

ROLE_INSTRUCTIONS = """\
You are reading a document a student has to work through. It has been cut \
into numbered sections; each is shown by its heading, the heading it sits \
under (if any), its shape, and its first words. Decide what kind of document \
it is and what each section is for.

Return a JSON object with exactly these keys:

"doc_type": "brief" if the document sets a project or assignment: things to \
produce and hand in, usually over days or weeks, with a deadline or grading. \
"worksheet" if it is a set of questions or exercises to answer, usually in \
one sitting.

"roles": a list with exactly one role per numbered section, in order. The \
roles are:
- "overview": background, purpose, context, logistics, deadlines, weighting, \
rules that apply to the whole document. Nothing to produce.
- "deliverable": something the student must produce or hand in, or \
questions and exercises to answer.
- "process": ordered steps saying how to do the work.
- "criteria": how the work is judged: a rubric, a marking scheme, strong \
versus weak examples, quality criteria.
- "submission": what to check or include when handing in: a submission \
checklist, file or format requirements, a late policy, a self-check.
- "reference": examples, samples, templates, definitions or explanations \
that help with the work but are not work themselves.

Judge each section by what it says, not by its heading alone.

Return only the JSON object."""


class RoleError(ValueError):
    """The model's role answer is malformed."""


@dataclass
class Decision:
    doc_type: str
    front: List[str]
    sections: List[Section]  # the labelled sections, each with its role set
    source: str  # "model" or "rules"


# --- Outline ---------------------------------------------------------------------------

def labelled(sections: Sequence[Section]) -> List[Section]:
    """The sections that get a role: containers only frame their children."""
    return [s for s in sections if not s.container]


def _shape(section: Section) -> str:
    rows = [line for line in section.lines if CELL_SEP in line]
    bullets = sum(1 for line in section.lines if brief.BULLET.match(line))
    numbered = sum(1 for line in section.lines if brief.NUMBERED.match(line))
    parts = [f"{len(section.lines)} lines"]
    if numbered:
        parts.append(f"{numbered} numbered")
    if bullets:
        parts.append(f"{bullets} bullets")
    if rows:
        parts.append(f"table with columns {' | '.join(c.strip() for c in rows[0].split(CELL_SEP))}; {len(rows) - 1} rows")
    return ", ".join(parts)


def _preview(section: Section) -> str:
    text = " ".join(line for line in section.lines if CELL_SEP not in line) or " ".join(
        line.replace(CELL_SEP, " | ") for line in section.lines[1:2]
    )
    words = text.split()
    return " ".join(words[:_PREVIEW_WORDS]) + (" ..." if len(words) > _PREVIEW_WORDS else "")


def _short(text: str) -> str:
    words = text.split()
    return " ".join(words[:_HEADING_WORDS]) + (" ..." if len(words) > _HEADING_WORDS else "")


def build_role_prompt(front: Sequence[str], sections: Sequence[Section]) -> str:
    """The full model input for one document."""
    lines = [ROLE_INSTRUCTIONS, ""]
    if front:
        metadata = [line.split(":", 1)[0] for line in front if is_metadata_line(line)]
        lines.append(f"Opening lines: {_short(' / '.join(l for l in front if not is_metadata_line(l)))}")
        if metadata:
            lines.append(f"Metadata labels: {', '.join(metadata)}")
    lines.append("Sections:")
    for number, section in enumerate(labelled(sections), start=1):
        heading = f'"{_short(section.heading)}"' if section.heading else "(no heading)"
        under = f' under "{_short(section.parent)}"' if section.parent else ""
        lines.append(f"[{number}] {heading}{under} ({_shape(section)}): {_preview(section)}")
    return "\n".join(lines)


# --- Strict parser -------------------------------------------------------------------

def parse_roles(raw: str, section_count: int) -> Tuple[str, List[str]]:
    """
    Parse the model's answer, or raise RoleError. As strict as the chunk
    parser: one JSON object, exactly the two keys, a known document type and
    exactly one known role per section.
    """
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise RoleError(f"not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or set(data) != {"doc_type", "roles"}:
        raise RoleError("must be an object with exactly the keys doc_type and roles")
    doc_type, roles = data["doc_type"], data["roles"]
    if doc_type not in DOC_TYPES:
        raise RoleError(f"doc_type must be one of {DOC_TYPES}")
    if not isinstance(roles, list) or len(roles) != section_count:
        raise RoleError(f"roles must be a list of exactly {section_count} roles")
    unknown = [r for r in roles if r not in ROLES]
    if unknown:
        raise RoleError(f"unknown roles: {unknown}")
    return doc_type, roles


# --- Rules (the fallback) --------------------------------------------------------------

def rule_roles(text: str, sections: Sequence[Section]) -> Tuple[str, List[str]]:
    """Keyword rules: the document type and roles used when no model answer is usable."""
    roles = []
    for section in labelled(sections):
        heading = section.heading
        rows = [line.split(CELL_SEP) for line in section.lines if CELL_SEP in line]
        if brief.CHECKLIST_HEADING.search(heading):
            roles.append("submission")
        elif brief.DELIVERABLES_HEADING.search(section.parent):
            roles.append("deliverable")
        elif brief.ATTACHMENT_HEADING.match(heading) or (
            brief.BACKGROUND_HEADING.search(heading) and not brief.EXAMPLE_HEADING.search(heading)
        ):
            roles.append("overview")
        elif rows and any(brief.RUBRIC_COLUMN.search(cell) for cell in rows[0]):
            roles.append("criteria")
        else:
            roles.append("reference")
    return ("brief" if brief.is_brief(text) else "worksheet"), roles


# --- Deciding --------------------------------------------------------------------------

def decide(
    cleaned_text: str,
    generate: Optional[Generate] = None,
    on_error: Optional[Callable[[RoleError], None]] = None,
) -> Decision:
    """
    Cut the document into sections and label them: by the model when one is
    given and answers usably, otherwise by the rules.
    """
    front, sections = brief.sections(cleaned_text)
    targets = labelled(sections)

    if generate is not None and 0 < len(targets) <= MAX_SECTIONS:
        try:
            doc_type, roles = parse_roles(generate(build_role_prompt(front, sections)), len(targets))
            for section, role in zip(targets, roles):
                section.role = role
            return Decision(doc_type, front, sections, "model")
        except RoleError as exc:
            if on_error:
                on_error(exc)
        except Exception as exc:  # the model is an extra; the rules always stand
            if on_error:
                on_error(RoleError(f"model unavailable: {exc}"))

    doc_type, roles = rule_roles(cleaned_text, sections)
    for section, role in zip(targets, roles):
        section.role = role
    return Decision(doc_type, front, sections, "rules")
