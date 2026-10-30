import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from mentor.i18n import translate


def test_navigation_pages_render_without_llm_calls_or_exceptions():
    for page, vietnamese in (
        ("mentor/pages/mentor.py", None),
        ("mentor/pages/gym.py", "Phòng luyện viết"),
        ("mentor/pages/progress.py", "Tiến độ của tôi"),
    ):
        app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
        assert not app.exception
        app.switch_page(page).run()
        assert not app.exception
        app.session_state["ui_language"] = "vi"
        app.run()
        assert not app.exception
        if vietnamese:
            assert vietnamese in "\n".join(item.value for item in app.markdown)


def test_progress_charts_and_focus_button_return_to_drill():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["gym_attempts"] = [{
        "ts": "2026-10-30T12:00:00+00:00", "mode": "drill", "item_id": "s001",
        "skill": "contractions", "score": 55, "passed": False,
        "issue_kinds": ["register"], "seconds": 20.0,
    }]
    app.session_state["srs_state"] = {"u001": {"box": 5, "due": "2026-10-31", "reviews": 1, "lapses": 0}}
    app.switch_page("mentor/pages/progress.py").run()
    assert not app.exception
    assert len(app.get("vega_lite_chart")) == 4
    app.button(key="focus-contractions").click().run()
    assert not app.exception
    assert app.session_state["gym-mode"] == "drill"
    assert app.session_state["gym-skill-filter"] == "contractions"


class CountingClient:
    def __init__(self, reply=None, error=None):
        self.reply = reply or '{"score":90,"band":"good","meaning_kept":true,"issues":[]}'
        self.error = error
        self.calls = []

    def complete_json(self, messages, *, schema, max_tokens):
        self.calls.append((messages, schema, max_tokens))
        if self.error:
            raise self.error
        return self.reply


