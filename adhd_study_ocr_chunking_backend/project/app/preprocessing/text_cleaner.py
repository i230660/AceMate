# Fixes OCR damage (broken wraps, hyphenation, junk characters, tables) without changing the wording

from __future__ import annotations

import re
from collections import Counter

# Junk characters OCR produces from borders and decorations
_ARTIFACT_CHARS = re.compile(r"[\u2500-\u257F\u25A0-\u25FF|`]")

# A line that is only an underline or separator
_DECORATIVE_LINE = re.compile(r"^[\s_~\-=*.]{3,}$")

# A line break in the middle of a sentence
_SENTENCE_END = re.compile(r"[.!?:;)\]\"'…]\s*$")
_HYPHEN_LINEBREAK = re.compile(r"(\w)-\s*\n\s*(\w)")
_MULTI_SPACE = re.compile(r" {2,}")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_SPACE_BEFORE_PUNCT = re.compile(r"(?<=\S)[ \n]+([.,!?;:])")
_TRAILING_LINE_SPACE = re.compile(r" +\n")

# --- Tables and lists ------------------------------------------------------

# Table cells are joined with a tab so the column structure survives
CELL_SEP = "\t"

# Gaps that separate table cells: tab, pipe or three or more spaces
_CELL_GAP = re.compile(r"\t| {3,}|\s*\|\s*")

# The start of a list item: "1.", "2)", "(a)", "Q3:", or a bullet.
_LIST_ITEM = re.compile(
    r"^(?:[-•▪◦*–]\s+"
    r"|\(?(?:\d{1,2}|[a-zA-Z]|[ivx]{1,4})[.)]\s+"
    r"|Q(?:uestion)?\s*\d{1,2}[:.)]\s+)"
)

# "1 How common is..." - an item number with no punctuation after it.
_BARE_ITEM_NUMBER = re.compile(r"^(\d{1,2})\s+(?=[A-Z\"“])")


# A list marker followed by a wide gap ("1.   Draft")
_SPACED_MARKER = re.compile(
    r"^(\s*)([-•▪◦*–]|\(?\d{1,2}[.)]|\(?[a-zA-Z][.)])[ \t]{2,}(?=\S)", re.MULTILINE
)


# Close the wide gap after list markers so lists aren't read as tables
def _normalise_markers(text: str) -> str:
    return _SPACED_MARKER.sub(r"\1\2 ", text)


# --- Copied PDF layouts ----------------------------------------------------------

# Labels that open a key/value line in an assignment's metadata block.
_METADATA_KEYS = {
    "due", "due date", "deadline", "weight", "weighting", "worth", "format", "graded on",
    "grading", "marking", "assessed on", "clo", "clos", "clo(s)", "learning outcomes",
    "supersedes", "length", "word count", "word limit", "submission", "submit", "team size",
    "group size", "stage", "design thinking stage", "module", "course", "released",
}
_LABEL_MAX_WORDS = 4
_MIN_METADATA_PAIRS = 3


# True for a known metadata label ("Due", "Weight")
def _is_label(line: str) -> bool:
    words = line.strip().split()
    return (
        0 < len(words) <= _LABEL_MAX_WORDS
        and line.strip()[0].isupper()
        and not line.strip().endswith((".", "?", "!", ":", ";", ","))
        and CELL_SEP not in line
    )


# Join PDF metadata labels with their values ("Due" / "Week 5" -> "Due: Week 5")
def _join_key_value_lines(text: str) -> str:
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        j, pairs = i, []
        while j + 1 < len(lines) and _is_label(lines[j]) and lines[j + 1].strip():
            pairs.append(j)
            j += 2
        # The metadata block starts at its first known label
        while pairs and lines[pairs[0]].strip().lower() not in _METADATA_KEYS:
            pairs.pop(0)
        known = sum(1 for p in pairs if lines[p].strip().lower() in _METADATA_KEYS)
        if len(pairs) >= _MIN_METADATA_PAIRS and known >= 2:
            for p in pairs:
                lines[p] = f"{lines[p].strip()}: {lines[p + 1].strip()}"
                lines[p + 1] = None
            i = j
        else:
            i += 1
    return "\n".join(line for line in lines if line is not None)


