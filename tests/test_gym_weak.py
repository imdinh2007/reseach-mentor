from datetime import date

from mentor.gym.weak import add_weak, mark_weak


def test_weak_word_repeats_and_clears_after_two_correct_answers():
    today = date(2026, 1, 1)
    state = add_weak({}, "gapfill:g1", "___ consent", "obtain", today)
    state = add_weak(state, "gapfill:g1", "___ consent", "obtain", today)
    assert state["gapfill:g1"]["count"] == 2
    state = mark_weak(state, "gapfill:g1", True)
    assert state["gapfill:g1"]["right_streak"] == 1
    assert "gapfill:g1" not in mark_weak(state, "gapfill:g1", True)
