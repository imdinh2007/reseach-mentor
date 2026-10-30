from datetime import date

from mentor.gym.srs import due_cards, mastered_count, review


def test_leitner_transitions_and_intervals():
    today = date(2026, 1, 1)
    state = review({}, "card:u1", "good", today)
    assert state["card:u1"]["box"] == 2
    assert state["card:u1"]["due"] == "2026-01-03"
    assert not due_cards(state, today)
    state = review(state, "card:u1", "easy", today)
    assert state["card:u1"]["box"] == 4
    state = review(state, "card:u1", "again", today)
    assert state["card:u1"]["box"] == 1
    assert state["card:u1"]["lapses"] == 1
    assert mastered_count({"a": {"box": 5}, "b": {"box": 4}}) == 1
