# Assignment briefs: overview first, one chunk per deliverable in working order, reference attached as checks/examples, checklist last

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from app.chunking.structure import content_words, is_task_sentence
from app.models.schemas import Chunk
from app.preprocessing.text_cleaner import (
    CELL_SEP,
    is_metadata_line,
    is_probable_heading,
    is_standalone_heading,
)

OVERVIEW_TITLE = "Read the assignment overview"
OVERVIEW_DONE_WHEN = "you can say the deadline, what you hand in and how it is graded"
CHECKLIST_TITLE = "Check before submitting"
CHECKLIST_DONE_WHEN = "every item on the list is ticked off"

_DUE_KEYS = ("due", "due date", "deadline")

_DELIVERABLES_HEADING = re.compile(r"\b(required components|deliverables?|what to submit|what you submit)\b", re.I)
_BACKGROUND_HEADING = re.compile(
    r"\b(why|how this connects|background|context|purpose|overview|introduction|rationale)\b", re.I
)
_CHECKLIST_HEADING = re.compile(r"\b(checklist|self-check|before you submit|before submitting)\b", re.I)
_EXAMPLE_HEADING = re.compile(r"\b(examples?|samples?|templates?|model answer)\b", re.I)
_ATTACHMENT_HEADING = re.compile(r"^(addendum|appendix|annex|supplement)\b", re.I)
_PROCESS_INTRO = re.compile(r"\b(step-by-step|steps|process|procedure)\b[^:]*:\s*$", re.I)
_INCLUDES_VERB = re.compile(r"\s(?:includes?|contains?|must have|should have)\b", re.I)
_INCLUDES_INTRO = re.compile(r"\b(includes?|contains?|must have|should have)\s*:\s*$", re.I)
_RUBRIC_COLUMN = re.compile(r"\b(strong|good|excellent|exemplary)\b", re.I)
_CONSTRAINT_LINE = re.compile(r"^(hard constraints?|constraints?|rules?|important|warning)\b[^:]{0,30}:", re.I)
_CONTINUATION = re.compile(r"^(the|this|these|that|it|its|each|every|they|their|make sure|note that)\b", re.I)
_NUMBERED = re.compile(r"^\(?\d{1,2}[.)]\s+")
_BULLET = re.compile(r"^[-•▪◦*–]\s+")
_CONDITIONAL = re.compile(r"^if\b", re.I)

# Where the object of an instruction ends
_OBJECT_END = re.compile(
    r"\s(?:using|to|for|with|on|in|from|based|describing|that|which|as|by|about|after|before)\s"
    r"|[—–(:,;]"
)

# Work that happens away from the screen, with other people: no timer.
_EXTERNAL = re.compile(r"\b(recruit|pilot|run the (?:full )?session|fieldwork|interview participants)\w*", re.I)

# Minutes by the kind of thing a deliverable asks for (first match wins).
_EFFORT = [
    (re.compile(r"\b(protocol|report|essay|questionnaire|instrument|prototype)\b", re.I), 25),
    (re.compile(r"\b(script|plan|criteria|proposal|persona|map|form)\b", re.I), 15),
    (re.compile(r"\b(note|strategy|justif\w*|summary|rationale)\b", re.I), 10),
    (re.compile(r"\b(question|answer|define|state|name)\b", re.I), 5),
]
_DEFAULT_MINUTES = 10
OVERVIEW_MINUTES = 2
CHECKLIST_MINUTES = 5

_METADATA_MIN_LINES = 3
# A metadata block opens a document: it starts within this many lines.
_FRONT_MAX_LINES = 6

# Shared with the keyword fallback in app/chunking/roles.py.
BULLET, NUMBERED = _BULLET, _NUMBERED
CHECKLIST_HEADING, DELIVERABLES_HEADING = _CHECKLIST_HEADING, _DELIVERABLES_HEADING
ATTACHMENT_HEADING, BACKGROUND_HEADING = _ATTACHMENT_HEADING, _BACKGROUND_HEADING
EXAMPLE_HEADING, RUBRIC_COLUMN = _EXAMPLE_HEADING, _RUBRIC_COLUMN


