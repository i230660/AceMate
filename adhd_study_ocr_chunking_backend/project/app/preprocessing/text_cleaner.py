"""
Text cleaning for raw OCR output.

The goal here is narrow on purpose: fix the *mechanical* damage OCR causes
(broken line wraps, doubled whitespace, stray hyphenation, weird artifact
characters) without touching the actual educational content or wording.
Nothing in this module is allowed to change what a sentence *means*.
"""

from __future__ import annotations

import re
from collections import Counter

# Characters PaddleOCR occasionally emits for noise/decorative glyphs that
# are never part of real educational text (box-drawing, control pictures,
# stray pipes from table borders, etc).
#
# Underscores are deliberately NOT in this set: on a worksheet a run of
# underscores is a fill-in-the-blank ("it is called __________."), which is
# meaningful content, and removing it would change what the task asks.
# Purely decorative underscore/dash rules are handled by
# `_strip_decorative_lines` instead, which only drops a line that carries
# nothing else.
_ARTIFACT_CHARS = re.compile(r"[\u2500-\u257F\u25A0-\u25FF|`]")

# A line made up entirely of rule/underline characters - an answer line or a
# separator drawn on the page, with no text of its own.
_DECORATIVE_LINE = re.compile(r"^[\s_~\-=*.]{3,}$")

# A line wrap in the middle of a sentence: OCR splits
# "green plants\nconvert light" -> we want "green plants convert light".
# Heuristic: a line break where the previous line does NOT end in sentence
# punctuation and the next line does NOT start with an uppercase letter that
# looks like a new sentence/heading.
_SENTENCE_END = re.compile(r"[.!?:;)\]\"'…]\s*$")
_HYPHEN_LINEBREAK = re.compile(r"(\w)-\s*\n\s*(\w)")
_MULTI_SPACE = re.compile(r" {2,}")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_SPACE_BEFORE_PUNCT = re.compile(r"(?<=\S)[ \n]+([.,!?;:])")
_TRAILING_LINE_SPACE = re.compile(r" +\n")

# --- Tables and lists ------------------------------------------------------

# A table row is kept as its cells joined by one tab. That tab is the only
# record of the column structure once whitespace is normalised, and the
# chunker relies on it (app/chunking/worksheet.py) to keep header rows and
# row numbers out of the chunks.
CELL_SEP = "\t"

# Gaps that separate cells: a tab, a pipe, or a run of three or more spaces
# (how a table usually arrives when it is pasted as text).
_CELL_GAP = re.compile(r"\t| {3,}|\s*\|\s*")

# The start of a list item: "1.", "2)", "(a)", "Q3:", or a bullet.
_LIST_ITEM = re.compile(
    r"^(?:[-•▪◦*–]\s+"
    r"|\(?(?:\d{1,2}|[a-zA-Z]|[ivx]{1,4})[.)]\s+"
    r"|Q(?:uestion)?\s*\d{1,2}[:.)]\s+)"
)

# "1 How common is..." - an item number with no punctuation after it.
_BARE_ITEM_NUMBER = re.compile(r"^(\d{1,2})\s+(?=[A-Z\"“])")


# A list marker followed by a wide gap ("1.   Draft", "•     Opening") - how
# lists arrive when copied out of a PDF. Without this, the gap reads as a
# column boundary and every list becomes a two-column table.
_SPACED_MARKER = re.compile(
    r"^(\s*)([-•▪◦*–]|\(?\d{1,2}[.)]|\(?[a-zA-Z][.)])[ \t]{2,}(?=\S)", re.MULTILINE
)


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


def _is_label(line: str) -> bool:
    words = line.strip().split()
    return (
        0 < len(words) <= _LABEL_MAX_WORDS
        and line.strip()[0].isupper()
        and not line.strip().endswith((".", "?", "!", ":", ";", ","))
        and CELL_SEP not in line
    )


def _join_key_value_lines(text: str) -> str:
    """
    "Due" / "Week 5" / "Weight" / "2% of final grade" -> "Due: Week 5" /
    "Weight: 2% of final grade". A PDF metadata block copies as one label
    per line with its value under it; joined, each fact is one line again.
    Only a run of three or more such pairs, two of them known labels, counts.
    """
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        j, pairs = i, []
        while j + 1 < len(lines) and _is_label(lines[j]) and lines[j + 1].strip():
            pairs.append(j)
            j += 2
        # Title lines can look like a label and its value; the block itself
        # starts at its first known label.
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


