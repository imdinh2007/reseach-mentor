"""Deterministic local quiz ordering and daily practice selection."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

from mentor.gym.bank import Banks
from mentor.gym.srs import due_cards


@dataclass(frozen=True)
class MixItem:
    mode: str
    item_id: str


def shuffled_options(
    item_id: str, options: tuple[str, ...], answer_index: int = 0
) -> tuple[tuple[str, ...], int]:
    """Shuffle the four options reproducibly and return their new correct index."""
    source = random.Random(item_id)
    indexed = list(enumerate(options))
    source.shuffle(indexed)
    return tuple(value for _, value in indexed), next(
        i for i, (old, _) in enumerate(indexed) if old == answer_index
    )


def daily_mix(banks: Banks, srs_state: dict, weak: dict, today: date, seed: int, size: int,
              has_key: bool) -> list[MixItem]:
    """Prioritize due cards and weak items, then alternate bank quizzes and optionally one drill."""
    rng = random.Random(seed)
    capacity = size - 1 if has_key and size > 0 else size
    result = [MixItem("card", card) for card in due_cards(srs_state, today)[: min(size // 2, capacity)]]
    weak_ids = sorted(weak)
    rng.shuffle(weak_ids)
    result.extend(MixItem("weak", key) for key in weak_ids[:2] if len(result) < capacity)
    modes = [("gapfill", item.id) for item in banks.gapfill] + [("phrase", item.id) for item in banks.phrases]
    rng.shuffle(modes)
    gap_turn = True
    while modes and len(result) < capacity:
        preferred = "gapfill" if gap_turn else "phrase"
        selected = next((index for index, row in enumerate(modes) if row[0] == preferred), 0)
        mode, item_id = modes.pop(selected)
        result.append(MixItem(mode, item_id))
        gap_turn = not gap_turn
    if has_key and len(result) < size:
        result.append(MixItem("drill", "daily"))
    return result[:size]
