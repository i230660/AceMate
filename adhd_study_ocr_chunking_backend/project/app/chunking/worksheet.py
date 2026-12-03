# Worksheet layout rules around the sentence chunker: tables, shared instructions, fragments, timing

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from app.chunking.validator import is_too_short
from app.preprocessing.text_cleaner import CELL_SEP


# A chunk being built, before it gets a title
@dataclass
class Draft:

    content: str
    type: str = "concept"
    is_task: bool = False
    heading: Optional[str] = None  # heading directly above (titles the chunk)
    section: Optional[str] = None  # latest heading above, however far
    source_sentences: List[int] = field(default_factory=list)
    title: Optional[str] = None  # preset title (table rows)
    is_item: bool = False  # one case of a list: a table row or numbered item
    is_table_row: bool = False
    shared: Optional[str] = None  # instruction line shown above the content
    # Source paragraphs the draft starts and ends in (None for a table row).
    first_paragraph: Optional[Tuple[int, int]] = None
    last_paragraph: Optional[Tuple[int, int]] = None

    # Chunk text: shared instruction, then content
    @property
    def text(self) -> str:
        return f"{self.shared}\n{self.content}" if self.shared else self.content


# Word count of text
def _word_count(text: str) -> int:
    return len(text.split())


# --- Sections -----------------------------------------------------------------

_SECTION_LABEL_RE = re.compile(
    r"^\s*(?:S|Sec\.?|Section|Part)\s*\d+[A-Za-z]?\s*[:.\-–—]\s*", re.IGNORECASE
)
_STATED_TIME_RE = re.compile(r"\(?\s*~?\s*(\d{1,3})\s*(?:min|mins|minutes)\b\.?\s*\)?", re.IGNORECASE)


# Section heading without its label and time ("S1: Pick X (10 min)" -> "Pick X")
def section_title(section: Optional[str]) -> str:
    if not section:
        return ""
    title = _SECTION_LABEL_RE.sub("", section)
    title = _STATED_TIME_RE.sub(" ", title)
    return " ".join(title.split()).strip(" -–—:")


# Minutes stated in a section heading, if any
def stated_minutes(section: Optional[str]) -> Optional[int]:
    match = _STATED_TIME_RE.search(section or "")
    return int(match.group(1)) if match else None


# --- Tables -------------------------------------------------------------------

_ROW_NUMBER_RE = re.compile(r"^\(?(?:\d{1,3}|[a-z])[.)]?$", re.IGNORECASE)
_NUMBER_HEADERS = {"#", "no", "no.", "s.no", "s.no.", "sr", "sr.", "sr.no", "item"}


# Split text into prose and table blocks
def split_blocks(text: str) -> List[Tuple[str, List[str]]]:
    blocks: List[Tuple[str, List[str]]] = []
    run: List[str] = []

    # Close the current run of lines as a block
    def flush_run() -> None:
        kind = "table" if len(run) >= 2 else "prose"
        if run:
            _append(blocks, kind, list(run))
        run.clear()

    for line in text.split("\n"):
        if CELL_SEP in line.strip():
            run.append(line)
            continue
        flush_run()
        _append(blocks, "prose", [line])
    flush_run()
    return blocks


# Add a block, merging with the previous one of the same kind
def _append(blocks: List[Tuple[str, List[str]]], kind: str, lines: List[str]) -> None:
    if blocks and blocks[-1][0] == kind == "prose":
        blocks[-1][1].extend(lines)
    else:
        blocks.append((kind, lines))


# True for a table header row: short cells, no sentences
def _is_header_row(cells: List[str], data_rows: List[List[str]]) -> bool:
    filled = [c for c in cells if c]
    if not filled or not data_rows:
        return False
    if _ROW_NUMBER_RE.match(cells[0]) and cells[0] != "#" and cells[0].lower() not in _NUMBER_HEADERS:
        return False
    return all(_word_count(c) <= 4 and not c.endswith((".", "?", "!")) for c in filled)


