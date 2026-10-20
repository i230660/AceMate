# Plain dataclasses shared by every stage of the pipeline

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# One piece of text found by OCR, with its confidence and optional box
@dataclass
class TextRegion:

    text: str
    confidence: float
    box: Optional[List[List[float]]] = None

    # Top edge of the box, for reading-order sorting
    @property
    def top_y(self) -> float:
        if not self.box:
            return 0.0
        return min(point[1] for point in self.box)

    # Left edge of the box, for reading-order sorting
    @property
    def left_x(self) -> float:
        if not self.box:
            return 0.0
        return min(point[0] for point in self.box)

    # Box height, used to group regions into lines
    @property
    def height(self) -> float:
        if not self.box:
            return 0.0
        ys = [point[1] for point in self.box]
        return max(ys) - min(ys)


# Everything OCR found in one image, plus the joined text
@dataclass
class OCRResult:

    regions: List[TextRegion] = field(default_factory=list)
    raw_text: str = ""  # regions joined in reading order, before cleaning


# One sentence, with whether it is a task and where it came from
@dataclass
class Sentence:

    index: int
    text: str
    is_heading: bool = False
    is_task: bool = False
    paragraph: int = 0
    line: int = 0


# One study step shown to the student
@dataclass
class Chunk:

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
    # Reference shown behind a "See example" link
    example: str = ""

    # Chunk as a JSON-ready dict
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


# Final output of the pipeline: the source text and its chunks
@dataclass
class ChunkingResult:

    source_text: str
    chunks: List[Chunk]
    doc_type: str = "worksheet"  # or "brief" (see app/chunking/brief.py)

    # Result as a JSON-ready dict
    def to_dict(self) -> dict:
        return {
            "doc_type": self.doc_type,
            "source_text": self.source_text,
            "chunks": [c.to_dict() for c in self.chunks],
        }
