from datetime import date
from pathlib import Path

from mentor.gym.bank import load_banks
from mentor.gym.quiz import daily_mix, shuffled_options


def test_daily_mix_is_seeded_and_drill_requires_key():
    banks = load_banks(Path(__file__).parents[1] / "data/gym")
    today = date(2026, 1, 1)
    plain = daily_mix(banks, {}, {}, today, 7, 10, False)
    keyed = daily_mix(banks, {}, {}, today, 7, 10, True)
    assert plain == daily_mix(banks, {}, {}, today, 7, 10, False)
    assert all(item.mode != "drill" for item in plain)
    assert sum(item.mode == "drill" for item in keyed) == 1
    assert len(keyed) == 10


def test_daily_mix_keeps_due_cards_first_and_caps_due_and_weak_items():
    banks = load_banks(Path(__file__).parents[1] / "data/gym")
    today = date(2026, 1, 1)
    srs = {f"u{index:03d}": {"box": 1, "due": today.isoformat()} for index in range(1, 9)}
    weak = {f"weak:{index}": {} for index in range(8)}
    mix = daily_mix(banks, srs, weak, today, 42, 10, False)
    due_count = sum(item.mode == "card" for item in mix)
    assert due_count <= 5
    assert [item.mode for item in mix[:due_count]] == ["card"] * due_count
    assert sum(item.mode == "weak" for item in mix) <= 2


def test_option_order_is_repeatable_and_keeps_answer():
    options = ("a", "b", "c", "d")
    for answer in range(4):
        first = shuffled_options("g001", options, answer)
        assert first == shuffled_options("g001", options, answer)
        assert first[0][first[1]] == options[answer]
