"""
Semantic chunking of cleaned OCR text into small, focused, ADHD-friendly
study chunks.

The chunker is *hybrid*: embeddings alone cannot see educational structure,
so cosine similarity is only one of several signals. A concept explanation
and the task attached to it are similar enough that a pure-similarity
chunker merges them, while a four-sentence explanation contains enough
sentence-to-sentence variation that the same chunker shreds it. Both are
wrong, so grouping combines:

    1. sentence embeddings           (MiniLM, app/chunking/embeddings.py)
    2. sentence position             (heading starts / paragraph order)
    3. semantic similarity           (adjacent cosine + document average)
    4. linguistic cues               (anaphora, shared subject, naming)
    5. question/task indicators      (app/chunking/structure.py)
    6. paragraph / line boundaries   (preserved through segmentation)

Pipeline:
    cleaned text
        -> sentence segmentation (+ heading and task/question detection)
        -> MiniLM sentence embeddings
        -> adjacent cosine similarity
        -> structure-aware boundary detection
        -> grouping (explanation kept whole; task kept whole; the two
           never merged)
        -> title + type per chunk
"""

from __future__ import annotations

import re
import string
from typing import List, Optional, Sequence, Tuple

import numpy as np

from app.chunking.embeddings import adjacent_similarities, embed_sentences
from app.chunking.structure import (
    classify_chunk_type,
    continues_previous_topic,
    detect_task_flags,
    naming_phrase,
    shares_subject,
    starts_enumerated_item,
)
from app.models.schemas import Chunk, ChunkingResult, Sentence
from app.preprocessing.text_cleaner import is_probable_heading

# --- Sentence segmentation -------------------------------------------------

# Common abbreviations that must NOT be treated as sentence boundaries.
_ABBREVIATIONS = {
    "e.g.", "i.e.", "etc.", "vs.", "fig.", "figs.", "eq.", "eqs.",
    "dr.", "mr.", "mrs.", "ms.", "prof.", "no.", "approx.", "cf.",
}

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])")

# A worksheet item number standing alone ("1.", "(a)", "Q3:"). The full stop
# in "1. Name the green pigment..." is not a sentence ending, so a piece that
# is nothing but such a marker must be glued to the text that follows it.
_ITEM_MARKER_ONLY_RE = re.compile(
    r"^\(?(?:[0-9]{1,2}|[a-h]|(?:q(?:uestion)?|task|exercise)\s*[0-9]{1,2})[.):]?$",
    re.IGNORECASE,
)


def _split_line_into_sentences(line: str) -> List[str]:
    """Split a single line of text into sentences using punctuation cues."""
    line = line.strip()
    if not line:
        return []

    raw_pieces = _SENTENCE_SPLIT_RE.split(line)
    sentences: List[str] = []
    buffer = ""

    for piece in raw_pieces:
        buffer = f"{buffer} {piece}".strip() if buffer else piece
        if _ITEM_MARKER_ONLY_RE.match(buffer):
            # "1." on its own is an item number, not a sentence.
            continue
        last_word = buffer.split()[-1].lower() if buffer.split() else ""
        if last_word in _ABBREVIATIONS:
            # False split caused by an abbreviation; keep accumulating.
            continue
        sentences.append(buffer)
        buffer = ""

    if buffer:
        sentences.append(buffer)

    return [s.strip() for s in sentences if s.strip()]


def segment_sentences(cleaned_text: str) -> List[Sentence]:
    """
    Turn cleaned text into an ordered list of Sentence objects.

    Each sentence carries three structural signals used later by the
    grouping step: whether it is a probable heading, which paragraph of the
    source it came from (a blank line starts a new paragraph), and whether
    it is an instruction/question sentence.
    """
    sentences: List[Sentence] = []
    index = 0
    paragraph = 0
    previous_line_blank = False

    for line in cleaned_text.split("\n"):
        stripped = line.strip()
        if not stripped:
            # A blank line separates paragraphs; note it and move on.
            if not previous_line_blank:
                paragraph += 1
            previous_line_blank = True
            continue
        previous_line_blank = False

        if is_probable_heading(stripped):
            # A heading opens a new section of the document.
            paragraph += 1
            sentences.append(
                Sentence(
                    index=index,
                    text=stripped,
                    is_heading=True,
                    paragraph=paragraph,
                )
            )
            index += 1
            paragraph += 1
            continue

        for piece in _split_line_into_sentences(stripped):
            sentences.append(
                Sentence(index=index, text=piece, paragraph=paragraph)
            )
            index += 1

    # Task/question detection is resolved across the sequence so that a
    # multi-sentence instruction is recognised as one instruction.
    content_positions = [i for i, s in enumerate(sentences) if not s.is_heading]
    if content_positions:
        flags = detect_task_flags(
            [sentences[i].text for i in content_positions],
            [sentences[i].paragraph for i in content_positions],
        )
        for position, flag in zip(content_positions, flags):
            sentences[position].is_task = flag

    return sentences


