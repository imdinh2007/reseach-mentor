"""Pure helpers for the hosted admin usage and practice reports."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta


def estimate_cost(model: str, input_tokens: int, output_tokens: int, prices: dict) -> float | None:
    """Return a list-price estimate, or None when the model has no configured price."""
    price = prices.get(model)
    if price is None:
        return None
    if hasattr(price, "input_usd_per_mtok"):
        incoming, outgoing = price.input_usd_per_mtok, price.output_usd_per_mtok
    else:
        incoming, outgoing = price["input_usd_per_mtok"], price["output_usd_per_mtok"]
    return (input_tokens * incoming + output_tokens * outgoing) / 1_000_000


def summarize_usage(rows: list[dict], prices: dict) -> dict:
    requests = sum(row["requests"] for row in rows)
    errors = sum(row["errors"] for row in rows)
    known_costs = [
        estimate_cost(row["model"], row["input_tokens"], row["output_tokens"], prices) for row in rows
    ]
    return {
        "requests": requests,
        "input_tokens": sum(row["input_tokens"] for row in rows),
        "output_tokens": sum(row["output_tokens"] for row in rows),
        "errors": errors,
        "error_rate": errors / requests if requests else 0.0,
        "cost": sum(cost for cost in known_costs if cost is not None)
        if any(c is not None for c in known_costs)
        else None,
        "estimated": sum(row.get("estimated", 0) for row in rows),
        "unpriced_tokens": sum(
            row["input_tokens"] + row["output_tokens"]
            for row, cost in zip(rows, known_costs, strict=True)
            if cost is None
        ),
    }


def by_day(rows: list[dict], since: date, until: date) -> list[dict]:
    grouped = defaultdict(
        lambda: {
            "requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "errors": 0,
            "cost": None,
            "estimated": 0,
        }
    )
    for row in rows:
        day = row["day"]
        grouped[day]["requests"] += row["requests"]
        for key in ("input_tokens", "output_tokens", "errors"):
            grouped[day][key] += row[key]
        grouped[day]["estimated"] += row.get("estimated", 0)
        if row.get("cost") is not None:
            grouped[day]["cost"] = (grouped[day]["cost"] or 0.0) + row["cost"]
    result = []
    current = since
    while current <= until:
        result.append({"day": current.isoformat(), **grouped[current.isoformat()]})
        current += timedelta(days=1)
    return result


def by_user(rows: list[dict], prices: dict) -> list[dict]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["email"]].append(row)
    result = []
    for email, values in grouped.items():
        summary = summarize_usage(values, prices)
        result.append(
            {"email": email, **summary, "tokens": summary["input_tokens"] + summary["output_tokens"]}
        )
    result.sort(key=lambda row: (-row["tokens"], row["email"]))
    if len(result) > 10:
        rest = result[10:]
        folded = {"email": f"Other ({len(rest)} users)"}
        totals = (
            "requests",
            "input_tokens",
            "output_tokens",
            "errors",
            "unpriced_tokens",
            "tokens",
            "estimated",
        )
        for key in totals:
            folded[key] = sum(row[key] for row in rest)
        folded["error_rate"] = folded["errors"] / folded["requests"] if folded["requests"] else 0
        known = [row["cost"] for row in rest if row["cost"] is not None]
        folded["cost"] = sum(known) if known else None
        result = result[:10] + [folded]
    return result


def by_model(rows: list[dict], prices: dict) -> list[dict]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["provider"], row["model"])].append(row)
    output = []
    for (provider, model), values in sorted(grouped.items()):
        summary = summarize_usage(values, prices)
        output.append({"provider": provider, "model": model, **summary})
    return output


def practice_summary(attempts: list[dict], today: date) -> dict:
    from mentor.gym.stats import pass_rates, streak_days

    scores = [row["score"] for row in attempts if row.get("score") is not None]
    dated = []
    days = []
    for row in attempts:
        raw = row.get("ts")
        if not isinstance(raw, str) or not raw:
            continue
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        parsed = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        clean = {**row, "ts": parsed.isoformat()}
        dated.append(clean)
        days.append(parsed.date().isoformat())
    passed = sum(bool(row.get("passed")) for row in attempts)
    return {
        "attempts": len(attempts),
        "average_score": sum(scores) / len(scores) if scores else 0.0,
        "pass_rate": 100 * passed / len(attempts) if attempts else 0.0,
        "streak": streak_days(dated, today),
        "last_practised": max(days, default=""),
        "last_7_days": sum(
            0 <= (today - date.fromisoformat(day)).days < 7
            for day in days
        ),
        "skill_rates": pass_rates(attempts),
    }