# True when the text looks like an assignment brief (metadata block or deliverables heading)
def is_brief(text: str) -> bool:
    lines = [line.strip() for line in text.split("\n")]
    metadata = sum(1 for line in lines if is_metadata_line(line))
    has_deliverables = any(is_probable_heading(line) and _DELIVERABLES_HEADING.search(line) for line in lines)
    return metadata >= _METADATA_MIN_LINES or (metadata >= 1 and has_deliverables)


# --- Reading the document -------------------------------------------------------------

# One section of a document: heading, lines, parent heading and role
@dataclass
class Section:
    heading: str
    lines: List[str] = field(default_factory=list)
    parent: str = ""  # the heading this one sits under ("Required Components")
    container: bool = False  # a heading that only frames numbered children
    role: str = ""  # what the section is for, set by app/chunking/roles.py


# Cut a document into front matter and sections, by structure only
def sections(cleaned_text: str) -> tuple[List[str], List[Section]]:
    lines = [line.strip() for line in cleaned_text.split("\n")]
    # Only a metadata block near the top counts as front matter
    seen, first = 0, None
    for n, line in enumerate(lines):
        if not line:
            continue
        if is_metadata_line(line):
            first = n
            break
        seen += 1
        if seen >= _FRONT_MAX_LINES:
            break
    end = -1
    if first is not None:
        end = first
        while end + 1 < len(lines) and (not lines[end + 1] or is_metadata_line(lines[end + 1])):
            end += 1
    front = [line for line in lines[: end + 1] if line]
    body = lines[end + 1:]

    # True when line n is a heading
    def is_heading(n: int) -> bool:
        line = body[n]
        if not line or is_metadata_line(line) or CELL_SEP in line:
            return False
        return is_probable_heading(line) or is_standalone_heading(
            body[n - 1] if n else "", line, body[n + 1] if n + 1 < len(body) else ""
        )

    headings = [is_heading(n) for n in range(len(body))]
    if not any(headings):
        paragraphs: List[Section] = []
        for line in body:
            if not line:
                if paragraphs and paragraphs[-1].lines:
                    paragraphs.append(Section(heading=""))
            elif paragraphs:
                paragraphs[-1].lines.append(line)
            else:
                paragraphs.append(Section(heading="", lines=[line]))
        return front, [p for p in paragraphs if p.lines]

    out: List[Section] = []
    in_attachment = attachment_numbered = False
    parent = ""
    for line, heading in zip(body, headings):
        if not line:
            continue
        if not heading:
            if out:
                out[-1].lines.append(line)
            else:
                front.append(line)
            continue
        numbered = bool(_NUMBERED.match(line))
        if _ATTACHMENT_HEADING.match(line):
            in_attachment, attachment_numbered, parent = True, False, ""
            out.append(Section(heading=line))
        elif in_attachment and numbered:
            attachment_numbered = True
            out.append(Section(heading=line))
        elif in_attachment and attachment_numbered and out:
            out[-1].lines.append(line)
        else:
            out.append(Section(heading=line))

    # An empty heading right before another heading only groups what follows
    parent, children_numbered = "", False
    for n, section in enumerate(out):
        numbered = bool(_NUMBERED.match(section.heading))
        if not section.lines and n + 1 < len(out) and not is_task_sentence(_NUMBERED.sub("", section.heading)):
            section.container = True
            parent, children_numbered = section.heading, bool(_NUMBERED.match(out[n + 1].heading))
            continue
        # Numbered children end at the next unnumbered heading.
        if parent and children_numbered and not numbered:
            parent = ""
        section.parent = parent

    # Containers that open the document are its title lines: front matter.
    while out and out[0].container:
        front.append(out.pop(0).heading)
    for section in out:
        if section.parent in front:
            section.parent = ""
    return front, out