# --- Boundary detection -----------------------------------------------------

def _word_count(text: str) -> int:
    return len(text.split())


def find_semantic_boundaries(
    similarities: List[float],
    similarity_threshold: float = 0.55,
    relative_drop: float = 0.15,
) -> List[int]:
    """
    Purely similarity-based boundary detection (kept as a standalone,
    reusable signal; `group_sentences` combines it with the structural
    signals rather than trusting it on its own).

    Two complementary signals are combined:
      1. Absolute threshold: a gap is a boundary if the raw cosine
         similarity between the two sentences drops below
         `similarity_threshold`.
      2. Relative drop: a sharp *local* drop relative to the document's own
         typical similarity (more than `relative_drop` below the mean) is
         also treated as a boundary, which adapts to documents that are
         generally more or less "chatty" between sentences.

    Returns a sorted list of gap indices (gap i sits between sentence i and
    sentence i+1).
    """
    if not similarities:
        return []

    if len(similarities) == 1:
        return [0] if similarities[0] < similarity_threshold else []

    mean_similarity = float(np.mean(similarities))
    boundaries = []
    for i, sim in enumerate(similarities):
        below_absolute = sim < similarity_threshold
        below_relative = sim < (mean_similarity - relative_drop)
        if below_absolute or below_relative:
            boundaries.append(i)

    return boundaries


def _is_concept_boundary(
    previous_text: str,
    next_text: str,
    similarity: float,
    mean_similarity: float,
    paragraph_changed: bool,
    similarity_threshold: float,
    relative_drop: float,
    strong_dissimilarity: float,
) -> bool:
    """
    Decide whether two adjacent *explanatory* sentences belong to different
    concepts.

    The bias is deliberately towards keeping an explanation whole: a full
    stop is not a reason to split, and a single low similarity score is not
    either. A boundary needs several independent signals to agree, and two
    cues can veto it outright:

      - the next sentence points back at the previous one ("This process
        is known as condensation."), so it cannot stand alone;
      - the two sentences visibly share their subject and are not
        semantically distant.
    """
    if continues_previous_topic(next_text):
        return False

    subject_shared = shares_subject(previous_text, next_text)
    below_absolute = similarity < similarity_threshold
    below_relative = similarity < (mean_similarity - relative_drop)

    if subject_shared and not below_absolute:
        return False

    # Genuinely unrelated neighbours (a photosynthesis sentence followed by
    # a volcano sentence) are decisive on their own: no shared subject and a
    # similarity far below the "merely a different aspect of the same idea"
    # range. This also covers the case of a single sentence gap, where a
    # relative drop cannot be measured against a document average.
    #
    # The default (0.20) is set from measured MiniLM behaviour: unrelated
    # subjects score ~0.14, while two sentences covering different aspects
    # of one explanation ("carbon dioxide enters through stomata" /
    # "water travels up from the roots") score ~0.29-0.32 and must stay
    # together.
    if not subject_shared and similarity < strong_dissimilarity:
        return True

    # A blank line in the source is an authored break, not OCR noise
    # (wrapped lines are rejoined during cleaning and stay in the same
    # paragraph), so a paragraph break between two sentences that do not
    # even share a subject is a boundary on its own.
    if paragraph_changed and not subject_shared:
        return True

    signals = sum(
        [below_absolute, below_relative, paragraph_changed, not subject_shared]
    )
    return signals >= 3


