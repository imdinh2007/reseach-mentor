"""Fast, intentionally heuristic checks for a selected draft excerpt."""

from __future__ import annotations

import json
import re
from collections import Counter
from functools import cache
from pathlib import Path

from mentor.stages_work.citations import _safe_int
from mentor.stages_work.drafting import count_words
from mentor.writing.sentences import split_sentences

_BE = {"am", "is", "are", "was", "were", "be", "been", "being"}
_IRREGULAR = set(
    "made done known shown written taken given found built led sent seen understood reported "
    "conducted used".split()
)
_EXCLUDE = {"need", "indeed", "bed", "speed", "seed"}
_STOP = set(
    "the a an and or but of to in on for with by from as at is are was were be been being this "
    "that these those it its we they he she i you our their".split()
)
_HEDGES = ["may", "might", "could", "possibly", "perhaps", "suggest", "appear", "likely"]
_BOOSTERS = ["clearly", "definitely", "always", "never", "prove", "undoubtedly", "certainly"]
_FIRST = set("i me my mine we us our ours".split())
_ALLOW_ABBR = set("UK USA US EU UN DNA RNA HIV AIDS COVID-19 SD SE CI OR HR".split())


def _word_boundary_preview(text: str, start: int, end: int, limit: int = 80) -> str:
    """Build a bounded excerpt without showing partial words at either edge."""
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    left_cut, right_cut = start > 0, end < len(text)
    word_pattern = r"(?u)[^\W_]+(?:[-’'][^\W_]+)*"
    for match in re.finditer(word_pattern, text):
        if match.start() < start < match.end():
            start = match.end()
        if match.start() < end < match.end():
            end = match.start()
            right_cut = True
    preview = " ".join(text[start:end].split())
    while len(preview) + int(left_cut) + int(right_cut) > limit and preview:
        boundary = preview.rfind(" ")
        preview = preview[:boundary] if boundary >= 0 else ""
        right_cut = True
    return ("…" if left_cut else "") + preview + ("…" if right_cut else "")


@cache
def load_diagnostic_words():
    """Read the small, documented heuristic word lists shipped with the app."""
    path = Path(__file__).resolve().parents[2] / "data/stages/diagnostics_words.json"
    return json.loads(path.read_text(encoding="utf-8"))


