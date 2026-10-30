"""Personal weak-word tracking with a two-correct-answer removal rule."""

from __future__ import annotations

from datetime import date


def add_weak(
    state: dict[str, dict[str, object]], source: str, label: str, fix: str, today: date
) -> dict[str, dict[str, object]]:
    updated = {key: dict(value) for key, value in state.items()}
    current = updated.get(source, {"label": label, "fix": fix, "count": 0, "right_streak": 0})
    current.update(label=label, fix=fix, count=int(current.get("count", 0)) + 1,
                   last_date=today.isoformat(), right_streak=0)
    updated[source] = current
    return updated


def mark_weak(state: dict[str, dict[str, object]], source: str, know: bool) -> dict[str, dict[str, object]]:
    updated = {key: dict(value) for key, value in state.items()}
    if source not in updated:
        return updated
    if not know:
        updated[source]["right_streak"] = 0
    else:
        updated[source]["right_streak"] = int(updated[source].get("right_streak", 0)) + 1
        if updated[source]["right_streak"] >= 2:
            del updated[source]
    return updated
