"""
Educational-structure detection for worksheet-style study material.

Semantic similarity alone cannot tell the difference between

    "This process is called evaporation."          <- end of an explanation
    "Read the description above and write down..." <- the task about it

Both talk about evaporation, so an embedding model happily rates them as
similar, and a pure cosine-similarity chunker will either glue them together
or split an explanation apart at arbitrary full stops.

This module supplies the *structural* signals the chunker needs on top of
embeddings:

  - `detect_task_flags`   which sentences are instructions/questions,
                          resolved in sequence so that a multi-sentence
                          instruction is recognised as one instruction.
  - `classify_chunk_type` what kind of unit a finished chunk is
                          (concept / task / question / definition /
                          example / other).
  - linguistic-cue helpers (`continues_previous_topic`, `shares_subject`,
                            `starts_enumerated_item`, `naming_phrase`)
                          used by the chunker's boundary logic.

Everything here is deliberately rule-based: no LLM API is used anywhere in
this pipeline, and these heuristics stay fast and fully offline.
"""

from __future__ import annotations

import re
import string
from typing import List, Optional, Sequence

# --- Instruction / question vocabulary --------------------------------------

# Verbs that, in the imperative, open a task on a worksheet.
_INSTRUCTION_VERBS = {
    "add", "analyse", "analyze", "answer", "apply", "arrange", "build",
    "calculate", "change", "check", "choose", "circle", "classify",
    "compare", "complete", "compute", "convert", "copy", "correct",
    "create", "debug", "declare", "define", "delete", "derive", "describe",
    "decide", "design", "determine", "diagnose", "discuss", "draft", "draw",
    "edit", "estimate", "evaluate", "expand", "explain", "factor", "fill",
    "find", "format", "give", "identify", "imagine", "implement", "improve", "insert",
    "justify", "label", "list", "look", "make", "match", "measure",
    "mention", "mitigate", "modify", "name", "outline", "pick", "plot",
    "predict", "print", "propose", "prove", "provide", "read", "recommend",
    "record", "remove", "rename", "replace", "rephrase", "revise", "reword",
    "rewrite", "run", "select", "set", "show", "simplify", "sketch",
    "solve", "sort", "state", "suggest", "summarise", "summarize", "test",
    "tick", "trace", "translate", "underline", "use", "verify", "work",
    "write",
    # maths and science
    "balance", "differentiate", "divide", "factorise", "factorize", "graph",
    "integrate", "multiply", "rearrange", "round", "substitute", "subtract",
}

# How far into a sentence an opening phrase may run before its comma
# ("For each case, pick ...", "Using the table above, decide ...").
_OPENING_PHRASE_MAX_WORDS = 6

# Multi-word cues that mark a sentence as an instruction even when it does
# not *start* with an imperative ("In your own words, explain ...").
_TASK_PHRASES = (
    "in your own words",
    "give an example",
    "give one example",
    "write down",
    "fill in the blank",
    "fill in the gaps",
    "complete the following",
    "explain your answer",
    "explain why",
    "your answer should",
    "your response should",
    "in the space below",
    "in one or two sentences",
    "using the correct term",
    "based on the passage",
    "read the passage",
    "read the description",
    "true or false",
)

# Adverbs that chain a further instruction onto the previous one
# ("Then give one example ...").
_CONTINUATION_STARTERS = {
    "then", "next", "also", "finally", "afterwards", "now", "lastly",
    "first", "firstly", "second", "secondly", "third", "thirdly",
}

# Openers of a sentence that qualifies an instruction already given
# ("Your answer should mention ...").
_CONTINUATION_PHRASES = (
    "your answer",
    "your response",
    "make sure",
    "be sure",
    "you should",
    "you must",
    "you may",
    "remember to",
)

_QUESTION_WORDS = {"what", "why", "how", "which", "who", "whose", "whom"}

# Pronouns/determiners that point back at the previous sentence, so the two
# sentences belong to the same explanation ("This process is known as ...").
_ANAPHORIC_STARTERS = {
    "this", "these", "those", "that", "it", "they", "them", "their",
    "its", "such", "he", "she", "his", "her",
}

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "become", "becomes", "been",
    "but", "by", "can", "do", "does", "for", "from", "gets", "has", "have",
    "in", "into", "is", "it", "its", "of", "on", "or", "some", "that", "the",
    "their", "them", "then", "there", "these", "they", "this", "those", "to",
    "up", "usually", "was", "were", "when", "where", "which", "while", "will",
    "with", "you", "your",
}

