# Rules for spotting tasks, questions and explanations in worksheet sentences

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

# How far an opening phrase may run before its comma ("For each case, pick ...")
_OPENING_PHRASE_MAX_WORDS = 6

# Phrases that mark an instruction even mid-sentence ("In your own words, explain")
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

# Words that chain a further instruction ("Then give ...")
_CONTINUATION_STARTERS = {
    "then", "next", "also", "finally", "afterwards", "now", "lastly",
    "first", "firstly", "second", "secondly", "third", "thirdly",
}

# Openers that add detail to the previous instruction ("Your answer should ...")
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

# Words that point back at the previous sentence ("This process ...")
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

# A sentence starter left for the student to finish ("Our method will be...")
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


# Lowercase words of a sentence, without punctuation
def _words(sentence: str) -> List[str]:
    return [w.strip(string.punctuation).lower() for w in sentence.split() if w.strip(string.punctuation)]


# --- Task / question detection ----------------------------------------------

# True for item markers like "1.", "(a)", "Q3:"
def starts_enumerated_item(sentence: str) -> bool:
    return bool(_ENUMERATION_RE.match(sentence))


# Sentence without its item marker
def _strip_enumeration(sentence: str) -> str:
    return _ENUMERATION_RE.sub("", sentence, count=1)


# True when the sentence starts with a command verb
def starts_with_instruction_verb(sentence: str) -> bool:
    stripped = _strip_enumeration(sentence)
    words = _words(stripped)
    if not words:
        return False
    index = 0
    if words[index] in _CONTINUATION_STARTERS:
        index += 1
    if index < len(words) and words[index] in _INSTRUCTION_VERBS:
        return True

    # The command may follow a short opening phrase
    opening, comma, rest = stripped.partition(",")
    if comma and len(opening.split()) <= _OPENING_PHRASE_MAX_WORDS:
        after = _words(rest)
        return bool(after) and after[0] in _INSTRUCTION_VERBS
    return False


# True for a direct question
def is_question(sentence: str) -> bool:
    text = sentence.strip()
    if text.endswith("?"):
        return True
    words = _words(_strip_enumeration(text))
    return bool(words) and words[0] in _QUESTION_WORDS and len(words) <= 15


# True for an unfinished sentence starter the student must complete
def is_sentence_stem(sentence: str) -> bool:
    return bool(_STEM_END_RE.search(sentence)) and len(sentence.split()) <= _STEM_MAX_WORDS


# True when a sentence on its own is an instruction or question
def is_task_sentence(sentence: str) -> bool:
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


# True when a sentence continues an instruction already started
def is_task_continuation(sentence: str) -> bool:
    words = _words(sentence)
    if words and words[0] in _CONTINUATION_STARTERS:
        return True
    lowered = sentence.strip().lower()
    return any(lowered.startswith(phrase) for phrase in _CONTINUATION_PHRASES)


# Mark which sentences are tasks, using the sentences around them
def detect_task_flags(
    sentences: Sequence[str],
    paragraphs: Optional[Sequence[int]] = None,
) -> List[bool]:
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

# True when a sentence opens by pointing back ("This process ...")
def continues_previous_topic(sentence: str) -> bool:
    words = _words(sentence)
    return bool(words) and words[0] in _ANAPHORIC_STARTERS


# Meaningful words of a sentence (no stopwords)
def content_words(sentence: str) -> set:
    return {w for w in _words(sentence) if w not in _STOPWORDS and len(w) > 2}


# True when two sentences share enough meaningful words
def shares_subject(first: str, second: str) -> bool:
    a = content_words(first)
    b = content_words(second)
    if not a or not b:
        return False
    overlap = a & b
    if len(overlap) >= 2:
        return True
    return bool(overlap) and len(overlap) / min(len(a), len(b)) >= 0.25


# The term a passage names ("... is called evaporation" -> "Evaporation")
def naming_phrase(text: str) -> Optional[str]:
    match = _NAMING_RE.search(text)
    if not match:
        return None
    term = match.group(1).strip().strip(string.punctuation).strip()
    if not term:
        return None
    # Keep the term to a couple of words
    words = term.split()
    if len(words) > 3:
        return None
    return words[0][:1].upper() + " ".join(words)[1:]


# --- Chunk typing -------------------------------------------------------------

# Label a chunk: task, question, definition, example or concept
def classify_chunk_type(sentences: Sequence[str], is_task: bool) -> str:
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

    # A definition chunk is the definition itself, not a longer explanation
    if len(texts) <= 2 and _DEFINITION_LEAD_RE.match(first):
        return "definition"

    return "concept"