# --- Building the chunks --------------------------------------------------------------

# One action: a deliverable, or process steps no deliverable covers
@dataclass
class Item:

    lines: List[str]
    steps: List[str] = field(default_factory=list)
    includes: List[str] = field(default_factory=list)
    checks: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)
    order: Optional[int] = None  # position in the process, when it has one
    is_process: bool = False

    # Item text: its lines joined
    @property
    def text(self) -> str:
        return "\n".join(self.lines + self.steps + self.includes)


# Crude word stem for matching ("notes" -> "note")
def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


# Stemmed meaningful words of text
def _words(text: str) -> set:
    return {_stem(w) for w in content_words(text)}


_DETERMINERS = {"a", "an", "the", "your", "our", "their", "this", "that", "these", "one"}


# Line without its list marker
def _strip_marker(text: str) -> str:
    return _NUMBERED.sub("", _BULLET.sub("", text.strip()))


# Words naming what a line is about ("Draft your protocol" -> protocol)
def _object(text: str, skip_verb: bool) -> List[str]:
    text = _strip_marker(text)
    if skip_verb:
        text = text.split(" ", 1)[1] if " " in text else ""
    phrase = _OBJECT_END.split(f" {text} ", maxsplit=1)[0]
    return [_stem(w.lower()) for w in re.findall(r"[A-Za-z][A-Za-z'-]*", phrase) if w.lower() not in _DETERMINERS]


# The main noun a line is about
def _head(text: str, skip_verb: bool) -> Optional[str]:
    words = _object(text, skip_verb)
    return words[-1] if words else None


# First deliverable whose name contains the given word
def _owner(items: List[Item], head: Optional[str], taken: set = frozenset()) -> Optional[Item]:
    return next(
        (i for i in items if i.lines and id(i) not in taken and head and head in _object(i.lines[0], False)),
        None,
    )


# What an item produces
def _item_head(item: Item) -> Optional[str]:
    if item.lines:
        return _head(item.lines[0], skip_verb=False)
    stems = [_stem(w) for step in item.steps for w in re.findall(r"[a-z][a-z'-]+", step.lower())
             if w in content_words(step)]
    return max(set(stems), key=stems.count) if stems else None


# The item a block of reference material belongs to
def _best_item(items: List[Item], heading: str, body: str) -> Optional[Item]:
    words = [_stem(w.lower()) for w in re.findall(r"[A-Za-z][A-Za-z'-]*", re.sub(r"\(.*?\)", " ", heading))]
    heads = {_item_head(i): i for i in items}
    for word in reversed(words):
        if word in heads and word is not None:
            return heads[word]
    block = _words(body)
    scored = [(len(block & _words(i.text)) / (len(_words(i.text)) ** 0.5 or 1), n) for n, i in enumerate(items)]
    score, n = max(scored, default=(0, -1))
    return items[n] if score > 0 else None


# One item per line that names something to hand in
def _deliverables(component: Section, constraints: List[str]) -> List[Item]:
    is_list = bool(component.lines) and bool(_BULLET.match(component.lines[0]) or _NUMBERED.match(component.lines[0]))
    items: List[Item] = []
    for line in component.lines:
        entry = bool(_BULLET.match(line) or _NUMBERED.match(line))
        if _CONSTRAINT_LINE.match(line):
            constraints.append(line)
        elif items and (_CONTINUATION.match(line) or CELL_SEP in line or (entry and not is_list)):
            items[-1].lines.append(line)
        else:
            items.append(Item(lines=[line]))
    return items or [Item(lines=[_NUMBERED.sub("", component.heading)])] if component.heading else items


