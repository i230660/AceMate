# Model task 2: is this a brief or a worksheet, and what is each section for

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

# Documents with more sections than this are labelled by the rules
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


# Raised when the model's role answer is unusable
class RoleError(ValueError):
    pass


# Document type, sections and who decided (model or rules)
@dataclass
class Decision:
    doc_type: str
    front: List[str]
    sections: List[Section]  # the labelled sections, each with its role set
    source: str  # "model" or "rules"


# --- Outline ---------------------------------------------------------------------------

# Sections that need a role (containers only group others)
def labelled(sections: Sequence[Section]) -> List[Section]:
    return [s for s in sections if not s.container]


# Short description of a section's layout for the outline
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


# First words of a section for the outline
def _preview(section: Section) -> str:
    text = " ".join(line for line in section.lines if CELL_SEP not in line) or " ".join(
        line.replace(CELL_SEP, " | ") for line in section.lines[1:2]
    )
    words = text.split()
    return " ".join(words[:_PREVIEW_WORDS]) + (" ..." if len(words) > _PREVIEW_WORDS else "")


# Cut text to a few words
def _short(text: str) -> str:
    words = text.split()
    return " ".join(words[:_HEADING_WORDS]) + (" ..." if len(words) > _HEADING_WORDS else "")


# Build the model prompt from the document outline
def build_role_prompt(front: Sequence[str], sections: Sequence[Section]) -> str:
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

# Parse the model's answer strictly, or raise RoleError
def parse_roles(raw: str, section_count: int) -> Tuple[str, List[str]]:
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

# Keyword fallback for the document type and roles
def rule_roles(text: str, sections: Sequence[Section]) -> Tuple[str, List[str]]:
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

# Split into sections and label them, by the model or the rules
def decide(
    cleaned_text: str,
    generate: Optional[Generate] = None,
    on_error: Optional[Callable[[RoleError], None]] = None,
) -> Decision:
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