# True for one metadata fact ("Due: Week 5")
def is_metadata_line(line: str) -> bool:
    label, colon, value = line.strip().partition(": ")
    return bool(colon and value) and label.lower() in _METADATA_KEYS


_TABLE_MIN_COLUMNS, _TABLE_MAX_COLUMNS = 2, 6
_HEADER_CELL_MAX_WORDS = 8
_SHORT_CELL_WORDS = 5
# A real table row has at least one cell with this many words
_ROW_MIN_WORDS = 3
_WORD = re.compile(r"[A-Za-z]{3,}")


# True for a cell that looks like a column name
def _is_header_cell(line: str) -> bool:
    stripped = line.strip()
    return (
        bool(stripped)
        and len(stripped.split()) <= _HEADER_CELL_MAX_WORDS
        and not stripped.endswith((".", "?", "!", ":", ";", ",", "”", '"'))
        and not stripped.startswith(("“", '"'))
        and not _LIST_ITEM.match(stripped)
        and CELL_SEP not in stripped
        and ": " not in stripped  # "Weight: 2%" is a metadata line, not a column name
        and bool(_WORD.search(stripped))  # a column is named in words
    )


# Column count that reads a one-cell-per-line block as a table, or 0
def _best_table(block: list[str]) -> int:
    if any(is_metadata_line(cell) for cell in block):
        return 0  # an assignment's metadata block, not a table
    best, best_score = 0, -1.0
    for columns in range(_TABLE_MIN_COLUMNS, _TABLE_MAX_COLUMNS + 1):
        if len(block) % columns or len(block) // columns < 3:
            continue
        if not all(_is_header_cell(cell) for cell in block[:columns]):
            continue
        rows = [block[r:r + columns] for r in range(columns, len(block), columns)]
        if not all(any(len(_WORD.findall(cell)) >= _ROW_MIN_WORDS for cell in row) for row in rows):
            continue  # fragments or a run of short headings, not rows
        score = sum(len(row[0].split()) <= _SHORT_CELL_WORDS for row in rows) / len(rows)
        if score > best_score:
            best, best_score = columns, score
    return best


# Rebuild PDF tables (one cell per line) as tab-separated rows
def _rebuild_line_tables(text: str) -> str:
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        end = i
        while end < len(lines) and lines[end].strip():
            end += 1
        run = lines[i:end]
        start = next(
            (s for s in range(len(run) - 1)
             if _is_header_cell(run[s]) and _is_header_cell(run[s + 1]) and _best_table(run[s:])),
            None,
        )
        if start is None:
            out.extend(run)
        else:
            block = [cell.strip() for cell in run[start:]]
            columns = _best_table(block)
            out.extend(run[:start])
            out.extend(CELL_SEP.join(block[r:r + columns]) for r in range(0, len(block), columns))
        if end < len(lines):
            out.append(lines[end])
        i = end + 1
    return "\n".join(out)


# Split a line into table cells
def _cells(line: str) -> list[str]:
    # Trailing tabs are empty cells, so only spaces are trimmed
    cells = [cell.strip() for cell in _CELL_GAP.split(line.lstrip().rstrip(" \r"))]
    # A row drawn with border pipes ("| a | b |") has an empty cell at each end.
    if "|" in line:
        while cells and not cells[0]:
            cells.pop(0)
        while cells and not cells[-1]:
            cells.pop()
    return cells


# Mark runs of multi-cell lines as tab-separated table rows
def _mark_table_rows(text: str) -> str:
    lines = text.split("\n")
    cells = [_cells(line) for line in lines]
    # Rows with one filled cell count only next to full rows
    full = [sum(1 for cell in c if cell) >= 2 for c in cells]
    partial = [len(c) >= 2 and any(c) for c in cells]

    i = 0
    while i < len(lines):
        end = i
        while end < len(lines) and partial[end]:
            end += 1
        is_table = end - i >= 2 and any(full[i:end])
        for n in range(i, max(end, i + 1)):
            lines[n] = CELL_SEP.join(cells[n]) if is_table and n < end else lines[n].replace("\t", " ")
        i = max(end, i + 1)
    return "\n".join(lines)