# One chunk per table row, each cell labelled with its column name
def table_drafts(lines: List[str], section: Optional[str]) -> List[Draft]:
    rows = [[cell.strip() for cell in line.strip().split(CELL_SEP)] for line in lines]
    rows = [row for row in rows if any(row)]
    if not rows:
        return []

    header: List[str] = []
    if _is_header_row(rows[0], rows[1:]):
        header, rows = rows[0], rows[1:]

    numbered = all(_ROW_NUMBER_RE.match(row[0]) for row in rows)
    if header and (
        (numbered and len(header) == max(len(row) for row in rows))
        or header[0].lower() in _NUMBER_HEADERS
    ):
        header = header[1:]

    base = section_title(section)
    first_name = header[0].lower() if header and header[0] else "row"

    drafts: List[Draft] = []
    for position, row in enumerate(rows, start=1):
        label = row[0].strip("().") if numbered else str(position)
        cells = row[1:] if numbered else row
        names = header + [""] * (len(cells) - len(header))

        body = [f"{name}: {cell}" if name else cell for name, cell in zip(names, cells) if cell]
        to_fill = [name for name, cell in zip(names, cells + [""] * len(names)) if name and not cell]
        if not body:
            continue

        # One instruction naming where to write, e.g. "(fill in: A, B)"
        shared = base
        if to_fill:
            columns = ", ".join(to_fill)
            shared = f"{shared} (fill in: {columns})" if shared else f"Fill in: {columns}."

        drafts.append(
            Draft(
                content="\n".join(body),
                type="task",
                is_task=True,
                section=section,
                title=f"{base or 'Table'}: {first_name} {label}",
                is_item=True,
                is_table_row=True,
                shared=shared or None,
            )
        )
    return drafts


# --- Instructions travel with their cases --------------------------------------

_LEAD_IN_CUE_RE = re.compile(r"\b(each|every|following|below)\b", re.IGNORECASE)
_FIRST_SENTENCE_RE = re.compile(r"(?<=[.!?:])\s+")
_LEAD_IN_MAX_WORDS = 60


# First sentence of text
def _first_sentence(text: str) -> str:
    first_line = text.strip().split("\n")[0]
    return _FIRST_SENTENCE_RE.split(first_line)[0].strip()


# Take the instruction that introduces a table off the text before it
def _take_lead_in(before: List[Draft], run: List[Draft]) -> Optional[Draft]:
    if not before or before[-1].is_item or before[-1].section != run[0].section:
        return None

    if not run[0].is_table_row:
        last = before[-1]
        cued = last.content.rstrip().endswith(":") or bool(_LEAD_IN_CUE_RE.search(last.content))
        if len(run) >= 2 and cued and _word_count(last.content) <= _LEAD_IN_MAX_WORDS:
            return before.pop()
        return None

    # Text between a heading and its table belongs to the table
    start = len(before) - 1
    while (
        run[0].section is not None
        and start > 0
        and not before[start - 1].is_item
        and before[start - 1].section == run[0].section
    ):
        start -= 1
    parts = before[start:]
    if sum(_word_count(p.content) for p in parts) > _LEAD_IN_MAX_WORDS:
        return None
    del before[start:]
    lead = parts[0]
    for part in parts[1:]:
        lead.content = f"{lead.content} {part.content}"
        lead.source_sentences = lead.source_sentences + part.source_sentences
    return lead


# Give every case its introducing instruction so it reads alone
def attach_lead_ins(drafts: List[Draft]) -> List[Draft]:
    result: List[Draft] = []
    i = 0
    while i < len(drafts):
        if not drafts[i].is_item:
            result.append(drafts[i])
            i += 1
            continue

        end = i
        while (
            end < len(drafts)
            and drafts[end].is_item
            and drafts[end].section == drafts[i].section
            and drafts[end].is_table_row == drafts[i].is_table_row
        ):
            end += 1
        run = drafts[i:end]

        lead = _take_lead_in(result, run)
        if lead:
            short = _first_sentence(lead.content)
            for position, item in enumerate(run):
                item.shared = lead.content if position == 0 else short
            run[0].source_sentences = lead.source_sentences + run[0].source_sentences

        result.extend(run)
        i = end
    return result