def diagnose(text: str, weak_phrases=None, long_sentence_words: int | dict | object = 35) -> dict:
    lists = load_diagnostic_words()
    if isinstance(long_sentence_words, dict):
        long_sentence_words = long_sentence_words.get("long_sentence_words", 35)
    elif hasattr(long_sentence_words, "stages"):
        long_sentence_words = long_sentence_words.stages.long_sentence_words
    if not isinstance(long_sentence_words, int) or isinstance(long_sentence_words, bool):
        long_sentence_words = 35
    words = re.findall(r"(?u)[^\W_]+(?:[-’'][^\W_]+)*", text)
    sentences = split_sentences(text)
    lengths = [count_words(s.text) for s in sentences]
    long = [
        {"index": i + 1, "length": n, "preview": s.text[:80]}
        for i, (s, n) in enumerate(zip(sentences, lengths, strict=False))
        if n > long_sentence_words
    ]
    passive = 0
    for sentence in sentences:
        for match in re.finditer(
            r"\b(?:am|is|are|was|were|be|been|being)(?:\s+\w+ly)?\s+(\w+)\b",
            sentence.text,
            re.I,
        ):
            participle = match.group(1).casefold()
            irregular = set(lists.get("irregular_participles", _IRREGULAR))
            exclusions = set(lists.get("ed_exclusions", []))
            is_ed = (
                len(participle) >= 5
                and participle.endswith("ed")
                and participle[:-2] not in exclusions
                and participle not in exclusions
            )
            if is_ed or participle in irregular:
                passive += 1
                break
    lower = text.casefold()

    def hits(terms):
        counts = Counter()
        for term in terms:
            counts[term] = len(re.findall(rf"(?<!\w){re.escape(term)}(?!\w)", lower))
        return {
            "count": sum(counts.values()),
            "top": [{"text": k, "count": v} for k, v in counts.most_common(8) if v],
        }

    repeated = []
    stopwords = set(lists.get("stopwords", _STOP))
    for i in range(max(0, len(sentences) - 2)):
        window = " ".join(s.text for s in sentences[i : i + 3]).casefold()
        for word, n in Counter(re.findall(r"[a-zA-Z]{4,}", window)).items():
            if n >= 3 and word not in stopwords and not any(x["word"] == word for x in repeated):
                repeated.append({"word": word, "sentence": i + 1})
    weak = weak_phrases or []
    weak_items = []
    for item in weak:
        label = item.get("label", "") if isinstance(item, dict) else str(item)
        phrase = item.get("word", label) if isinstance(item, dict) else label
        if (
            isinstance(label, str)
            and isinstance(phrase, str)
            and 3 <= len(label) <= 40
            and re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.I)
        ):
            weak_items.append(label)
    allow = set(lists.get("abbreviation_allow_list", _ALLOW_ABBR))
    raw_abbrs = re.findall(
        r"\b(?=[A-Z0-9]{2,6}(?:['’]s|s)?\b)(?=(?:[A-Z0-9]*[A-Z]){2})"
        r"(COVID-19|[A-Z][A-Z0-9]{1,5})(?:['’]s|s)?\b",
        text,
    )
    abbrs = {value for value in raw_abbrs if value not in allow}
    definitions = {}
    small = {"of", "and", "the", "for", "in"}

    def valid_expansion(expanded, abbreviation):
        words_before = re.findall(r"[A-Za-zÀ-ž]+|\d+", expanded)[-8:]
        words = [word.casefold() for word in words_before if word.casefold() not in small]
        target = re.sub(r"[^A-Z]", "", abbreviation).casefold()
        if not words or not target:
            return False
        if abbreviation == "COVID-19":
            return "coronavirus" in words and "disease" in words and "2019" in words_before
        # Initials and second letters cover common compact forms such as BMI.
        candidates = "".join(word[0] + (word[1] if len(word) > 1 else "") for word in words)
        cursor = 0
        for letter in target:
            cursor = candidates.find(letter, cursor)
            if cursor < 0:
                return False
            cursor += 1
        return True

    for match in re.finditer(r"\b(COVID-19|[A-Z][A-Z0-9]{1,5})\s*\)", text):
        before = text[max(0, match.start() - 100) : match.start()]
        expanded = re.search(r"([A-Za-zÀ-ž0-9][A-Za-zÀ-ž0-9 -]{1,80})\s*\($", before)
        if expanded and valid_expansion(expanded.group(1), match.group(1)):
            definitions.setdefault(match.group(1), match.start(1))
    # Also accept the reverse order, but only when the parenthetical expansion is plausible.
    for match in re.finditer(r"\b(COVID-19|[A-Z][A-Z0-9]{1,5})\s*\(([^)]{3,})\)", text):
        if valid_expansion(match.group(2), match.group(1)):
            definitions.setdefault(match.group(1), match.start(1))
    undefined = []
    abbreviation_details = []
    for abbreviation in sorted(abbrs):
        first_use = re.search(rf"\b{re.escape(abbreviation)}(?:['’]s|s)?\b", text)
        if first_use and (abbreviation not in definitions or first_use.start() < definitions[abbreviation]):
            undefined.append(abbreviation)
            start = max(0, first_use.start() - 35)
            end = min(len(text), first_use.end() + 45)
            if start and not text[start - 1].isspace():
                next_space = text.find(" ", start, first_use.start())
                start = next_space + 1 if next_space >= 0 else first_use.start()
            preview = _word_boundary_preview(text, start, end)
            abbreviation_details.append({"abbreviation": abbreviation, "preview": preview})
    first = sum(w.casefold() in _FIRST for w in words)
    figures = _figure_issues(text)
    return {
        "words": len(words),
        "sentences": len(sentences),
        "avg_sentence_length": round(sum(lengths) / len(lengths), 1) if lengths else 0.0,
        "long_sentences": long,
        "passive_share": round(passive / len(sentences), 3) if sentences else 0.0,
        "hedges": hits(lists.get("hedges", _HEDGES)),
        "boosters": hits(lists.get("boosters", _BOOSTERS)),
        "first_person": first,
        "repeated_words": repeated,
        "weak_words": weak_items,
        "undefined_abbreviations": undefined,
        "undefined_abbreviation_details": abbreviation_details,
        "figure_table_issues": figures,
    }


def _figure_issues(text):
    issues = []
    for kind, pattern in (
        ("Figure", r"\b(?:Figures?|Figs?\.?)\s+(?P<start>\d+)(?:\s*[–—-]\s*(?P<end>\d+))?"),
        ("Table", r"\bTables?\s+(?P<start>\d+)(?:\s*[–—-]\s*(?P<end>\d+))?"),
    ):
        seen = []
        for m in re.finditer(pattern, text, re.I):
            start = _safe_int(m.group("start"))
            end = _safe_int(m.group("end")) if m.group("end") else None
            if start is None or (m.group("end") and end is None):
                continue
            nums = list(range(start, min(end, start + 199) + 1)) if end and end >= start else [start]
            # Explicit lists are individual mentions; they never imply missing numbers.
            tail = text[m.end() : m.end() + 80]
            while item := re.match(r"\s*(?:,|\band\b|&)\s*(\d+)", tail, re.I):
                number = _safe_int(item.group(1))
                if number is None:
                    break
                nums.append(number)
                tail = tail[item.end() :]
            for n in nums:
                if n not in seen:
                    seen.append(n)
        for pos, n in enumerate(seen):
            if n != pos + 1:
                expected = pos + 1
                if expected in seen[pos + 1 :]:
                    issues.append(f"{kind} {n} is first cited before {kind} {expected}")
                else:
                    issues.append(f"{kind} {n} is cited but {kind} {expected} never is")
                break
    return issues
