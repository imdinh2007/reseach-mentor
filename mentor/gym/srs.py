"""Pure Leitner-box review transitions; dates are always supplied by the caller."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

Rating = Literal["again", "hard", "good", "easy"]
INTERVALS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}


def review(
    state: dict[str, dict[str, object]], card_id: str, rating: Rating, today: date
) -> dict[str, dict[str, object]]:
    """Return updated card state without mutating the input mapping."""
    if rating not in {"again", "hard", "good", "easy"}:
        raise ValueError("Unknown SRS rating")
    current = state.get(card_id, {})
    box = int(current.get("box", 1))
    lapses = int(current.get("lapses", 0))
    if rating == "again":
        box, lapses = 1, lapses + 1
    elif rating == "good":
        box = min(5, box + 1)
    elif rating == "easy":
        box = min(5, box + 2)
    updated = {key: dict(value) for key, value in state.items()}
    updated[card_id] = {"box": box, "due": (today + timedelta(days=INTERVALS[box])).isoformat(),
                        "reviews": int(current.get("reviews", 0)) + 1, "lapses": lapses}
    return updated


def due_cards(state: dict[str, dict[str, object]], today: date) -> list[str]:
    """Return reviewed cards whose due date is today or earlier."""
    return sorted(card_id for card_id, item in state.items() if item.get("due", "9999") <= today.isoformat())


def mastered_count(state: dict[str, dict[str, object]]) -> int:
    return sum(int(item.get("box", 1)) == 5 for item in state.values())
