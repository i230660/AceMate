# Debug tool: print each stage of the chunking pipeline for a text file

from __future__ import annotations

import sys
from pathlib import Path

# Allow running this file directly from the repo root without installing.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.chunking.chunker import generate_chunks, segment_sentences  # noqa: E402
from app.preprocessing.text_cleaner import clean_text  # noqa: E402

_DEFAULT_SAMPLE = Path(__file__).resolve().parent.parent / "sample_texts" / "water_cycle.txt"


# Print a section divider
def _rule(title: str) -> None:
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


# Read text from a file argument or stdin
def _read_input(argv: list[str]) -> str:
    if len(argv) > 1 and argv[1] == "-":
        return sys.stdin.read()
    path = Path(argv[1]) if len(argv) > 1 else _DEFAULT_SAMPLE
    return path.read_text(encoding="utf-8")


# Run every stage and print what it produced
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