# Add the missing dot to bare item numbers ("1 How" -> "1. How")
def _punctuate_bare_item_numbers(text: str) -> str:
    lines = text.split("\n")
    expected = 1
    numbered: list[int] = []
    for i, line in enumerate(lines):
        match = _BARE_ITEM_NUMBER.match(line.strip())
        if match and int(match.group(1)) == expected and CELL_SEP not in line:
            numbered.append(i)
            expected += 1
    if len(numbered) >= 2:
        for i in numbered:
            lines[i] = _BARE_ITEM_NUMBER.sub(r"\1. ", lines[i].strip(), count=1)
    return "\n".join(lines)


# --- Page furniture -----------------------------------------------------------

# A line that is only a page number: "3", "Page 3", "- 3 -", "3 / 12", "Page 3 of 12".
_PAGE_NUMBER = re.compile(
    r"^\s*(?:page\s*)?[-\u2013\u2014]?\s*\d{1,3}\s*(?:(?:/|of)\s*\d{1,3})?\s*[-\u2013\u2014]?\s*$",
    re.IGNORECASE,
)
# A line must be this long and repeat this often to be a page header
_FURNITURE_MIN_WORDS = 4
_FURNITURE_MIN_REPEATS = 3


# Remove page numbers and repeated page headers/footers
def _drop_page_furniture(text: str) -> str:
    lines = text.split("\n")
    keys = [" ".join(line.split()).lower() for line in lines]
    repeats = Counter(
        key for line, key in zip(lines, keys)
        if CELL_SEP not in line and len(key.split()) >= _FURNITURE_MIN_WORDS
    )
    kept, seen = [], set()
    for line, key in zip(lines, keys):
        if _PAGE_NUMBER.match(line):
            continue
        if repeats.get(key, 0) >= _FURNITURE_MIN_REPEATS:
            if key in seen:
                continue
            seen.add(key)
        kept.append(line)
    return "\n".join(kept)


# Rejoin words split by a hyphen at a line end
def _rejoin_hyphenated_words(text: str) -> str:
    return _HYPHEN_LINEBREAK.sub(r"\1\2", text)


_HEADING_MAX_CHARS = 70
_ALL_CAPS_MIN_LETTERS = 4
_LINKING_PUNCT = tuple(".!?")

# Small words a Title Case heading keeps lowercase
_MINOR_WORDS = {
    "a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into", "of", "on",
    "or", "per", "the", "to", "vs", "via", "with",
}
# The title of an attached document ("Addendum to D1A: Piloting ...").
_ATTACHMENT_TITLE = re.compile(r"^(?:Addendum|Appendix|Annex|Supplement)\b")
_ATTACHMENT_TITLE_MAX_WORDS = 16

# "S1: Pick the Evidence Source", "Section 2 - Bias clinic", "Part 3: ..."
_SECTION_LABEL = re.compile(
    r"^(?:S\d+[A-Za-z]?|(?:Sec\.?|Section|Part|Task|Component|Step|Stage|Activity|Exercise)\s*(?:\d+[A-Za-z]?|[A-Z])"
    r"|[A-Z]\d+\.)"
    r"(?:(?:\s*[:.\-–—]\s*|\s+)\S|\s*[:.]?\s*$)"
)
_SECTION_LABEL_MAX_WORDS = 12
_BLANK_RUN = "__"  # an answer blank: a line holding one is a slot to fill, never a heading
_STANDALONE_MAX_WORDS = 8


# True when a line looks like a heading (length, capitals, punctuation)
def is_probable_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped or CELL_SEP in stripped:
        return False
    if stripped.endswith(_LINKING_PUNCT) or _BLANK_RUN in stripped:
        return False
    # The title of an attached document is often longer than a heading.
    if _ATTACHMENT_TITLE.match(stripped) and len(stripped.split()) <= _ATTACHMENT_TITLE_MAX_WORDS:
        return True
    if len(stripped) > _HEADING_MAX_CHARS:
        return False
    if _SECTION_LABEL.match(stripped):
        return len(stripped.split()) <= _SECTION_LABEL_MAX_WORDS
    # Lists of names or a label ending in a number are data rows, not headings
    if stripped.count(",") >= 2 or stripped.split()[-1].strip("()").isdigit():
        return False

    letters = [c for c in stripped if c.isalpha()]
    if not letters:
        return False

    words = stripped.split()
    if len(words) > 10:
        return False

    # Short labels like "Q3" or "Answer:" are not headings
    if len(words) == 1 and stripped.endswith(":"):
        return False
    is_all_caps = stripped.upper() == stripped and len(letters) >= _ALL_CAPS_MIN_LETTERS

    # Judge each word by its first letter; item numbers don't count
    first_letters = [next((c for c in w if c.isalpha()), "") for w in words]
    significant = [
        letter for w, letter in zip(words, first_letters)
        if letter and w.strip("\"'“”()").lower() not in _MINOR_WORDS
    ]
    is_title_case = bool(significant) and all(letter.isupper() for letter in significant)

    return is_all_caps or is_title_case


