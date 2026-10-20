# Splits cleaned text into small study chunks using sentence embeddings plus structure rules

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
from app.chunking.brief import brief_chunks
from app.chunking.roles import Generate as RoleGenerate
from app.chunking.roles import decide
from app.chunking.worksheet import (
    Draft,
    assign_minutes,
    attach_lead_ins,
    join_colon_lists,
    merge_fragments,
    merge_intros,
    split_blocks,
    table_drafts,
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

# A bare item number ("1.", "(a)") is glued to the text after it
_ITEM_MARKER_ONLY_RE = re.compile(
    r"^\(?(?:[0-9]{1,2}|[a-h]|(?:q(?:uestion)?|task|exercise)\s*[0-9]{1,2})[.):]?$",
    re.IGNORECASE,
)


# A line that opens with a short label ("Rewrite: ...", "What's wrong: ...").
_LABELLED_LINE_RE = re.compile(r"^[A-Z][^.:!?]{0,30}:\s+\S")


# Split one line into sentences on punctuation
def _split_line_into_sentences(line: str) -> List[str]:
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


# Turn cleaned text into Sentence objects with heading, paragraph and line info
def segment_sentences(cleaned_text: str) -> List[Sentence]:
    sentences: List[Sentence] = []
    index = 0
    paragraph = 0
    previous_line_blank = False

    for line_number, line in enumerate(cleaned_text.split("\n")):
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
                    line=line_number,
                )
            )
            index += 1
            paragraph += 1
            continue

        for piece in _split_line_into_sentences(stripped):
            sentences.append(
                Sentence(index=index, text=piece, paragraph=paragraph, line=line_number)
            )
            index += 1

    # Tasks are detected across sentences so a multi-sentence instruction stays one
    content_positions = [i for i, s in enumerate(sentences) if not s.is_heading]
    if content_positions:
        flags = detect_task_flags(
            [sentences[i].text for i in content_positions],
            [sentences[i].paragraph for i in content_positions],
        )
        for position, flag in zip(content_positions, flags):
            sentences[position].is_task = flag

        # A labelled line is either all task or all explanation
        first_on_line: dict = {}
        for position in content_positions:
            sentence = sentences[position]
            first = first_on_line.setdefault(sentence.line, sentence)
            if first is not sentence and _LABELLED_LINE_RE.match(first.text):
                sentence.is_task = first.is_task

    return sentences


# --- Boundary detection -----------------------------------------------------

# Word count of text
def _word_count(text: str) -> int:
    return len(text.split())


# Boundaries where similarity to the next sentence drops sharply
def find_semantic_boundaries(
    similarities: List[float],
    similarity_threshold: float = 0.55,
    relative_drop: float = 0.15,
) -> List[int]:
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


# True when two adjacent explanation sentences start a new concept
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
    if continues_previous_topic(next_text):
        return False

    subject_shared = shares_subject(previous_text, next_text)
    below_absolute = similarity < similarity_threshold
    below_relative = similarity < (mean_similarity - relative_drop)

    if subject_shared and not below_absolute:
        return False

    # Unrelated neighbours with no shared subject are always split
    if not subject_shared and similarity < strong_dissimilarity:
        return True

    # A blank line between unrelated sentences is a real break
    if paragraph_changed and not subject_shared:
        return True

    signals = sum(
        [below_absolute, below_relative, paragraph_changed, not subject_shared]
    )
    return signals >= 3


# Group sentences into chunks using similarity, tasks, paragraphs and size limits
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
    line_ids: Optional[Sequence[int]] = None,
) -> List[List[int]]:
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
            # Keep an explanation and its task apart, unless written on the same line
            same_line = line_ids is not None and line_ids[i] == line_ids[i - 1]
            scenario_then_task = tasks[i] and same_line
            task_then_material = (
                not tasks[i]
                and line_ids is not None
                and not same_line
                and not paragraph_changed
                and bool(_LABELLED_LINE_RE.match(sentences[i]))
            )
            boundary = not (scenario_then_task or task_then_material)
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


# Short title without a model: the named term, the heading, or the first words
def generate_title(content: str, heading: Optional[str] = None) -> str:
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


# Title a task after the concept it practises
def _task_title(
    content: str,
    chunk_type: str,
    heading: Optional[str],
    previous_concept_title: Optional[str],
    position: int,
) -> str:
    if heading:
        return heading.strip()
    if previous_concept_title:
        prefix = _TASK_TITLE_PREFIX.get(chunk_type, "Practice")
        title = f"{prefix}: {previous_concept_title}"
        return title if position <= 1 else f"{title} ({position})"
    return generate_title(content)


# --- Public entry point ------------------------------------------------------

# Rebuild chunk text keeping the source's line breaks
def _join_keeping_lines(sentences: Sequence[Sentence]) -> str:
    text = ""
    for position, sentence in enumerate(sentences):
        if position:
            text += " " if sentence.line == sentences[position - 1].line else "\n"
        text += sentence.text
    return text


