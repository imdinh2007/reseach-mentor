"""Pure summaries and safe CSV export for practice history."""

from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime, timedelta, tzinfo

SKILL_ORDER = ("contractions", "vague_words", "phrasal_verbs", "hedging", "nominalisation",
               "overclaiming", "informal_connectors")


def streak_days(attempts: list[dict], today: date, tz: tzinfo = UTC) -> int:
    days = {datetime.fromisoformat(row["ts"].replace("Z", "+00:00")).astimezone(tz).date()
            for row in attempts}
    current = today if today in days else today - timedelta(days=1)
    if current not in days:
        return 0
    count = 0
    while current in days:
        count += 1
        current -= timedelta(days=1)
    return count


def pass_rates(attempts: list[dict]) -> dict[str, dict[str, float | int]]:
    grouped: dict[str, list[dict]] = {}
    for row in attempts:
        if row.get("mode") == "drill":
            grouped.setdefault(row["skill"], []).append(row)
    return {key: {"rate": 100 * sum(bool(row["passed"]) for row in rows) / len(rows), "attempts": len(rows)}
            for key, rows in grouped.items()}


def focus_next(attempts: list[dict]) -> list[str]:
    rates = pass_rates(attempts)
    ordered = sorted(
        rates,
        key=lambda skill: (rates[skill]["rate"], rates[skill]["attempts"], SKILL_ORDER.index(skill)),
    )
    ordered.extend(skill for skill in SKILL_ORDER if skill not in ordered)
    return ordered[:3]


def attempts_csv(attempts: list[dict]) -> str:
    output = io.StringIO(newline="")
    columns = ("ts", "mode", "item_id", "skill", "score", "passed", "issue_kinds", "seconds")
    writer = csv.writer(output)
    writer.writerow(columns)
    for row in attempts:
        values = [";".join(row.get("issue_kinds", [])) if key == "issue_kinds" else row.get(key, "")
                  for key in columns]
        writer.writerow(["'" + str(value) if str(value).startswith(("=", "+", "-", "@")) else value
                         for value in values])
    return output.getvalue()