# True when a line reads like content (sentence, list item or table row)
def _starts_content(line: str) -> bool:
    stripped = line.strip()
    return (
        stripped.endswith((".", "?", "!", ":", "…", ")", '"', "”"))
        or len(stripped.split()) > _STANDALONE_MAX_WORDS
        or CELL_SEP in stripped
        or bool(_LIST_ITEM.match(stripped))
        or _BLANK_RUN in stripped
    )


# True for a short line with a blank line above and content below
def is_standalone_heading(previous: str, line: str, following: str) -> bool:
    stripped = line.strip()
    if not stripped or previous.strip() or not following.strip():
        return False
    words = stripped.split()
    return (
        len(words) <= _STANDALONE_MAX_WORDS
        and stripped[0].isupper()
        # Text after a heading starts with a capital
        and not following.strip()[0].islower()
        # And it is content, not another short label
        and _starts_content(following)
        and not stripped.endswith((".", "?", "!", ",", ";"))
        and not (len(words) == 1 and stripped.endswith(":"))
        and stripped.count(",") < 2
        and not words[-1].strip("()").isdigit()
        and _BLANK_RUN not in stripped
        and CELL_SEP not in stripped
        and not _LIST_ITEM.match(stripped)
        and not is_metadata_line(stripped)
    )


# Merge mid-sentence line wraps, keeping headings, lists and tables
def _rejoin_wrapped_lines(text: str) -> str:
    lines = text.split("\n")
    merged: list[str] = []
    heading: list[bool] = []  # parallel to merged: is that line a heading?

    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            merged.append("")  # keep paragraph breaks
            heading.append(False)
            continue

        is_heading = is_probable_heading(stripped) or is_standalone_heading(
            lines[i - 1] if i else "", line, lines[i + 1] if i + 1 < len(lines) else ""
        )
        if is_heading or CELL_SEP in stripped or _LIST_ITEM.match(stripped) or is_metadata_line(stripped):
            merged.append(stripped)
            heading.append(is_heading)
            continue

        if (
            merged
            and merged[-1] != ""
            and CELL_SEP not in merged[-1]
            and not heading[-1]
            and not is_metadata_line(merged[-1])
            and not _SENTENCE_END.search(merged[-1])
        ):
            merged[-1] = f"{merged[-1]} {stripped}"
            continue

        merged.append(stripped)
        heading.append(False)

    return "\n".join(merged)


# Remove junk characters
def _remove_artifacts(text: str) -> str:
    return _ARTIFACT_CHARS.sub("", text)


# Drop lines that are only a drawn rule
def _strip_decorative_lines(text: str) -> str:
    return "\n".join(
        "" if _DECORATIVE_LINE.match(line) else line for line in text.split("\n")
    )


# Collapse extra spaces and blank lines
def _normalize_whitespace(text: str) -> str:
    text = _TRAILING_LINE_SPACE.sub("\n", text)
    text = _MULTI_SPACE.sub(" ", text)
    text = _MULTI_NEWLINE.sub("\n\n", text)
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    return text.strip()


# Clean raw OCR text: run every cleaning step in order
def clean_text(raw_text: str) -> str:
    if not raw_text or not raw_text.strip():
        return ""

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = _normalise_markers(text)
    text = _join_key_value_lines(text)
    text = _rebuild_line_tables(text)
    text = _mark_table_rows(text)
    text = _drop_page_furniture(text)
    text = _remove_artifacts(text)
    text = _strip_decorative_lines(text)
    text = _punctuate_bare_item_numbers(text)
    text = _rejoin_hyphenated_words(text)
    text = _rejoin_wrapped_lines(text)
    text = _normalize_whitespace(text)
    return text
