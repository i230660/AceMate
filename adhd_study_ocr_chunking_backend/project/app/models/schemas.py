"""
Shared data structures used across the OCR -> preprocessing -> chunking pipeline.

Kept dependency-free (plain dataclasses) so every layer (OCR, preprocessing,
chunking, API) can import from here without pulling in FastAPI or any
ML library.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class TextRegion:
    """
    A single detected text region coming out of OCR.

    `box` is the quadrilateral polygon (list of 4 [x, y] points) in the
    original image's pixel coordinates, in the order PaddleOCR returns them
    (top-left, top-right, bottom-right, bottom-left). It is optional because
    text can also arrive from a source that has no bounding boxes at all
    (e.g. plain pasted text for testing the chunker in isolation).
    """

    text: str
    confidence: float
    box: Optional[List[List[float]]] = None

    @property
    def top_y(self) -> float:
        """Smallest y-coordinate of the box, used for reading-order sorting."""
        if not self.box:
            return 0.0
        return min(point[1] for point in self.box)

    @property
    def left_x(self) -> float:
        """Smallest x-coordinate of the box, used for reading-order sorting."""
        if not self.box:
            return 0.0
        return min(point[0] for point in self.box)

    @property
    def height(self) -> float:
        if not self.box:
            return 0.0
        ys = [point[1] for point in self.box]
        return max(ys) - min(ys)


@dataclass
class OCRResult:
    """Full result of running OCR on one image."""

    regions: List[TextRegion] = field(default_factory=list)
    raw_text: str = ""  # regions joined in reading order, before cleaning


@dataclass
class Sentence:
    """
    A single sentence produced by sentence segmentation.

    `is_task` marks instruction/question sentences (see
    app.chunking.structure), and `paragraph` records which block of the
    source text the sentence came from, so the chunker can use paragraph
    boundaries as a grouping signal. `line` is the source line it sat on,
    so a chunk can keep the worksheet's own line breaks.
    """

    index: int
    text: str
    is_heading: bool = False
    is_task: bool = False
    paragraph: int = 0
    line: int = 0


@dataclass
class Chunk:
    """
    One ADHD-friendly study chunk.

    `type` records what kind of educational unit the chunk is - one of
    "concept", "task", "question", "definition", "example" or "other" -
    so a frontend or quiz module can treat an explanation differently
    from the task attached to it.

    `estimated_minutes` is a default time estimate the frontend shows next
    to the chunk and lets the user override - it is not re-sent to the
    backend, so there is nothing to validate here beyond a sane default.

    `depends_on` lists the ids of chunks that must come before this one.
    Currently this only ever holds the single concept/definition/example
    chunk a task chunk was generated from (see chunker.generate_chunks) -
    a task can't be reordered ahead of the explanation it's testing. An
    empty list means the chunk can be freely reordered.

    `done_when` is the one-line finish condition shown under the task
    ("Done when: you've written one sentence naming the method and why").
    The rule-based chunker cannot write one, so it leaves this empty.

    `summary` is the model's shorter restatement of `content`, shown in its
    place on the step screen. `content` always stays the original text, so
    nothing a summary leaves out is lost. Empty when no model ran.

    `shared_instruction` is the instruction a chunk shares with its sibling
    cases (the line(s) `content` opens with), kept separately so the text
    that belongs to this chunk alone can still be told apart from it.
    """

    id: int
    title: str
    content: str
    word_count: int
    source_sentences: List[int]
    type: str = "concept"
    estimated_minutes: float = 1.0
    depends_on: List[int] = field(default_factory=list)
    done_when: str = ""
    summary: str = ""
    shared_instruction: str = ""
    # Done away from the screen (running a pilot session): no timer.
    external: bool = False
    # Optional reference shown behind a "See example" link: worked examples,
    # samples, templates and explanations that belong to this step.
    example: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "content": self.content,
            "done_when": self.done_when,
            "summary": self.summary,
            "word_count": self.word_count,
            "source_sentences": self.source_sentences,
            "estimated_minutes": self.estimated_minutes,
            "depends_on": self.depends_on,
            "external": self.external,
            "example": self.example,
        }


@dataclass
class ChunkingResult:
    """Final structured output of the whole pipeline."""

    source_text: str
    chunks: List[Chunk]
    doc_type: str = "worksheet"  # or "brief" (see app/chunking/brief.py)

    def to_dict(self) -> dict:
        return {
            "doc_type": self.doc_type,
            "source_text": self.source_text,
            "chunks": [c.to_dict() for c in self.chunks],
        }