def is_metadata_line(line: str) -> bool:
    """True for one fact of an assignment's metadata block ("Due: Week 5")."""
    label, colon, value = line.strip().partition(": ")
    return bool(colon and value) and label.lower() in _METADATA_KEYS


_TABLE_MIN_COLUMNS, _TABLE_MAX_COLUMNS = 2, 6
_HEADER_CELL_MAX_WORDS = 8
_SHORT_CELL_WORDS = 5
# A row of a real table says something: one of its cells has this many words.
# (Maths broken across lines - "x→−1", "5", "2" - never does.)
_ROW_MIN_WORDS = 3
_WORD = re.compile(r"[A-Za-z]{3,}")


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


def _best_table(block: list[str]) -> int:
    """
    The column count that reads `block` (one cell per line, header first)
    as a table, or 0 if none does. Every header cell must look like a column
    name and the cells must fill whole rows; among the column counts that
    fit, the one whose first column holds short labels wins (ties: fewest).
    """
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


def _rebuild_line_tables(text: str) -> str:
    """
    A table copied out of a PDF arrives one cell per line, header first.
    Rebuild it as one tab-separated line per row, so that it is never read
    as a paragraph. A table runs from its header to the next blank line.
    """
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


def _cells(line: str) -> list[str]:
    # Trailing tabs are empty cells (an answer column left blank), so only
    # spaces are trimmed from the end.
    cells = [cell.strip() for cell in _CELL_GAP.split(line.lstrip().rstrip(" \r"))]
    # A row drawn with border pipes ("| a | b |") has an empty cell at each end.
    if "|" in line:
        while cells and not cells[0]:
            cells.pop(0)
        while cells and not cells[-1]:
            cells.pop()
    return cells


def _mark_table_rows(text: str) -> str:
    """
    Rewrite table rows as tab-separated cells.

    One line with wide gaps in it is just loosely spaced text, so only a run
    of two or more consecutive multi-cell lines counts as a table. Every
    other line has its tabs turned into spaces, leaving a tab to mean
    exactly one thing afterwards: a cell boundary inside a table.
    """
    lines = text.split("\n")
    cells = [_cells(line) for line in lines]
    # A full row has two or more filled cells. A row with one filled cell
    # and blanks beside it ("Audience<tab><tab>") is a row too, but only next
    # to full rows: on its own it is just a word followed by whitespace.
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


def _punctuate_bare_item_numbers(text: str) -> str:
    """
    "1 How common...", "2 Why do..." -> "1. How common...", "2. Why do...".

    A table that lost its columns leaves each row number glued to the row's
    text. Only lines whose numbers count up from 1 are touched, so a sentence
    that merely starts with a number ("3 Billy Goats Gruff") is left alone.
    """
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
# A running header or footer repeats on every page. A line must be this long
# and repeat this often to count, so a short label that legitimately recurs
# ("Answer: ____") is never taken for one.
_FURNITURE_MIN_WORDS = 4
_FURNITURE_MIN_REPEATS = 3


def _drop_page_furniture(text: str) -> str:
    """
    Remove what a printed or PDF page adds around the content: page numbers,
    and running headers or footers. A repeated line is kept once, where it
    first appears, so a heading that happens to repeat is not lost.
    """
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


def _rejoin_hyphenated_words(text: str) -> str:
    """
    Fix words that OCR split across a line-wrap with a hyphen, e.g.
    "photosynthe-\nsis" -> "photosynthesis".
    """
    return _HYPHEN_LINEBREAK.sub(r"\1\2", text)


_HEADING_MAX_CHARS = 70
_ALL_CAPS_MIN_LETTERS = 4
_LINKING_PUNCT = tuple(".!?")

# Short words a Title Case heading leaves in lower case ("Participant
# Criteria and Sampling Strategy", "What to Look For").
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