# --- Intro-only chunks ----------------------------------------------------------

_INTRO_MAX_WORDS = 12
_OPTION_LINE_MAX_WORDS = 10


# True for a chunk with nothing to do that only sets up the next one
def _is_intro(draft: Draft) -> bool:
    if draft.is_task or draft.is_item or draft.type in {"definition", "example"}:
        return False
    content = draft.content.strip()
    if _word_count(content) <= _INTRO_MAX_WORDS:
        return True
    lines = [line for line in content.split("\n") if line.strip()]
    return len(lines) >= 2 and all(_word_count(line) <= _OPTION_LINE_MAX_WORDS for line in lines)


# Add text to the end of a chunk
def _absorb(target: Draft, extra: Draft) -> None:
    target.content = f"{target.content}\n{extra.text}"
    target.source_sentences = target.source_sentences + extra.source_sentences
    target.last_paragraph = extra.last_paragraph
    if extra.is_task and not target.is_task:
        target.is_task, target.type = True, extra.type


# Add text to the start of a chunk
def _prepend(target: Draft, extra: Draft) -> None:
    target.content = f"{extra.text}\n{target.content}"
    target.source_sentences = extra.source_sentences + target.source_sentences
    target.first_paragraph = extra.first_paragraph
    target.heading = extra.heading or target.heading


# Fragments this short are labels for what follows
_LABEL_MAX_WORDS = 3


# Merge fragments too thin to be a step into a neighbour
def merge_fragments(drafts: List[Draft]) -> List[Draft]:
    result: List[Draft] = []
    carried: List[Draft] = []
    for draft in drafts:
        if carried and not draft.is_table_row:
            for fragment in reversed(carried):
                _prepend(draft, fragment)
            carried = []

        if draft.is_table_row or not is_too_short(draft.text):
            result.append(draft)
            continue

        previous = result[-1] if result and not result[-1].is_table_row else None
        is_label = len(draft.text.split()) <= _LABEL_MAX_WORDS
        if previous is not None and not is_label and previous.section == draft.section:
            _absorb(previous, draft)
        else:
            carried.append(draft)

    # Labels with nothing after them join the last chunk, or stand alone.
    for fragment in carried:
        if result and not result[-1].is_table_row:
            _absorb(result[-1], fragment)
        else:
            result.append(fragment)
    return result


# Keep a line ending in ":" with the list it introduces
def join_colon_lists(drafts: List[Draft]) -> List[Draft]:
    result: List[Draft] = []
    i = 0
    while i < len(drafts):
        draft = drafts[i]
        result.append(draft)
        i += 1
        if not draft.content.rstrip().endswith(":") or draft.is_table_row:
            continue
        if i >= len(drafts) or drafts[i].section != draft.section or drafts[i].is_table_row:
            continue

        _absorb(draft, drafts[i])
        i += 1
        while (
            i < len(drafts)
            and not drafts[i].is_item
            and draft.last_paragraph is not None
            and drafts[i].first_paragraph == draft.last_paragraph
        ):
            _absorb(draft, drafts[i])
            i += 1
    return result


# Merge each setup-only chunk into the chunk after it
def merge_intros(drafts: List[Draft]) -> List[Draft]:
    result: List[Draft] = []
    i = 0
    while i < len(drafts):
        if not _is_intro(drafts[i]):
            result.append(drafts[i])
            i += 1
            continue

        end = i
        while end < len(drafts) and _is_intro(drafts[end]) and drafts[end].section == drafts[i].section:
            end += 1
        intros = drafts[i:end]
        target = drafts[end] if end < len(drafts) and drafts[end].section == drafts[i].section else None

        if target is None or not target.is_task:
            # Nothing to do follows in this section: the intro stands alone.
            result.extend(intros)
            i = end
            continue

        intro = "\n".join(p.content for p in intros)
        if target.shared:
            target.shared = f"{intro}\n{target.shared}"
        else:
            target.content = f"{intro}\n{target.content}"
        target.heading = intros[0].heading or target.heading
        target.source_sentences = [s for p in intros for s in p.source_sentences] + target.source_sentences
        target.first_paragraph = intros[0].first_paragraph
        result.append(target)
        i = end + 1

    return result


