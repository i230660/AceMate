# OFFLINE DATASET GENERATION - NOT PART OF THE SHIPPED SYSTEM. Adds photo/paste-style noise to generated documents

from __future__ import annotations

import random
import re
from typing import Callable, Dict, List, Sequence

_CELL_GAP = re.compile(r"\t| {3,}")
_LIST_MARKER = re.compile(r"^(\s*)\(?(\d{1,2}|[a-z])[.)]\s+", re.IGNORECASE)
_HEADING = re.compile(r"^(?:S\d+|Section \d+|Part \w+)\b.*$|^[A-Z][A-Z \-]{4,}$")

# Character confusions typical of OCR on printed text.
_OCR_SWAPS = [("rn", "m"), ("m", "rn"), ("l", "1"), ("O", "0"), ("0", "O"), ("e", "c"), ("cl", "d"), ("I", "l"), ("S", "5")]


# True for a tab-separated table row
def _is_table_row(line: str) -> bool:
    return len([c for c in _CELL_GAP.split(line.strip()) if c]) >= 2


# Swap look-alike characters and drop the odd full stop
def ocr_errors(text: str, rng: random.Random, rate: float = 0.03) -> str:
    words = re.split(r"(\s+)", text)
    for i, word in enumerate(words):
        if not word.strip() or rng.random() > rate:
            continue
        old, new = rng.choice(_OCR_SWAPS)
        if old in word:
            words[i] = word.replace(old, new, 1)
        elif word.endswith("."):
            words[i] = word[:-1]
    return "".join(words)


# Insert page numbers and course codes between lines
def stray_page_numbers(text: str, rng: random.Random) -> str:
    lines = text.split("\n")
    furniture = ["Page {n}", "- {n} -", "{n}", "{n} | Worksheet", "CS-301 Tutorial {n}"]
    for n in range(1, rng.randint(1, 3) + 1):
        lines.insert(rng.randint(0, len(lines)), rng.choice(furniture).format(n=n))
    return "\n".join(lines)


# Merge two cells in some table rows
def merged_cells(text: str, rng: random.Random, rate: float = 0.4) -> str:
    lines = text.split("\n")
    for i, line in enumerate(lines):
        gaps = list(_CELL_GAP.finditer(line))
        if _is_table_row(line) and gaps and rng.random() < rate:
            gap = rng.choice(gaps)
            lines[i] = line[: gap.start()] + " " + line[gap.end():]
    return "\n".join(lines)


# Restyle some list markers
def inconsistent_bullets(text: str, rng: random.Random, rate: float = 0.5) -> str:
    styles = ["{m})", "({m})", "{m}.", "-", "•"]
    lines = text.split("\n")
    for i, line in enumerate(lines):
        match = _LIST_MARKER.match(line)
        if match and not _is_table_row(line) and rng.random() < rate:
            marker = rng.choice(styles).format(m=match.group(2))
            lines[i] = f"{match.group(1)}{marker} {line[match.end():]}"
    return "\n".join(lines)


# Hard-wrap long lines
def wrapped_lines(text: str, rng: random.Random) -> str:
    width = rng.randint(55, 80)
    out: List[str] = []
    for line in text.split("\n"):
        if _is_table_row(line) or len(line) <= width:
            out.append(line)
            continue
        current = ""
        for word in line.split(" "):
            if current and len(current) + 1 + len(word) > width:
                out.append(current)
                current = word
            else:
                current = f"{current} {word}" if current else word
        out.append(current)
    return "\n".join(out)


# Remove a table header or section heading
def missing_headers(text: str, rng: random.Random) -> str:
    lines = text.split("\n")
    table_headers = [
        i for i in range(len(lines) - 1)
        if _is_table_row(lines[i]) and _is_table_row(lines[i + 1]) and (i == 0 or not _is_table_row(lines[i - 1]))
    ]
    headings = [i for i, line in enumerate(lines) if _HEADING.match(line.strip())]
    candidates = table_headers + headings
    if candidates:
        del lines[rng.choice(candidates)]
    return "\n".join(lines)


NOISE_KINDS: Dict[str, Callable[[str, random.Random], str]] = {
    "ocr_errors": ocr_errors,
    "stray_page_numbers": stray_page_numbers,
    "merged_cells": merged_cells,
    "inconsistent_bullets": inconsistent_bullets,
    "wrapped_lines": wrapped_lines,
    "missing_headers": missing_headers,
}


# Apply the named noise kinds, or one to three at random
def apply_noise(text: str, rng: random.Random, kinds: Sequence[str] = ()) -> tuple[str, List[str]]:
    chosen = list(kinds) or rng.sample(sorted(NOISE_KINDS), k=rng.randint(1, 3))
    for kind in chosen:
        text = NOISE_KINDS[kind](text, rng)
    return text, chosen