def group_sentences(
    sentences: Sequence[str],
    embeddings: np.ndarray,
    max_words: int = 220,
    max_sentences: int = 8,
    task_flags: Optional[Sequence[bool]] = None,
    paragraph_ids: Optional[Sequence[int]] = None,
    heading_before: Optional[Sequence[Optional[str]]] = None,
    similarity_threshold: float = 0.55,
    relative_drop: float = 0.15,
    strong_dissimilarity: float = 0.20,
) -> List[List[int]]:
    """
    Group content-sentence indices into chunks.

    Structural rules come first:
      - an explanation and a task never share a chunk (type change is
        always a boundary);
      - a heading always starts a new chunk;
      - consecutive task sentences stay together as one instruction unless
        a paragraph break or an item number ("2.", "(b)") marks a genuinely
        new task;
      - consecutive explanatory sentences only split on a real topic shift
        (see `_is_concept_boundary`).

    `max_words` / `max_sentences` are a generous safety valve, not the
    primary driver: semantic coherence takes priority, so a coherent
    explanation is allowed to run past the old ~100-word guideline rather
    than be cut in half.

    Returns a list of groups; each group is a list of indices into
    `sentences`.
    """
    if len(sentences) == 0:
        return []
    if len(sentences) == 1:
        return [[0]]

    tasks = list(task_flags) if task_flags is not None else [False] * len(sentences)
    paragraphs = (
        list(paragraph_ids) if paragraph_ids is not None else [0] * len(sentences)
    )
    headings = (
        list(heading_before) if heading_before is not None else [None] * len(sentences)
    )

    similarities = adjacent_similarities(embeddings)
    mean_similarity = float(np.mean(similarities)) if similarities else 0.0

    groups: List[List[int]] = []
    current: List[int] = [0]
    current_words = _word_count(sentences[0])

    for i in range(1, len(sentences)):
        similarity = similarities[i - 1] if i - 1 < len(similarities) else 0.0
        paragraph_changed = paragraphs[i] != paragraphs[i - 1]

        if tasks[i] != tasks[i - 1]:
            # An explanation and its task are separate meaningful units.
            boundary = True
        elif headings[i]:
            # A heading opens a new section.
            boundary = True
        elif tasks[i]:
            # Inside an instruction: only a new worksheet item breaks it up.
            boundary = paragraph_changed or starts_enumerated_item(sentences[i])
        else:
            boundary = _is_concept_boundary(
                sentences[i - 1],
                sentences[i],
                similarity,
                mean_similarity,
                paragraph_changed,
                similarity_threshold,
                relative_drop,
                strong_dissimilarity,
            )

        # Safety valve: never let a single chunk run away entirely.
        next_words = _word_count(sentences[i])
        exceeds_words = current_words + next_words > max_words
        exceeds_count = len(current) >= max_sentences

        if boundary or exceeds_words or exceeds_count:
            groups.append(current)
            current = [i]
            current_words = next_words
        else:
            current.append(i)
            current_words += next_words

    groups.append(current)
    return groups


# --- Title generation --------------------------------------------------------

_LINKING_VERBS = {
    "is", "are", "was", "were", "refers", "refer", "means", "describes",
    "involves", "includes", "denotes", "represents", "occurs", "consists",
    "defines",
}

_TASK_TITLE_PREFIX = {"task": "Practice", "question": "Question"}


def generate_title(content: str, heading: Optional[str] = None) -> str:
    """
    Produce a short chunk title without using an LLM:
      1. Prefer the term the passage explicitly names ("This process is
         called evaporation." -> "Evaporation"). This is checked before the
         heading because a heading is often document-level ("THE WATER
         CYCLE") while the chunk is about one specific idea within it.
      2. Otherwise, use a detected heading, if one applies to this chunk.
      3. Otherwise, try to isolate the subject of the first sentence by
         cutting it right before its first linking verb
         ("Photosynthesis is..." -> "Photosynthesis").
      4. Otherwise, fall back to the first few meaningful words.
    """
    words = content.split()
    if not words:
        return heading.strip() if heading else "Untitled"

    named = naming_phrase(content)
    if named:
        return named

    if heading:
        return heading.strip()

    for i, word in enumerate(words[1:6], start=1):
        bare = word.lower().strip(string.punctuation)
        if bare in _LINKING_VERBS:
            candidate = " ".join(words[:i]).strip(string.punctuation + " ")
            if candidate:
                return candidate

    fallback_words = words[:6]
    title = " ".join(fallback_words).strip(string.punctuation)
    if len(words) > len(fallback_words):
        title += "..."
    return title


# --- Time estimation ---------------------------------------------------------

# Reading-only chunks (concept/definition/example/question/other) scale with
# a typical silent reading pace. Task chunks also involve writing or working
# something out, not just reading, so they use a slower effective pace plus a
# fixed overhead - both are rough defaults the frontend lets the user edit.
_READING_WORDS_PER_MINUTE = 130
_TASK_WORDS_PER_MINUTE = 90
_TASK_BASE_MINUTES = 2.0


def _estimate_minutes(word_count: int, chunk_type: str) -> float:
    """Default per-chunk time estimate, rounded to the nearest half-minute."""
    if chunk_type == "task":
        minutes = _TASK_BASE_MINUTES + word_count / _TASK_WORDS_PER_MINUTE
    else:
        minutes = word_count / _READING_WORDS_PER_MINUTE
    return max(1.0, round(minutes * 2) / 2)


