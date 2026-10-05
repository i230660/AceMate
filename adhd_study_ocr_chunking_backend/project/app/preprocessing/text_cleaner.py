"""
Text cleaning for raw OCR output.

The goal here is narrow on purpose: fix the *mechanical* damage OCR causes
(broken line wraps, doubled whitespace, stray hyphenation, weird artifact
characters) without touching the actual educational content or wording.
Nothing in this module is allowed to change what a sentence *means*.
"""

from __future__ import annotations

import re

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
_SENTENCE_END = re.compile(r"[.!?:;)\]\"']\s*$")
_HYPHEN_LINEBREAK = re.compile(r"(\w)-\s*\n\s*(\w)")
_MULTI_SPACE = re.compile(r"[ \t]{2,}")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([.,!?;:])")
_TRAILING_LINE_SPACE = re.compile(r"[ \t]+\n")


def _rejoin_hyphenated_words(text: str) -> str:
    """
    Fix words that OCR split across a line-wrap with a hyphen, e.g.
    "photosynthe-\nsis" -> "photosynthesis".
    """
    return _HYPHEN_LINEBREAK.sub(r"\1\2", text)


_HEADING_MAX_CHARS = 70
_LINKING_PUNCT = tuple(".!?")


def is_probable_heading(line: str) -> bool:
    """
    Heuristic heading detector, per PART 6 of the spec:
    "use line length, capitalization, punctuation, surrounding text".

    A line is treated as a probable heading when it:
      - is short (a heading, not a paragraph),
      - does not end in normal sentence punctuation (. ! ?),
      - is written in a heading-like case: fully uppercase, or every
        significant word capitalized (Title Case).

    This is intentionally simple (no OCR bounding-box/font-size signal is
    guaranteed to be available), but works well for the common worksheet
    pattern of "ALL CAPS TITLE" or "Title Case Heading" on its own line.
    """
    stripped = line.strip()
    if not stripped or len(stripped) > _HEADING_MAX_CHARS:
        return False
    if stripped.endswith(_LINKING_PUNCT):
        return False

    letters = [c for c in stripped if c.isalpha()]
    if not letters:
        return False

    words = stripped.split()
    if len(words) > 10:
        return False

    is_all_caps = stripped.upper() == stripped and any(c.isalpha() for c in stripped)

    significant_words = [w for w in words if w[0].isalpha()]
    is_title_case = bool(significant_words) and all(
        w[0].isupper() for w in significant_words
    )

    return is_all_caps or is_title_case


def _rejoin_wrapped_lines(text: str) -> str:
    """
    Merge line breaks that are just a mid-sentence word-wrap rather than a
    real paragraph break. Blank lines (paragraph separators) and probable
    headings are left on their own line.
    """
    lines = text.split("\n")
    merged: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            merged.append("")  # keep paragraph breaks
            continue

        if is_probable_heading(stripped):
            merged.append(stripped)
            continue

        if merged and merged[-1] != "" and not is_probable_heading(merged[-1]):
            prev = merged[-1]
            prev_ends_sentence = bool(_SENTENCE_END.search(prev))
            if not prev_ends_sentence:
                merged[-1] = f"{prev} {stripped}"
                continue

        merged.append(stripped)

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
    text = _remove_artifacts(text)
    text = _strip_decorative_lines(text)
    text = _rejoin_hyphenated_words(text)
    text = _rejoin_wrapped_lines(text)
    text = _normalize_whitespace(text)
    return text
