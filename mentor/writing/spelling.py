"""Fast local spelling suggestions for academic paragraphs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from spellchecker import SpellChecker

from mentor.writing.sentences import split_sentences


@dataclass(frozen=True)
class SpellingIssue:
    start: int
    end: int
    word: str
    candidates: tuple[str, ...]


@lru_cache(maxsize=1)
def _checker() -> SpellChecker:
    return SpellChecker(language="en")


@lru_cache(maxsize=1)
def _long_word_checker() -> SpellChecker:
    return SpellChecker(language="en", distance=1)


@lru_cache(maxsize=1)
def _academic_words() -> frozenset[str]:
    path = Path(__file__).resolve().parents[2] / "data/spelling/academic_words.txt"
    return frozenset(
        line.strip().lower() for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


@lru_cache(maxsize=2048)
def _suggestions(word: str) -> tuple[str, ...]:
    checker = _checker()
    small = _long_word_checker() if len(word) > 10 else checker
    candidates = small.candidates(word) or set()
    correction = small.correction(word)
    ordered = ([correction] if correction in candidates else []) + sorted(candidates - {correction})
    values = tuple(ordered[:3])
    if word.istitle():
        values = tuple(value.title() for value in values)
    return values


_WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*", re.UNICODE)
_URL_EMAIL = re.compile(r"(?:https?://|www\.)\S+|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", re.I)
_CITATION = re.compile(r"\([^)]*\b\d{4}[a-z]?\)|\[\d+(?:\s*[,–-]\s*\d+)*\]")
_BRITISH = (("isation", "ization"), ("ise", "ize"), ("ised", "ized"), ("ises", "izes"),
            ("ising", "izing"), ("yse", "yze"), ("ysed", "yzed"), ("ysing", "yzing"),
            ("ours", "ors"), ("our", "or"), ("tres", "ters"), ("tre", "ter"),
            ("ogue", "og"), ("lled", "led"), ("lling", "ling"), ("ence", "ense"))
_PREFIXES = ("pre", "non", "re", "co", "multi", "inter", "cross", "sub", "over", "under",
             "post", "anti", "meta", "micro", "macro", "semi")
_CONTRACTIONS = {"don't", "doesn't", "didn't", "isn't", "aren't", "wasn't", "weren't", "haven't",
                 "hasn't", "hadn't", "won't", "wouldn't", "can't", "couldn't", "shouldn't",
                 "mustn't", "it's", "that's", "there's", "they're", "we're", "you're", "i'm",
                 "we've", "they've", "you've", "i've", "i'll", "we'll", "they'll", "you'll"}


def _accepted(word: str, known: set[str], academic: frozenset[str]) -> bool:
    if word in known or word in academic:
        return True
    for ending, replacement in _BRITISH:
        if word.endswith(ending) and word[:-len(ending)] + replacement in known:
            return True
    return any(word.startswith(prefix) and word[len(prefix):] in known for prefix in _PREFIXES)


def find_spelling_issues(
    text: str, *, ignore_words: frozenset[str] = frozenset(), limit: int
) -> list[SpellingIssue]:
    """Find likely misspellings, skipping names, citations, and quoted material."""
    if limit <= 0:
        return []
    checker = _checker()
    known = checker.word_frequency.dictionary
    academic = _academic_words()
    ignored_spans = [match.span() for pattern in (_URL_EMAIL, _CITATION) for match in pattern.finditer(text)]
    normalized_ignores = {value.lower().replace("’", "'") for value in ignore_words}
    for match in re.finditer(r'"[^"]*"|“[^”]*”', text, re.DOTALL):
        ignored_spans.append(match.span())
    sentence_starts = [sentence.start for sentence in split_sentences(text)]
    result: list[SpellingIssue] = []
    for match in _WORD.finditer(text):
        raw = match.group()
        word = raw.lower().replace("’", "'")
        if any(match.start() < end and match.end() > start for start, end in ignored_spans):
            continue
        if len(re.findall(r"[^\W\d_]", raw)) < 3 or any(char.isdigit() for char in raw):
            continue
        if word in _CONTRACTIONS:
            continue
        if word.endswith("'s") and (
            word[:-2] in normalized_ignores or _accepted(word[:-2], known, academic)
        ):
            continue
        if raw.isupper() and len(raw) >= 2:
            continue
        if any(char.isupper() for char in raw[1:]):
            continue
        if raw[0].isupper():
            sentence_start = max((start for start in sentence_starts if start <= match.start()), default=0)
            if text[sentence_start:match.start()].strip():
                continue
        if word in normalized_ignores:
            continue
        if "-" in word:
            for part_match in re.finditer(r"[^-]+", raw):
                part = part_match.group()
                part_key = part.lower().replace("’", "'")
                if (len(re.findall(r"[^\W\d_]", part)) < 3 or part_key in normalized_ignores
                        or _accepted(part_key, known, academic)):
                    continue
                candidates = _suggestions(part_key)
                if part.istitle():
                    candidates = tuple(candidate.title() for candidate in candidates)
                result.append(SpellingIssue(
                    match.start() + part_match.start(), match.start() + part_match.end(), part, candidates
                ))
                if len(result) >= limit:
                    break
        elif not _accepted(word, known, academic):
            candidates = _suggestions(word)
            if raw.istitle():
                candidates = tuple(candidate.title() for candidate in candidates)
            result.append(SpellingIssue(match.start(), match.end(), raw, candidates))
        if len(result) >= limit:
            break
    return result


