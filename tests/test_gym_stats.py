import subprocess
import sys
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from mentor.gym.stats import attempts_csv, focus_next, pass_rates, streak_days


def test_writing_gym_stats_import_does_not_load_qualitative_transcript_code():
    source_root = Path(__file__).parents[1]
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, mentor.gym.stats; assert 'mentor.methods.qual' not in sys.modules",
        ],
        check=True,
        cwd=source_root,
    )


def test_streak_focus_order_and_csv_formula_escaping():
    attempts = [
        {"ts": "2026-01-02T12:00:00+00:00", "mode": "drill", "skill": "hedging", "passed": False},
        {"ts": "2026-01-01T12:00:00+00:00", "mode": "drill", "skill": "hedging", "passed": True},
    ]
    assert streak_days(attempts, date(2026, 1, 2)) == 2
    assert focus_next(attempts)[0] == "hedging"
    csv_text = attempts_csv([{"ts": "=1+1", "mode": "-drill", "item_id": "@A", "skill": "+skill",
                              "score": None, "passed": False, "issue_kinds": ["register"], "seconds": 1}])
    assert "'=1+1" in csv_text and "'-drill" in csv_text and "'@A" in csv_text and "'+skill" in csv_text


def test_streak_uses_the_practice_timezone_for_utc_midnight_boundary():
    attempts = [
        {"ts": "2026-01-01T17:30:00+00:00"},
        {"ts": "2026-01-02T02:00:00+00:00"},
    ]
    assert streak_days(attempts, date(2026, 1, 2), ZoneInfo("Asia/Ho_Chi_Minh")) == 1


def test_streak_today_yesterday_gap_and_empty():
    today = date(2026, 3, 10)
    assert streak_days([], today) == 0
    assert streak_days([{"ts": "2026-03-09T12:00:00+00:00"}], today) == 1
    assert streak_days([{"ts": "2026-03-10T12:00:00+00:00"}], today) == 1
    assert streak_days([{"ts": "2026-03-08T12:00:00+00:00"}], today) == 0


def test_pass_rates_issue_counts_and_focus_ties():
    from collections import Counter

    attempts = [
        {"mode": "drill", "skill": "vague_words", "passed": False, "issue_kinds": ["register"]},
        {"mode": "drill", "skill": "contractions", "passed": False, "issue_kinds": ["grammar"]},
        {"mode": "drill", "skill": "contractions", "passed": True, "issue_kinds": ["register"]},
        {"mode": "gapfill", "skill": "vague_words", "passed": False, "issue_kinds": ["grammar"]},
    ]
    rates = pass_rates(attempts)
    assert rates == {"vague_words": {"rate": 0.0, "attempts": 1},
                     "contractions": {"rate": 50.0, "attempts": 2}}
    assert Counter(kind for row in attempts for kind in row["issue_kinds"]) == {
        "register": 2, "grammar": 2
    }
    assert focus_next(attempts)[:2] == ["vague_words", "contractions"]
    tied = [{"mode": "drill", "skill": skill, "passed": False} for skill in ("hedging", "contractions")]
    assert focus_next(tied)[:2] == ["contractions", "hedging"]

