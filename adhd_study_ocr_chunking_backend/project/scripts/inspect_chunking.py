"""
Inspect the chunking pipeline stage by stage on any study text.

Prints, in order:
    1. the raw input text
    2. the detected sentences (heading / task / paragraph flags)
    3. the detected task-question boundaries
    4. the final chunks
    5. the type assigned to each chunk

Usage
-----
    python scripts/inspect_chunking.py                       # water-cycle sample
    python scripts/inspect_chunking.py path/to/worksheet.txt
    type worksheet.txt | python scripts/inspect_chunking.py -

This is a development tool, not part of the API surface: it exists so the
chunker's decisions can be checked on any worksheet, not just the bundled
sample.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running this file directly from the repo root without installing.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.chunking.chunker import generate_chunks, segment_sentences  # noqa: E402
from app.preprocessing.text_cleaner import clean_text  # noqa: E402

_DEFAULT_SAMPLE = Path(__file__).resolve().parent.parent / "sample_texts" / "water_cycle.txt"


def _rule(title: str) -> None:
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def _read_input(argv: list[str]) -> str:
    if len(argv) > 1 and argv[1] == "-":
        return sys.stdin.read()
    path = Path(argv[1]) if len(argv) > 1 else _DEFAULT_SAMPLE
    return path.read_text(encoding="utf-8")


def main(argv: list[str]) -> int:
    raw_text = _read_input(argv)

    _rule("1. RAW INPUT TEXT")
    print(raw_text.strip())

    cleaned = clean_text(raw_text)

    _rule("2. DETECTED SENTENCES")
    sentences = segment_sentences(cleaned)
    for sentence in sentences:
        if sentence.is_heading:
            kind = "HEADING"
        elif sentence.is_task:
            kind = "TASK   "
        else:
            kind = "CONCEPT"
        print(f"[{sentence.index:>2}] p{sentence.paragraph} {kind}  {sentence.text}")

    _rule("3. DETECTED TASK / QUESTION BOUNDARIES")
    content = [s for s in sentences if not s.is_heading]
    if not content:
        print("(no content sentences)")
    else:
        previous = content[0]
        print(f"    start -> {'TASK' if previous.is_task else 'CONCEPT'} block")
        for sentence in content[1:]:
            if sentence.is_task != previous.is_task:
                direction = "CONCEPT -> TASK" if sentence.is_task else "TASK -> CONCEPT"
                print(f"    boundary before sentence [{sentence.index}]  ({direction})")
                print(f"        {sentence.text[:70]}...")
            previous = sentence

    result = generate_chunks(cleaned)

    _rule("4. FINAL CHUNKS")
    for chunk in result.chunks:
        print()
        print(f"--- chunk {chunk.id} " + "-" * 60)
        print(f"  type        : {chunk.type}")
        print(f"  title       : {chunk.title}")
        print(f"  word_count  : {chunk.word_count}")
        print(f"  sentences   : {chunk.source_sentences}")
        print(f"  content     : {chunk.content}")

    _rule("5. CHUNK TYPES")
    for chunk in result.chunks:
        print(f"  {chunk.id:>2}. {chunk.type:<11} {chunk.title}")

    print()
    print(f"{len(result.chunks)} chunks from {len(content)} content sentences.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