# Chunk one run of prose into drafts
def _prose_drafts(
    text: str,
    section: Optional[str],
    index_offset: int,
    max_words: int,
    max_sentences: int,
) -> Tuple[List[Draft], Optional[str], int]:
    all_sentences = segment_sentences(text)

    # Split headings from content, remembering the heading above each sentence
    content: List[Sentence] = []
    heading_before: List[Optional[str]] = []
    sections: List[Optional[str]] = []
    pending_heading: Optional[str] = None

    for sentence in all_sentences:
        if sentence.is_heading:
            pending_heading = sentence.text
            section = sentence.text
            continue
        content.append(sentence)
        heading_before.append(pending_heading)
        sections.append(section)
        pending_heading = None  # heading only "attaches" to the next sentence

    if not content:
        return [], section, len(all_sentences)

    content_texts = [s.text for s in content]
    embeddings = embed_sentences(content_texts)
    groups = group_sentences(
        content_texts,
        embeddings,
        max_words=max_words,
        max_sentences=max_sentences,
        task_flags=[s.is_task for s in content],
        paragraph_ids=[s.paragraph for s in content],
        heading_before=heading_before,
        line_ids=[s.line for s in content],
    )

    drafts: List[Draft] = []
    for group in groups:
        group_texts = [content_texts[i] for i in group]
        # A chunk built from instruction sentences is a task
        is_task_group = any(content[i].is_task for i in group)
        drafts.append(
            Draft(
                content=_join_keeping_lines([content[i] for i in group]),
                type=classify_chunk_type(group_texts, is_task_group),
                is_task=is_task_group,
                # A heading titles a chunk only if it sits right above it
                heading=heading_before[group[0]],
                section=sections[group[0]],
                source_sentences=[index_offset + content[i].index for i in group],
                is_item=starts_enumerated_item(group_texts[0]),
                # index_offset tells apart paragraphs of different prose runs.
                first_paragraph=(index_offset, content[group[0]].paragraph),
                last_paragraph=(index_offset, content[group[-1]].paragraph),
            )
        )
    return drafts, section, len(all_sentences)


# Main entry point: decide brief or worksheet, then chunk it
def generate_chunks(
    cleaned_text: str,
    max_words: int = 220,
    max_sentences: int = 8,
    role_model: Optional[RoleGenerate] = None,
) -> ChunkingResult:
    if not cleaned_text or not cleaned_text.strip():
        return ChunkingResult(source_text="", chunks=[])
    # Worksheet or brief, and each section's role: the model decides if given, else the rules
    decision = decide(cleaned_text, role_model)
    if decision.doc_type == "brief":
        return ChunkingResult(
            source_text=cleaned_text, chunks=brief_chunks(decision.front, decision.sections), doc_type="brief"
        )
    return worksheet_chunks(cleaned_text, max_words, max_sentences)


# Worksheet path: sentence chunking plus the worksheet rules
def worksheet_chunks(cleaned_text: str, max_words: int = 220, max_sentences: int = 8) -> ChunkingResult:
    drafts: List[Draft] = []
    section: Optional[str] = None
    sentences_seen = 0

    for kind, lines in split_blocks(cleaned_text):
        if kind == "table":
            drafts.extend(table_drafts(lines, section))
            continue
        block_drafts, section, used = _prose_drafts(
            "\n".join(lines), section, sentences_seen, max_words, max_sentences
        )
        drafts.extend(block_drafts)
        sentences_seen += used

    drafts = merge_fragments(merge_intros(join_colon_lists(attach_lead_ins(drafts))))
    # Nothing readable (a stray "#", a row of punctuation) is never a chunk.
    drafts = [d for d in drafts if any(c.isalnum() for c in d.text)]
    minutes = assign_minutes(drafts)

    chunks: List[Chunk] = []
    previous_concept_title: Optional[str] = None
    previous_concept_id: Optional[int] = None
    previous_concept_section: Optional[str] = None
    tasks_since_concept = 0

    for chunk_id, (draft, estimated_minutes) in enumerate(zip(drafts, minutes), start=1):
        content = draft.text

        if draft.is_task:
            # A task is only named after an explanation from its own section.
            if draft.section != previous_concept_section:
                previous_concept_title = None
            tasks_since_concept += 1
            title = draft.title or _task_title(
                content,
                draft.type,
                draft.heading,
                previous_concept_title,
                tasks_since_concept,
            )
            # A task depends on the explanation before it, so it can't be moved above it
            depends_on = [previous_concept_id] if previous_concept_id is not None else []
        else:
            title = generate_title(content, heading=draft.heading)
            previous_concept_title = title
            previous_concept_id = chunk_id
            previous_concept_section = draft.section
            tasks_since_concept = 0
            depends_on = []

        chunks.append(
            Chunk(
                id=chunk_id,
                title=title,
                content=content,
                word_count=_word_count(content),
                source_sentences=draft.source_sentences,
                type=draft.type,
                estimated_minutes=estimated_minutes,
                depends_on=depends_on,
                shared_instruction=draft.shared or "",
            )
        )

    return ChunkingResult(source_text=cleaned_text, chunks=chunks)