# Merge numbered process steps into the deliverables they produce
def _apply_process(items: List[Item], steps: List[str]) -> List[Item]:
    claimed = set()
    groups: List[Item] = []
    current: Optional[Item] = None
    for position, step in enumerate(steps):
        owner = _owner(items, _head(step, skip_verb=True), claimed)
        if owner is not None and not _CONDITIONAL.match(_NUMBERED.sub("", step)):
            owner.steps.append(step)
            owner.order = position
            claimed.add(id(owner))
            current = None
        elif _CONDITIONAL.match(_NUMBERED.sub("", step)) and groups:
            groups[-1].steps.append(step)
        else:
            if current is None:
                current = Item(lines=[], order=position, is_process=True)
                groups.append(current)
            current.steps.append(step)

    in_process = [i for i in items if i.order is not None] + groups
    if not in_process:
        return items
    first = next((n for n, i in enumerate(items) if i.order is not None), len(items))
    rest = [i for i in items if i.order is None]
    in_process.sort(key=lambda i: i.order)
    return rest[:first] + in_process + rest[first:]


# Table rows of a section
def _table_rows(lines: Sequence[str]) -> List[List[str]]:
    return [line.split(CELL_SEP) for line in lines if CELL_SEP in line]


# Section as readable text, one table row per line
def _render(section: Section) -> str:
    out = [section.heading]
    for line in section.lines:
        out.append(" — ".join(cell.strip() for cell in line.split(CELL_SEP)) if CELL_SEP in line else line)
    return "\n".join(out)


# Minutes for an item, from what it produces
def _minutes(item: Item) -> float:
    first = item.lines[0] if item.lines else item.text
    for text in (" ".join(_object(first, skip_verb=False)), first):
        for pattern, minutes in _EFFORT:
            if pattern.search(text):
                return float(minutes)
    return float(_DEFAULT_MINUTES)


# Pull process steps and "includes:" lists out of a section
def _split_out(section: Section, steps: List[str], reference: List[Section], all_numbered: bool) -> None:
    kept: List[str] = []
    has_numbers = any(_NUMBERED.match(line) for line in section.lines)
    n = 0
    while n < len(section.lines):
        line = section.lines[n]
        follow = section.lines[n + 1:]
        if all_numbered and (_NUMBERED.match(line) or (_BULLET.match(line) and not has_numbers)):
            steps.append(line)
            n += 1
        elif _PROCESS_INTRO.search(line):
            run = _takewhile(follow, lambda l: bool(_NUMBERED.match(l)))
            steps += run
            n += 1 + len(run)
        elif _INCLUDES_INTRO.search(line):
            run = _takewhile(follow, lambda l: bool(_BULLET.match(l)))
            reference.append(Section(heading=line, lines=run, container=True))  # an actionable list
            n += 1 + len(run)
        else:
            kept.append(line)
            n += 1
    if kept:
        reference.append(Section(heading=section.heading, lines=kept))


# Turn marking criteria into "Check:" lines on the items they describe
def _criteria(section: Section, items: List["Item"], checklist: List[str]) -> None:
    rows = _table_rows(section.lines)
    if len(rows) >= 2 and len(rows[0]) >= 2:
        header, body = rows[0], rows[1:]
        column = next((c for c, cell in enumerate(header) if _RUBRIC_COLUMN.search(cell)), None)
        if column is None:
            column = max(range(1, len(header)), key=lambda c: sum(len(r[c]) for r in body if c < len(r)))
        for row in body:
            if column >= len(row) or not row[column].strip():
                continue
            owner = _owner(items, _head(row[0], skip_verb=False))
            if owner:
                owner.checks.append(f"Check: {row[column].strip()}")
            else:
                checklist.append(f"{row[0].strip()}: {row[column].strip()}")
    for line in section.lines:
        if CELL_SEP in line:
            continue
        text = _strip_marker(line)
        owner = _owner(items, _head(text, skip_verb=False))
        (owner.checks if owner else checklist).append(f"Check: {text}" if owner else text)