# --- Time estimates --------------------------------------------------------------

_READING_WORDS_PER_MINUTE = 130
_WRITING_WORDS_PER_MINUTE = 20

_WORD_TARGET_RE = re.compile(r"(\d{2,4})\s*(?:-|–|to)?\s*\d{0,4}\s*words?\b", re.IGNORECASE)
_LONG_WRITING_RE = re.compile(
    r"\b(?:write|draft|produce|prepare|compose)\b[^.?!]{0,40}\b(?:essay|report|article)\b", re.IGNORECASE
)
_PARAGRAPH_RE = re.compile(r"\b(paragraphs?|in detail|discuss|summar[iy]se?|reflect)\b", re.IGNORECASE)
_DIAGNOSE_RE = re.compile(r"\b(diagnos\w*|risks?|bias\w*|what'?s wrong|problems?|errors?|flaws?)\b", re.IGNORECASE)
_MITIGATE_RE = re.compile(r"\b(mitigat\w*|reduce|prevent|fix|resolve|address)\b", re.IGNORECASE)
_REWRITE_RE = re.compile(r"\b(rewrit\w*|revis\w*|redraft\w*|rephras\w*|improve|correct|edit)\b", re.IGNORECASE)
_CHOOSE_RE = re.compile(
    r"\b(choose|pick|select|which|match|decide|classify|circle|tick|justif\w*|reason|why)\b",
    re.IGNORECASE,
)


# Minutes for a chunk from the kind of work it asks for
def base_minutes(draft: Draft) -> int:
    text = draft.text
    if not draft.is_task:
        return max(1, round(_word_count(text) / _READING_WORDS_PER_MINUTE))

    target = _WORD_TARGET_RE.search(text)
    if target:
        return max(5, round(int(target.group(1)) / _WRITING_WORDS_PER_MINUTE))
    if _LONG_WRITING_RE.search(text):
        return 10
    if _PARAGRAPH_RE.search(text):
        return 5
    if _DIAGNOSE_RE.search(text) and _MITIGATE_RE.search(text):
        return 4
    if _REWRITE_RE.search(text) or _DIAGNOSE_RE.search(text) or _MITIGATE_RE.search(text):
        return 3
    if _CHOOSE_RE.search(text) or draft.type == "question":
        return 2
    # Any other instruction: a couple of minutes, more when there is more to read.
    return 2 + round(_word_count(text) / _READING_WORDS_PER_MINUTE)


# Whole minutes in proportion to weights, at least 1 each, adding up to total
def _fit_to_total(weights: List[int], total: int) -> List[int]:
    if total <= len(weights):
        return [1] * len(weights)
    spare = total - len(weights)
    weight_sum = sum(weights)
    shares = [w * spare / weight_sum for w in weights]
    minutes = [1 + int(share) for share in shares]
    by_remainder = sorted(range(len(weights)), key=lambda i: shares[i] - int(shares[i]), reverse=True)
    for i in by_remainder[: total - sum(minutes)]:
        minutes[i] += 1
    return minutes


# Minutes for every chunk, matching a section's stated time when given
def assign_minutes(drafts: List[Draft]) -> List[float]:
    minutes = [base_minutes(d) for d in drafts]

    start = 0
    while start < len(drafts):
        end = start
        while end < len(drafts) and drafts[end].section == drafts[start].section:
            end += 1
        total = stated_minutes(drafts[start].section)
        if total:
            minutes[start:end] = _fit_to_total(minutes[start:end], total)
        start = end

    return [float(m) for m in minutes]
