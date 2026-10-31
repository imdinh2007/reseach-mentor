"""Local drafting helpers; draft text is never retained by these functions."""

from __future__ import annotations

import re
from datetime import date, timedelta


def count_words(text: str) -> int:
    """Count letter- or number-bearing tokens, including joined words once."""
    return len(re.findall(r"(?u)[^\W_]+(?:[-’'][^\W_]+)*", text))


def strip_heading_number(value: str) -> str:
    """Strip only supported heading prefixes; ordinary words stay intact."""
    value = re.sub(r"^\s*(?:\d+(?:\.\d+)*[.)]?|[IVXLCDM]+[.)]|[A-Z][.)])\s+", "", value)
    return " ".join(value.strip().rstrip(".: ").casefold().split())


_REFERENCE = {
    "references",
    "reference list",
    "bibliography",
    "works cited",
    "literature cited",
    "tài liệu tham khảo",
}


def split_body_references(text: str) -> tuple[str, str]:
    """Split at the last standalone references heading, shared by all checks."""
    lines = text.splitlines()
    found = -1
    for i, line in enumerate(lines):
        if strip_heading_number(line) in _REFERENCE:
            found = i
    return ("\n".join(lines[:found]), "\n".join(lines[found + 1 :])) if found >= 0 else (text, "")


def section_word_counts(draft_text: str, headings: list[str] | dict[str, str]) -> dict[str, int | None]:
    """Match exact heading lines; a mapping keeps duplicate titles tied to section ids."""
    lines = draft_text.splitlines()
    body, _ = split_body_references(draft_text)
    lines = body.splitlines()
    refs = len(lines)
    if isinstance(headings, dict):
        requested = list(headings.items())
    else:
        counts: dict[str, int] = {}
        requested = []
        for heading in headings:
            norm = strip_heading_number(heading)
            counts[norm] = counts.get(norm, 0) + 1
            key = heading if counts[norm] == 1 else f"{heading}#{counts[norm]}"
            requested.append((key, heading))
    wanted: dict[str, list[str]] = {}
    for key, heading in requested:
        wanted.setdefault(strip_heading_number(heading), []).append(key)
    result: dict[str, int | None] = {key: None for key, _ in requested}
    found: list[tuple[int, str]] = []
    for i, line in enumerate(lines[:refs]):
        key = strip_heading_number(line)
        if wanted.get(key):
            found.append((i, wanted[key].pop(0)))
    for index, (line_no, heading) in enumerate(found):
        end = found[index + 1][0] if index + 1 < len(found) else refs
        result[heading] = count_words("\n".join(lines[line_no + 1 : end]))
    return result


def writing_streak(entries: list[dict], today: date) -> int:
    days = set()
    for row in entries:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("date"), str)
            or not isinstance(row.get("words"), int)
            or isinstance(row.get("words"), bool)
            or row["words"] <= 0
        ):
            continue
        try:
            days.add(date.fromisoformat(row["date"]))
        except ValueError:
            continue
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def section_progress(sections: list[dict], tracker: dict) -> dict:
    rows = []
    for section in sections:
        saved = tracker.get(section.get("id"), {})
        target, current = section.get("target_words", 0), saved.get("current_words", 0)
        status = saved.get("status", "not_started" if current == 0 else "drafting")
        percent = current / target * 100 if target else None
        rows.append(
            {
                "id": section["id"],
                "heading": section.get("heading", ""),
                "target": target,
                "current": current,
                "percent": percent,
                "status": status,
                "over_budget": bool(target and percent > 120),
                "short": bool(target and status == "drafted" and percent < 50),
            }
        )
    target_total = sum(row["target"] for row in rows)
    current_total = sum(row["current"] for row in rows)
    return {
        "rows": rows,
        "target": target_total,
        "current": current_total,
        "percent": current_total / target_total * 100 if target_total else 0,
    }
