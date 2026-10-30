"""Validated, immutable content banks used by the Writing Gym."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TypeVar


class BankError(ValueError):
    """A bank file is missing or does not match its documented schema."""


@dataclass(frozen=True)
class DrillSentence:
    id: str
    text: str
    skill: str
    difficulty: int
    example: str


@dataclass(frozen=True)
class Upgrade:
    id: str
    informal: str
    academic: tuple[str, ...]
    collocation: str
    example: str
    vi: str


@dataclass(frozen=True)
class GapFill:
    id: str
    sentence: str
    options: tuple[str, ...]
    answer: int
    focus: str
    why: str
    why_vi: str


@dataclass(frozen=True)
class Phrase:
    id: str
    section: str
    phrase: str
    use: str
    use_vi: str


@dataclass(frozen=True)
class NawlWord:
    word: str
    definition: str
    pos: str


@dataclass(frozen=True)
class Banks:
    sentences: tuple[DrillSentence, ...]
    upgrades: tuple[Upgrade, ...]
    gapfill: tuple[GapFill, ...]
    phrases: tuple[Phrase, ...]
    nawl: tuple[NawlWord, ...]


SKILLS = (
    "contractions", "vague_words", "phrasal_verbs", "hedging", "nominalisation", "overclaiming",
    "informal_connectors",
)
SECTIONS = ("hedging", "signposting", "gap", "methods", "results", "limitations", "conclusions")
FOCUSES = ("register", "precision", "collocation")
T = TypeVar("T")


def _read_items(path: Path) -> list[dict[str, object]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BankError(f"Could not read {path.name}: invalid or missing JSON") from exc
    if (
        not isinstance(payload, dict)
        or payload.get("version") != 1
        or not isinstance(payload.get("items"), list)
    ):
        raise BankError(f"{path.name} must contain version 1 and an items list")
    if any(not isinstance(item, dict) for item in payload["items"]):
        raise BankError(f"{path.name} items must be objects")
    return payload["items"]


def _string(item: dict[str, object], name: str) -> str:
    value = item.get(name)
    if not isinstance(value, str) or not value.strip():
        raise BankError(f"Item field {name!r} must be a non-empty string")
    return value.strip()


def _unique(items: list[dict[str, object]], prefix: str) -> None:
    ids = [_string(item, "id") for item in items]
    if len(ids) != len(set(ids)) or any(
        not re.fullmatch(rf"{re.escape(prefix)}\d{{3}}", value) for value in ids
    ):
        raise BankError(f"Item ids must be unique and start with {prefix!r}")


def _load_sentences(path: Path) -> tuple[DrillSentence, ...]:
    items = _read_items(path)
    _unique(items, "s")
    result = []
    for item in items:
        skill, difficulty = _string(item, "skill"), item.get("difficulty")
        if skill not in SKILLS or isinstance(difficulty, bool) or difficulty not in (1, 2, 3):
            raise BankError("Sentence skill or difficulty is invalid")
        result.append(DrillSentence(_string(item, "id"), _string(item, "text"), skill, difficulty,
                                    _string(item, "example")))
    if any(sum(row.skill == skill for row in result) < 20 for skill in SKILLS):
        raise BankError("Each drill skill needs at least 20 sentences")
    return tuple(result)


def _load_upgrades(path: Path) -> tuple[Upgrade, ...]:
    items = _read_items(path)
    _unique(items, "u")
    result = []
    for item in items:
        academic = item.get("academic")
        if not isinstance(academic, list) or not 1 <= len(academic) <= 3 or any(
            not isinstance(value, str) or not value.strip() for value in academic
        ):
            raise BankError("Upgrade academic field must contain one to three non-empty strings")
        result.append(
            Upgrade(_string(item, "id"), _string(item, "informal"), tuple(x.strip() for x in academic),
                    _string(item, "collocation"), _string(item, "example"), _string(item, "vi"))
        )
    return tuple(result)


def _load_gapfill(path: Path) -> tuple[GapFill, ...]:
    items = _read_items(path)
    _unique(items, "g")
    result = []
    for item in items:
        options, answer, focus = item.get("options"), item.get("answer"), _string(item, "focus")
        sentence = _string(item, "sentence")
        if sentence.count("___") != 1 or not isinstance(options, list) or len(options) != 4:
            raise BankError("Gap-fill items need exactly one blank and four options")
        if (
            any(not isinstance(value, str) or not value.strip() for value in options)
            or len(set(options)) != 4
        ):
            raise BankError("Gap-fill options must be four distinct non-empty strings")
        if (
            isinstance(answer, bool) or not isinstance(answer, int) or answer not in range(4)
            or focus not in FOCUSES
        ):
            raise BankError("Gap-fill answer or focus is invalid")
        if len(_string(item, "why").split()) > 20:
            raise BankError("Gap-fill why note must contain at most 20 words")
        result.append(GapFill(_string(item, "id"), sentence, tuple(options), answer, focus,
                              _string(item, "why"), _string(item, "why_vi")))
    return tuple(result)


def _load_phrases(path: Path) -> tuple[Phrase, ...]:
    items = _read_items(path)
    _unique(items, "p")
    result = []
    for item in items:
        section = _string(item, "section")
        if section not in SECTIONS:
            raise BankError("Phrase section is invalid")
        use = _string(item, "use")
        if len(use.split()) > 12:
            raise BankError("Phrase use note must contain at most 12 words")
        result.append(Phrase(_string(item, "id"), section, _string(item, "phrase"), use,
                             _string(item, "use_vi")))
    if any(sum(row.section == section for row in result) < 15 for section in SECTIONS):
        raise BankError("Each phrase section needs at least 15 phrases")
    return tuple(result)


def _load_nawl(path: Path) -> tuple[NawlWord, ...]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            rows = csv.DictReader(source)
            expected = ["Meanings", "English Definition", "POS", "J Translation"]
            if rows.fieldnames != expected:
                raise BankError("NAWL CSV has an unexpected header")
            result = []
            for row in rows:
                word = row["Meanings"].strip().lower()
                definition = row["English Definition"].strip()
                pos = row["POS"].strip()
                if not word:
                    continue
                if not definition or pos.lower() == "undefined":
                    continue
                if not pos:
                    raise BankError("NAWL vocabulary contains a word with no part of speech")
                result.append(NawlWord(word, definition, pos))
    except OSError as exc:
        raise BankError("Could not read NAWL vocabulary CSV") from exc
    if not result:
        raise BankError("NAWL vocabulary is empty")
    return tuple(sorted(result, key=lambda row: row.word))


@lru_cache(maxsize=4)
def load_banks(data_dir: Path | str) -> Banks:
    """Load and validate the four authored banks and the supplied NAWL vocabulary."""
    root = Path(data_dir)
    return Banks(_load_sentences(root / "sentences.json"), _load_upgrades(root / "upgrades.json"),
                 _load_gapfill(root / "gapfill.json"), _load_phrases(root / "phrases.json"),
                 _load_nawl(root.parent / "vocab" / "NAWL_12_with_en_definitions.csv"))