# Build a brief's chunks from its labelled sections
def brief_chunks(front: Sequence[str], all_sections: Sequence[Section]) -> List[Chunk]:
    overview: List[str] = []
    due = [line for line in front if is_metadata_line(line) and line.lower().startswith(_DUE_KEYS)]
    overview += due + [line for line in front if line not in due]

    constraints: List[str] = []
    items: List[Item] = []
    checklist: List[str] = []
    steps: List[str] = []
    reference: List[Section] = []
    criteria: List[Section] = []

    for section in all_sections:
        if section.container:
            continue
        role = section.role or "reference"
        heading = [section.heading] if section.heading else []
        if role == "overview":
            overview += heading + section.lines
        elif role == "deliverable":
            items += _deliverables(section, constraints)
        elif role == "submission":
            checklist += [_strip_marker(line).replace(CELL_SEP, " \u2014 ") for line in section.lines]
        elif role == "criteria":
            criteria.append(section)
        else:  # process or reference
            _split_out(section, steps, reference, all_numbered=(role == "process"))

    items = _apply_process(items, steps)
    for section in criteria:
        _criteria(section, items, checklist)

    for block in reference:
        rows = _table_rows(block.lines)
        if rows and any(_RUBRIC_COLUMN.search(cell) for cell in rows[0]):
            # A strong/weak table: each row is a check on the item it names.
            strong = next(c for c, cell in enumerate(rows[0]) if _RUBRIC_COLUMN.search(cell))
            for row in rows[1:]:
                owner = _owner(items, _head(row[0], skip_verb=False))
                check = f"Check: {row[strong].strip()}" if strong < len(row) else ""
                (owner.checks if owner else checklist).append(check)
            continue
        if block.container:  # "A complete protocol includes:" + its list
            named = _INCLUDES_VERB.split(block.heading, maxsplit=1)[0]
            owner = _owner(items, _head(named, skip_verb=False)) or _best_item(items, named, "")
            if owner:
                owner.includes += [block.heading] + block.lines
                continue
        owner = _best_item(items, block.heading, "\n".join(block.lines))
        if owner and block.container:
            owner.includes += [block.heading] + block.lines
        elif owner:
            owner.examples.append(_render(block))
        else:
            overview += [block.heading] + block.lines

    overview += constraints

    chunks: List[Chunk] = []

    # Append one finished chunk
    def add(title: str, content: str, done_when: str = "", minutes: float = 0.0,
            type_: str = "task", external: bool = False, example: str = "") -> None:
        chunks.append(Chunk(
            id=len(chunks) + 1, title=title, content=content, word_count=len(content.split()),
            source_sentences=[], type=type_, estimated_minutes=minutes, done_when=done_when,
            external=external, example=example,
        ))

    # No overview text (a pasted single deliverable): no overview step. An empty step would be
    # sent to the model, which then invents a title and summary for it.
    if any(line.strip() for line in overview):
        add(OVERVIEW_TITLE, "\n".join(overview), OVERVIEW_DONE_WHEN, OVERVIEW_MINUTES, type_="concept")
    for item in items:
        external = item.is_process and bool(_EXTERNAL.search(item.text))
        content = "\n".join(item.lines + item.steps + item.includes + item.checks)
        first_line = (item.lines or item.steps)[0]
        add(
            # A placeholder: the refinement model writes the real title.
            title=" ".join(_strip_marker(first_line).split()[:6]) + "...",
            content=content,
            minutes=0.0 if external else _minutes(item),
            external=external,
            example="\n\n".join(item.examples),
        )
    if checklist:
        add(CHECKLIST_TITLE, "\n".join(checklist), CHECKLIST_DONE_WHEN, CHECKLIST_MINUTES)
    return chunks


# Leading lines of a list that pass the test
def _takewhile(lines: Sequence[str], keep) -> List[str]:
    taken: List[str] = []
    for line in lines:
        if not keep(line):
            break
        taken.append(line)
    return taken