# Fill-in-the-blank runs ("it is called __________.").
_BLANK_RE = re.compile(r"_{2,}")

# A sentence starter left for the student to finish ("Our primary method
# will be...").
_STEM_END_RE = re.compile(r"(?:\u2026|\.{3})\s*$")
_STEM_MAX_WORDS = 12

# "1.", "2)", "(a)", "Q3:", "Question 4", "Task 2" ...
_ENUMERATION_RE = re.compile(
    r"^\s*\(?(?:[0-9]{1,2}|[a-h]|(?:q(?:uestion)?|task|exercise)\s*[0-9]{1,2})[.):]\s+",
    re.IGNORECASE,
)

# "... is called evaporation", "... is known as condensation"
_NAMING_RE = re.compile(
    r"\b(?:is|are|was|were)\s+(?:called|known as|termed|referred to as)\s+"
    r"([A-Za-z][A-Za-z\s\-]{0,40})",
    re.IGNORECASE,
)

# A sentence that *leads* with a definition ("Evaporation is the process ...").
_DEFINITION_LEAD_RE = re.compile(
    r"^\s*[A-Z][A-Za-z\s\-']{0,60}?\s+"
    r"(?:is|are)\s+(?:the\s+|a\s+|an\s+)?"
    r"(?:process|change|term|name|way|type|form|state|method|word)\b"
    r"|^\s*[A-Z][A-Za-z\s\-']{0,60}?\s+"
    r"(?:refers to|means|is defined as|is known as|is called)\b",
)

_EXAMPLE_LEAD_CUES = (
    "for example", "for instance", "an example of", "examples include",
)


def _words(sentence: str) -> List[str]:
    """Lowercased, punctuation-stripped words of a sentence."""
    return [w.strip(string.punctuation).lower() for w in sentence.split() if w.strip(string.punctuation)]


# --- Task / question detection ----------------------------------------------

def starts_enumerated_item(sentence: str) -> bool:
    """True for "1.", "(a)", "Q3:" style worksheet item markers."""
    return bool(_ENUMERATION_RE.match(sentence))


def _strip_enumeration(sentence: str) -> str:
    return _ENUMERATION_RE.sub("", sentence, count=1)


def starts_with_instruction_verb(sentence: str) -> bool:
    """
    True when the sentence opens in the imperative ("Explain why ...",
    "Then give one example ..."), skipping any leading item number and
    chaining adverb.
    """
    stripped = _strip_enumeration(sentence)
    words = _words(stripped)
    if not words:
        return False
    index = 0
    if words[index] in _CONTINUATION_STARTERS:
        index += 1
    if index < len(words) and words[index] in _INSTRUCTION_VERBS:
        return True

    # The imperative may sit behind a short opening phrase:
    # "For each case, pick the best method."
    opening, comma, rest = stripped.partition(",")
    if comma and len(opening.split()) <= _OPENING_PHRASE_MAX_WORDS:
        after = _words(rest)
        return bool(after) and after[0] in _INSTRUCTION_VERBS
    return False


def is_question(sentence: str) -> bool:
    """
    True for a direct question. A trailing "?" is decisive; a leading
    question word only counts for a short sentence, so that declaratives
    which merely begin with such a word ("What happens next depends on
    the temperature of the surrounding air ...") are not misread.
    """
    text = sentence.strip()
    if text.endswith("?"):
        return True
    words = _words(_strip_enumeration(text))
    return bool(words) and words[0] in _QUESTION_WORDS and len(words) <= 15


def is_sentence_stem(sentence: str) -> bool:
    """
    True for a short sentence starter that trails off ("We need evidence
    about..."). Like a blank, it is a prompt to complete, so it is a task.
    """
    return bool(_STEM_END_RE.search(sentence)) and len(sentence.split()) <= _STEM_MAX_WORDS


def is_task_sentence(sentence: str) -> bool:
    """True when a sentence, read on its own, is an instruction or question."""
    if is_question(sentence):
        return True
    if is_sentence_stem(sentence):
        return True
    if starts_with_instruction_verb(sentence):
        return True
    lowered = sentence.lower()
    if any(phrase in lowered for phrase in _TASK_PHRASES):
        return True
    if _BLANK_RE.search(sentence):
        return True
    return False


def is_task_continuation(sentence: str) -> bool:
    """
    True when a sentence extends an instruction that has already begun -
    "Then give one example ...", "Your answer should mention ...". Such a
    sentence is only a task *in context*, which is why it is resolved by
    `detect_task_flags` rather than by `is_task_sentence`.
    """
    words = _words(sentence)
    if words and words[0] in _CONTINUATION_STARTERS:
        return True
    lowered = sentence.strip().lower()
    return any(lowered.startswith(phrase) for phrase in _CONTINUATION_PHRASES)