def _task_title(
    content: str,
    chunk_type: str,
    heading: Optional[str],
    previous_concept_title: Optional[str],
    position: int,
) -> str:
    """
    Title a task by the concept it belongs to ("Practice: Evaporation"), so
    the association between an explanation and its task survives into the
    output. `position` is how many tasks have already followed that same
    concept, so a second task on the same explanation is distinguishable
    ("Practice: Condensation (2)"). Falls back to the instruction's own
    opening words.
    """
    if heading:
        return heading.strip()
    if previous_concept_title:
        prefix = _TASK_TITLE_PREFIX.get(chunk_type, "Practice")
        title = f"{prefix}: {previous_concept_title}"
        return title if position <= 1 else f"{title} ({position})"
    return generate_title(content)


# --- Public entry point ------------------------------------------------------

def generate_chunks(
    cleaned_text: str,
    max_words: int = 220,
    max_sentences: int = 8,
) -> ChunkingResult:
    """
    Full semantic chunking pipeline entry point.

    Parameters
    ----------
    cleaned_text: text already produced by
        app.preprocessing.text_cleaner.clean_text
    max_words: safety-valve cap on words per chunk. Coherence takes
        priority over this number - it exists to stop a runaway chunk, not
        to force an explanation apart.
    max_sentences: safety-valve cap on sentences per chunk.
    """
    if not cleaned_text or not cleaned_text.strip():
        return ChunkingResult(source_text="", chunks=[])

    all_sentences = segment_sentences(cleaned_text)

    # Separate content sentences from headings, remembering which heading
    # (if any) immediately precedes each content sentence.
    content_texts: List[str] = []
    content_source_index: List[int] = []  # maps back to Sentence.index
    content_tasks: List[bool] = []
    content_paragraphs: List[int] = []
    heading_before: List[Optional[str]] = []
    pending_heading: Optional[str] = None

    for sentence in all_sentences:
        if sentence.is_heading:
            pending_heading = sentence.text
            continue
        content_texts.append(sentence.text)
        content_source_index.append(sentence.index)
        content_tasks.append(sentence.is_task)
        content_paragraphs.append(sentence.paragraph)
        heading_before.append(pending_heading)
        pending_heading = None  # heading only "attaches" to the next sentence

    if not content_texts:
        return ChunkingResult(source_text=cleaned_text, chunks=[])

    embeddings = embed_sentences(content_texts)
    groups = group_sentences(
        content_texts,
        embeddings,
        max_words=max_words,
        max_sentences=max_sentences,
        task_flags=content_tasks,
        paragraph_ids=content_paragraphs,
        heading_before=heading_before,
    )

    chunks: List[Chunk] = []
    previous_concept_title: Optional[str] = None
    previous_concept_id: Optional[int] = None
    tasks_since_concept = 0

    for chunk_id, group in enumerate(groups, start=1):
        group_texts = [content_texts[i] for i in group]
        content = " ".join(group_texts)

        # A chunk is a task chunk when the sentences it was built from are
        # instruction sentences (grouping guarantees a group is all-task or
        # all-explanation).
        is_task_group = any(content_tasks[i] for i in group)
        chunk_type = classify_chunk_type(group_texts, is_task_group)

        # A heading only titles the chunk if it directly precedes the
        # chunk's first sentence (not some sentence buried inside it).
        heading = heading_before[group[0]]

        if is_task_group:
            tasks_since_concept += 1
            title = _task_title(
                content,
                chunk_type,
                heading,
                previous_concept_title,
                tasks_since_concept,
            )
            # A task can't be understood, let alone completed, before the
            # explanation it practices, so reordering must keep it after
            # that chunk. No preceding explanation (a worksheet that opens
            # straight on a task) means nothing to depend on.
            depends_on = [previous_concept_id] if previous_concept_id is not None else []
        else:
            title = generate_title(content, heading=heading)
            previous_concept_title = title
            previous_concept_id = chunk_id
            tasks_since_concept = 0
            depends_on = []

        chunks.append(
            Chunk(
                id=chunk_id,
                title=title,
                content=content,
                word_count=_word_count(content),
                source_sentences=[content_source_index[i] for i in group],
                type=chunk_type,
                estimated_minutes=_estimate_minutes(_word_count(content), chunk_type),
                depends_on=depends_on,
            )
        )

    return ChunkingResult(source_text=cleaned_text, chunks=chunks)