def is_probable_heading(line: str) -> bool:
    """
    Heuristic heading detector, per PART 6 of the spec:
    "use line length, capitalization, punctuation, surrounding text".

    A line is treated as a probable heading when it:
      - is short (a heading, not a paragraph),
      - does not end in normal sentence punctuation (. ! ?),
      - is written in a heading-like case: fully uppercase, or every
        significant word capitalized (Title Case), or opens with a section
        label ("S1:", "Section 2 -", "Part 3:").

    A table row is never a heading, however short its cells are.

    This is intentionally simple (no OCR bounding-box/font-size signal is
    guaranteed to be available), but works well for the common worksheet
    pattern of "ALL CAPS TITLE" or "Title Case Heading" on its own line.
    """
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
    # A list of things in brackets or commas ("Bike (BikeID, Model, Rate)")
    # is a schema or a data row; so is a label ending in a bare number
    # ("Introduction 10"), which is a marks or table row.
    if stripped.count(",") >= 2 or stripped.split()[-1].strip("()").isdigit():
        return False

    letters = [c for c in stripped if c.isalpha()]
    if not letters:
        return False

    words = stripped.split()
    if len(words) > 10:
        return False

    # "A 12" or "Q3" is a stray table row or item label, not a capitalised
    # heading; and a single word with a colon ("Answer:", "Working:") is an
    # answer slot.
    if len(words) == 1 and stripped.endswith(":"):
        return False
    is_all_caps = stripped.upper() == stripped and len(letters) >= _ALL_CAPS_MIN_LETTERS

    # A word is judged by its first letter, past any opening quote or bracket;
    # an item number ("2.") does not count either way.
    first_letters = [next((c for c in w if c.isalpha()), "") for w in words]
    significant = [
        letter for w, letter in zip(words, first_letters)
        if letter and w.strip("\"'“”()").lower() not in _MINOR_WORDS
    ]
    is_title_case = bool(significant) and all(letter.isupper() for letter in significant)

    return is_all_caps or is_title_case


def _starts_content(line: str) -> bool:
    stripped = line.strip()
    return (
        stripped.endswith((".", "?", "!", ":", "…", ")", '"', "”"))
        or len(stripped.split()) > _STANDALONE_MAX_WORDS
        or CELL_SEP in stripped
        or bool(_LIST_ITEM.match(stripped))
        or _BLANK_RUN in stripped
    )


def is_standalone_heading(previous: str, line: str, following: str) -> bool:
    """
    A heading recognised by where it stands rather than how it is
    capitalised: a short line with a blank line above it and text straight
    below it, not ending like a sentence ("The scenario", "Before you
    start"). Sentence-case headings are as common as Title Case ones.
    """
    stripped = line.strip()
    if not stripped or previous.strip() or not following.strip():
        return False
    words = stripped.split()
    return (
        len(words) <= _STANDALONE_MAX_WORDS
        and stripped[0].isupper()
        # What follows a heading starts afresh; a lower-case start means the
        # line above was only the first half of a wrapped sentence.
        and not following.strip()[0].islower()
        # ... and it is a sentence, a list item or a table row. If it is just
        # another short unpunctuated line, both are entries of a list.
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


def _rejoin_wrapped_lines(text: str) -> str:
    """
    Merge line breaks that are just a mid-sentence word-wrap rather than a
    real paragraph break. Blank lines (paragraph separators), probable
    headings, table rows and list items are left on their own line.
    """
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


def _remove_artifacts(text: str) -> str:
    return _ARTIFACT_CHARS.sub("", text)


def _strip_decorative_lines(text: str) -> str:
    """
    Drop lines that are nothing but a drawn rule (an answer line, a
    separator). An inline blank inside a sentence is left untouched.
    """
    return "\n".join(
        "" if _DECORATIVE_LINE.match(line) else line for line in text.split("\n")
    )


def _normalize_whitespace(text: str) -> str:
    text = _TRAILING_LINE_SPACE.sub("\n", text)
    text = _MULTI_SPACE.sub(" ", text)
    text = _MULTI_NEWLINE.sub("\n\n", text)
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    return text.strip()


def clean_text(raw_text: str) -> str:
    """
    Clean raw OCR text: fix broken line wraps, hyphenation artifacts, and
    excess whitespace, while leaving the actual words/content untouched.

    Parameters
    ----------
    raw_text: the text produced by the OCR service (regions already joined
        in reading order).

    Returns
    -------
    Cleaned text, ready for sentence segmentation.
    """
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
