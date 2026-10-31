"""Local topic and gap statement checks used by stage 1."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Issue:
    kind: str
    message_key: str
    hint_key: str


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE)


def _has_term(text: str, term: str) -> bool:
    """Match a whole Unicode word or phrase, not a substring."""
    phrase = " ".join(term.casefold().split())
    if not phrase:
        return False
    return (
        re.search(r"(?<!\w)" + re.escape(phrase).replace(r"\ ", r"\s+") + r"(?!\w)", text.casefold())
        is not None
    )


def check_topic(text: str, slots: dict[str, str]) -> list[Issue]:
    """Check focus, population, context, scope, and length without a model."""
    value = " ".join(text.split())
    if not value:
        return []
    words = _words(value)
    issues = []
    stop = {"the", "and", "for", "among", "with", "from", "của", "trong", "với", "những", "các", "cho", "một"}
    for name in ("population", "context"):
        slot_words = [w for w in _words(slots.get(name, "")) if len(w) >= 3 and w not in stop]
        if not slot_words or not any(_has_term(value, w) for w in slot_words):
            issues.append(Issue(f"missing_{name}", f"topic.{name}_missing", f"topic.{name}_hint"))
    parts = re.split(r",|;|&|\band\b|\bvà\b|\bcùng\b", value, flags=re.I)
    if len([part for part in parts if part.strip()]) > 3:
        issues.append(Issue("too_many_concepts", "topic.too_many", "topic.too_many_hint"))
    vague = (
        "things",
        "issues",
        "aspects",
        "factors",
        "various",
        "stuff",
        "everything",
        "nowadays",
        "problems",
        "vấn đề",
        "một số",
        "các yếu tố",
        "nhiều mặt",
        "hiện nay",
        "v.v.",
    )
    if len(words) < 6 or any(_has_term(value, term) for term in vague):
        issues.append(Issue("too_vague", "topic.vague", "topic.vague_hint"))
    if len(words) > 30:
        issues.append(Issue("too_long", "topic.long", "topic.long_hint"))
    return issues


def build_gap_statement(slots: dict[str, str]) -> str:
    """Build an editable English gap statement from student-provided slots."""
    return (
        f"Although {slots.get('known', '').strip()}, little is known about "
        f"{slots.get('unknown', '').strip()} in {slots.get('context', '').strip()}; "
        f"this matters because {slots.get('why', '').strip()}."
    )


def check_gap_statement(text: str, slots: dict[str, str]) -> list[Issue]:
    """Check the four template slots and the statement's contrast and length."""
    if not text.strip():
        return []
    issues = []
    for key in ("known", "unknown", "context", "why"):
        if len(_words(slots.get(key, ""))) < 3:
            issues.append(Issue(f"missing_{key}", "topic.gap_slot_missing", "topic.gap_slot_hint"))
    if " ".join(slots.get("known", "").casefold().split()) == " ".join(
        slots.get("unknown", "").casefold().split()
    ):
        issues.append(Issue("same_known_unknown", "topic.gap_same", "topic.gap_same_hint"))
    if len(_words(text)) > 60:
        issues.append(Issue("too_long", "topic.gap_long", "topic.gap_long_hint"))
    if not re.search(r"\b(although|however|but|yet|while|despite|mặc dù|tuy nhiên|nhưng)\b", text, re.I):
        issues.append(Issue("no_contrast", "topic.gap_contrast", "topic.gap_contrast_hint"))
    return issues
