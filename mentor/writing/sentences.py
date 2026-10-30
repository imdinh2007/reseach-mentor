"""Small, local sentence helpers used by the live checker."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Sentence:
    start: int
    end: int
    text: str


_ABBREVIATIONS = {
    "e.g.", "i.e.", "et al.", "etc.", "vs.", "fig.", "eq.", "dr.", "mr.", "ms.",
    "no.", "approx.", "cf.", "al.",
}
_CLOSERS = "\"'”’)]}"


def split_sentences(text: str) -> list[Sentence]:
    """Split at likely sentence ends while retaining exact source offsets."""
    boundaries: list[int] = []
    for match in re.finditer(r"\n\s*\n", text):
        boundaries.append(match.start())
        boundaries.append(match.end())
    protected = set()
    for match in re.finditer(r"\([^()]*\d{4}[a-z]?\)", text, re.IGNORECASE):
        protected.update(range(match.start(), match.end()))
    for index, char in enumerate(text):
        if char not in ".?!" or index in protected:
            continue
        end = index + 1
        while end < len(text) and text[end] in _CLOSERS:
            end += 1
        if end >= len(text) or not text[end].isspace():
            continue
        previous = text[max(0, index - 20):index + 1].lower()
        is_abbreviation = any(
            re.search(rf"(?<![\w.]){re.escape(abbreviation)}$", previous)
            for abbreviation in _ABBREVIATIONS
        )
        if char == "." and (is_abbreviation
                             or re.search(r"\b[a-z]\.$", previous)):
            continue
        next_index = end
        while next_index < len(text) and text[next_index].isspace():
            next_index += 1
        next_char = text[next_index] if next_index < len(text) else ""
        if next_char and (next_char.isupper() or next_char.isdigit()
                          or next_char in _CLOSERS or next_char in "([{\"“"):
            boundaries.append(end)
    boundaries = sorted(set(boundaries))
    result: list[Sentence] = []
    start = 0
    for boundary in boundaries + [len(text)]:
        left, right = start, boundary
        while left < right and text[left].isspace():
            left += 1
        while right > left and text[right - 1].isspace():
            right -= 1
        if right > left:
            result.append(Sentence(left, right, text[left:right]))
        start = boundary
    return result


def sentence_key(scope: str, sentence_text: str) -> str:
    """Hash normalized sentence text within one provider/model scope."""
    normalized = " ".join(sentence_text.split())
    return hashlib.sha256(f"{scope}\0{normalized}".encode()).hexdigest()