def test_all_pages_load_without_llm_calls_and_language_survives_navigation(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-for-ui")
    for language in ("en", "vi"):
        for page in ("mentor/pages/mentor.py", "mentor/pages/gym.py", "mentor/pages/progress.py"):
            client = CountingClient()
            app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
            app.session_state["ui_language"] = language
            app.session_state["chat_client"] = client
            app.run()
            app.switch_page(page).run()
            assert not app.exception
            assert app.session_state["ui_language"] == language
            assert not client.calls
            visible = "\n".join(str(element.value) for element in app.markdown)
            assert not any(key in visible for key in ("gym.", "nav.", "progress."))


def test_drill_near_copy_counts_try_without_call_and_next_stays_gated(monkeypatch):
    client = CountingClient()
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-for-ui")
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["chat_client"] = client
    app.switch_page("mentor/pages/gym.py").run()
    sentence = app.session_state.gym_current_sentence
    app.text_area(key=f"gym-paraphrase-{sentence.id}").set_value(sentence.text)
    app.button(key="gym-submit").click().run()
    assert not app.exception
    assert not client.calls
    assert app.session_state.gym_tries == 1
    assert app.button(key="gym-next").proto.disabled
    assert app.session_state.get("gym_grade") is None


def test_drill_draw_count_does_not_repeat_a_six_sentence_cycle():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.switch_page("mentor/pages/gym.py").run()
    app.session_state.gym_seed = 12345
    app.session_state.gym_draw_count = 0
    app.session_state.gym_recent_sentences = []
    app.session_state.gym_draw_filter = None
    app.run()
    drawn = [app.session_state.gym_current_sentence.id]
    for _ in range(29):
        app.button(key="gym-new").click().run()
        drawn.append(app.session_state.gym_current_sentence.id)
    assert len(set(drawn)) > 6


def test_drill_attempt_uses_the_previous_item_start_time(monkeypatch):
    from datetime import UTC
    from datetime import datetime as RealDateTime

    import mentor.ui.gym as gym

    class FixedDateTime:
        @staticmethod
        def now(tz=None):
            return RealDateTime.fromtimestamp(1030, tz or UTC)

    client = CountingClient()
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-for-ui")
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["chat_client"] = client
    app.switch_page("mentor/pages/gym.py").run()
    sentence = app.session_state.gym_current_sentence
    app.session_state.gym_item_started = 1000
    monkeypatch.setattr(gym, "datetime", FixedDateTime)
    app.text_area(key=f"gym-paraphrase-{sentence.id}").set_value(
        "Researchers described a range of observations in the report."
    )
    app.button(key="gym-submit").click().run()
    assert app.session_state.gym_attempts[-1]["seconds"] == 30


def test_daily_quiz_next_appears_immediately_after_submit():
    from datetime import UTC, datetime

    from mentor.gym.quiz import MixItem

    today = datetime.now(UTC).date().isoformat()
    for mode, item_id, button_key in (
        ("gapfill", "g001", "daily-gap-next"),
        ("phrase", "p001", "daily-phrase-next"),
    ):
        app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
        app.switch_page("mentor/pages/gym.py").run()
        app.session_state.gym_daily_date = today
        app.session_state.gym_daily_mix = [MixItem(mode, item_id)]
        app.segmented_control(key="gym-mode").set_value("daily").run()
        submit_key = "daily-gap-submit" if mode == "gapfill" else "daily-phrase-submit"
        app.button(key=submit_key).click().run()
        assert not app.exception
        assert app.button(key=button_key)


@pytest.mark.parametrize(("language", "expected"), [
    ("en", ["Practice streak: 0 days", "Practice streak: 1 day", "Practice streak: 2 days"]),
    ("vi", ["Chuỗi ngày luyện tập: 0 ngày", "Chuỗi ngày luyện tập: 1 ngày",
             "Chuỗi ngày luyện tập: 2 ngày"]),
])
def test_streak_translation_formats_the_day_count_once(language, expected):
    for days, phrase in enumerate(expected):
        unit_key = "progress.day" if days == 1 else "progress.days"
        unit = translate(language, unit_key, days=days)
        assert translate(language, "gym.streak", unit=unit) == phrase


@pytest.mark.parametrize(("mode", "item_id", "expected"), [
    ("card", "u001", "Word cards"),
    ("card", "nawl:abandon", "Word cards"),
    ("nawl_card", "nawl:abandon", "Word cards"),
    ("phrase", "p001", "Phrases by section"),
    ("gapfill", "g001", "Choose the best word"),
    ("weak", "gapfill:g001", "My weak words"),
    ("drill", "daily", "Make it academic"),
])
def test_daily_mix_mode_subtitle(mode, item_id, expected):
    from datetime import UTC, datetime

    from mentor.gym.quiz import MixItem

    today = datetime.now(UTC).date().isoformat()
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.switch_page("mentor/pages/gym.py").run()
    app.session_state.gym_daily_date = today
    app.session_state.gym_daily_mix = [MixItem(mode, item_id)]
    if mode == "weak":
        app.session_state.gym_weak = {item_id: {"label": "prompt", "fix": "answer"}}
    app.segmented_control(key="gym-mode").set_value("daily").run()
    assert not app.exception
    assert expected in [item.value for item in app.caption]


def test_sidebar_is_auto_and_keeps_mobile_toggle_available():
    app_source = (Path(__file__).parents[1] / "app.py").read_text()
    theme_source = (Path(__file__).parents[1] / "mentor/ui/theme.py").read_text()
    # "auto" keeps the sidebar open on desktop and collapsed on narrow screens.
    assert 'initial_sidebar_state="auto"' in app_source
    assert "transform:translateX(0)" not in theme_source
    assert "visibility:visible" not in theme_source


def test_drill_grade_error_is_translated_and_does_not_record_attempt(monkeypatch):
    from mentor.llm.client import LLMError

    client = CountingClient(error=LLMError("error.generic"))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-private-key-9281")
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["chat_client"] = client
    app.switch_page("mentor/pages/gym.py").run()
    sentence = app.session_state.gym_current_sentence
    app.text_area(key=f"gym-paraphrase-{sentence.id}").set_value("The team collected several observations.")
    app.button(key="gym-submit").click().run()
    assert not app.exception
    assert len(client.calls) == 1
    assert app.session_state.get("gym_attempts", []) == []
    assert "could not complete" in " ".join(item.value.lower() for item in app.error)
    assert "fake-private-key-9281" not in repr(client.calls[0][0])
    assert "fake-private-key-9281" not in "\n".join(item.value for item in app.markdown)
    assert "fake-private-key-9281" not in repr(client.calls)
    assert "fake-private-key-9281" not in repr(app)
    assert "fake-private-key-9281" not in json.dumps(app.session_state.get("gym_attempts", []))


def test_near_copy_example_unlocks_at_try_threshold(monkeypatch):
    client = CountingClient()
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-for-ui")
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["chat_client"] = client
    app.switch_page("mentor/pages/gym.py").run()
    sentence = app.session_state.gym_current_sentence
    app.session_state.gym_tries = app.session_state["_app_config"].gym.example_after_tries - 1
    app.text_area(key=f"gym-paraphrase-{sentence.id}").set_value(sentence.text)
    app.button(key="gym-submit").click().run()
    assert app.session_state.gym_tries == app.session_state["_app_config"].gym.example_after_tries
    assert not app.button(key="gym-show-example").proto.disabled
    app.button(key="gym-show-example").click().run()
    assert app.session_state.gym_show_example
    assert not client.calls




def test_drill_pass_edit_and_new_sentence_reset_gating_and_example(monkeypatch):
    client = CountingClient()
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-for-ui")
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["chat_client"] = client
    app.switch_page("mentor/pages/gym.py").run()
    sentence = app.session_state.gym_current_sentence
    text_key = f"gym-paraphrase-{sentence.id}"
    app.text_area(key=text_key).set_value("The researchers reported several findings in the analysis.")
    app.button(key="gym-submit").click().run()
    assert app.session_state.gym_grade.passed
    assert not app.button(key="gym-next").proto.disabled
    assert not any("Submit 3 times or pass" in item.value for item in app.caption)
    app.text_area(key=text_key).set_value(
        "Researchers described a range of observations in the report."
    ).run()
    assert app.session_state.gym_grade is None
    assert app.session_state.gym_graded_text is None
    assert app.button(key="gym-next").proto.disabled

    app.button(key="gym-submit").click().run()
    app.button(key="gym-show-example").click().run()
    assert app.session_state.gym_show_example
    app.button(key="gym-new").click().run()
    assert app.session_state.gym_grade is None
    assert app.session_state.gym_tries == 0
    assert not app.session_state.gym_show_example
    assert app.session_state.gym_current_sentence.id != sentence.id


def test_recurring_drill_issue_enters_weak_list_on_second_graded_occurrence(monkeypatch):
    reply = json.dumps({"score": 85, "band": "good", "meaning_kept": True, "issues": [
        {"original": "measured", "fix": "assessed", "kind": "word_choice", "reason": "Use precise wording."}
    ]})
    client = CountingClient(reply=reply)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-for-ui")
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["chat_client"] = client
    app.switch_page("mentor/pages/gym.py").run()
    sentence = app.session_state.gym_current_sentence
    app.text_area(key=f"gym-paraphrase-{sentence.id}").set_value(
        "The team measured outcomes carefully during the review."
    )
    app.button(key="gym-submit").click().run()
    assert not app.session_state.get("gym_weak", {})
    app.text_area(key=f"gym-paraphrase-{sentence.id}").set_value(
        "Researchers measured outcomes carefully throughout the analysis."
    ).run()
    app.button(key="gym-submit").click().run()
    assert "drill:measured" in app.session_state.gym_weak
    assert app.session_state.gym_weak["drill:measured"]["count"] == 1


def test_word_card_reveal_keeps_card_until_rating_then_records_srs(monkeypatch):
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.switch_page("mentor/pages/gym.py").run()
    app.segmented_control(key="gym-mode").set_value("cards").run()
    card_id = app.session_state.gym_card_started_id
    app.button(key="gym-card-answer").click().run()
    assert app.session_state.gym_card_started_id == card_id
    assert app.session_state.gym_card_revealed == card_id
    app.button(key="gym-rate-good").click().run()
    assert card_id in app.session_state.srs_state
    assert app.session_state.gym_card_started_id != card_id