def detect_task_flags(
    sentences: Sequence[str],
    paragraphs: Optional[Sequence[int]] = None,
) -> List[bool]:
    """
    Decide, for a sequence of sentences, which ones are instruction/question
    sentences.

    Sentences are *not* classified independently: a sentence that only
    qualifies or chains onto the previous instruction is pulled into the
    task as well, provided it sits in the same paragraph. That is what keeps

        "Read the description above and write down the name of the process..."
        "Then give one example of where this process happens in nature."

    recognised as a single instruction rather than two unrelated fragments.

    Whatever follows a sentence starter in its own paragraph is its
    completion (a worked answer), so it stays with the starter too.
    """
    flags: List[bool] = []
    completing_stem = False
    for i, sentence in enumerate(sentences):
        same_paragraph = (
            paragraphs is None
            or (i > 0 and paragraphs[i] == paragraphs[i - 1])
        )
        completing_stem = (
            is_sentence_stem(sentence)
            or (completing_stem and i > 0 and paragraphs is not None and same_paragraph)
        )

        if is_task_sentence(sentence) or completing_stem:
            flags.append(True)
            continue

        if i > 0 and flags[i - 1] and same_paragraph and is_task_continuation(sentence):
            flags.append(True)
            continue

        flags.append(False)

    return flags


# --- Topic-continuity cues ---------------------------------------------------

def continues_previous_topic(sentence: str) -> bool:
    """
    True when a sentence opens with a back-reference ("This process...",
    "These droplets...") and therefore cannot be separated from the sentence
    before it without losing its subject.
    """
    words = _words(sentence)
    return bool(words) and words[0] in _ANAPHORIC_STARTERS


def content_words(sentence: str) -> set:
    """Meaningful (non-stopword) words of a sentence, for topic comparison."""
    return {w for w in _words(sentence) if w not in _STOPWORDS and len(w) > 2}


def shares_subject(first: str, second: str) -> bool:
    """
    True when two sentences visibly talk about the same thing, measured by
    overlapping content words. Complements the embedding similarity: it
    catches literal topic continuity ("water vapor" -> "water vapor") that
    a low cosine score might otherwise split.
    """
    a = content_words(first)
    b = content_words(second)
    if not a or not b:
        return False
    overlap = a & b
    if len(overlap) >= 2:
        return True
    return bool(overlap) and len(overlap) / min(len(a), len(b)) >= 0.25


def naming_phrase(text: str) -> Optional[str]:
    """
    Extract the term a passage names ("This process is called evaporation."
    -> "Evaporation"), used to title concept chunks.
    """
    match = _NAMING_RE.search(text)
    if not match:
        return None
    term = match.group(1).strip().strip(string.punctuation).strip()
    if not term:
        return None
    # Keep it to a couple of words: "called evaporation" not
    # "called evaporation and it happens all over the world".
    words = term.split()
    if len(words) > 3:
        return None
    return words[0][:1].upper() + " ".join(words)[1:]


# --- Chunk typing -------------------------------------------------------------

def classify_chunk_type(sentences: Sequence[str], is_task: bool) -> str:
    """
    Label a finished chunk as one of:
      "task"       an instruction to carry out
      "question"   a direct question
      "definition" a passage that leads with a definition of a term
      "example"    a passage that leads with a worked example
      "concept"    an explanation
      "other"      anything with no usable text
    """
    texts = [s for s in sentences if s and s.strip()]
    if not texts:
        return "other"

    joined = " ".join(texts)
    if not any(c.isalpha() for c in joined):
        return "other"

    if is_task:
        has_instruction = any(
            starts_with_instruction_verb(s)
            or any(phrase in s.lower() for phrase in _TASK_PHRASES)
            or _BLANK_RE.search(s)
            or is_sentence_stem(s)
            for s in texts
        )
        if not has_instruction and any(is_question(s) for s in texts):
            return "question"
        return "task"

    first = texts[0].strip()
    lowered_first = first.lower()

    if any(lowered_first.startswith(cue) for cue in _EXAMPLE_LEAD_CUES):
        return "example"

    # A definition is a chunk that *is* the definition, not a multi-sentence
    # explanation that happens to name its term in the last line.
    if len(texts) <= 2 and _DEFINITION_LEAD_RE.match(first):
        return "definition"

    return "concept"
