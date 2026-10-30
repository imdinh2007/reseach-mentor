import pandas as pd

from mentor.methods.survey import cronbach_alpha, export_csv, lint_item, reverse_code


def test_linter_flags_and_allows_simple_item():
    assert "double_barrelled" in {
        issue.kind for issue in lint_item("Do you use books and do you attend journal clubs every week?")
    }
    assert not lint_item("How satisfied are you with the course?")
    assert "negative" in {issue.kind for issue in lint_item("I do not feel confident.")}


def test_reverse_coding_alpha_and_formula_safe_export():
    assert reverse_code(pd.Series([1, 5]), 1, 5).tolist() == [5, 1]
    result = cronbach_alpha(pd.DataFrame({"a": [1, 2, 3, 4], "b": [1, 2, 3, 4], "c": [2, 3, 4, 5]}))
    assert result.alpha > 0.9
    assert "'=1+1" in export_csv([{"text": "=1+1"}], "agreement", 5)


def test_each_linter_kind_has_a_positive_and_negative_fixture():
    fixtures = {
        "double_barrelled": "Do you read books and attend meetings every week?",
        "negative": "I do not feel confident today.",
        "leading": "Don't you agree this course is useful?",
        "absolute": "I always complete every task.",
        "too_long": "Please describe " + "the learning experience " * 13,
        "jargon": "Does SEM improve outcomes?",
        "needs_na": "When you used your supervisor's feedback, was it useful?",
    }
    for kind, text in fixtures.items():
        scale = {"na": False} if kind == "needs_na" else None
        assert kind in {issue.kind for issue in lint_item(text, scale)}
        assert kind not in {issue.kind for issue in lint_item("How clear was the lesson?")}


def test_alpha_matches_hand_formula_and_exports_escape_csv_cells():
    frame = pd.DataFrame({"a": [1, 2, 3, 4], "b": [2, 3, 4, 5], "c": [1, 3, 2, 5]})
    result = cronbach_alpha(frame)
    expected = 3 / 2 * (1 - frame.var(ddof=1).sum() / frame.sum(axis=1).var(ddof=1))
    assert result.alpha == expected
    assert "'@SUM(1)" in export_csv([{"text": "@SUM(1)"}], "agreement", 5)
