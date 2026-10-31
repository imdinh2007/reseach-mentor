from pathlib import Path

from streamlit.testing.v1 import AppTest

from mentor.config import load_config
from mentor.models import Message
from mentor.ui.stage_work.topic_gap import _keep_idea


def _app(language="en"):
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["ui_language"] = language
    return app


def test_all_stage_workspaces_load_in_both_languages_without_exceptions():
    stages = (
        "topic_gap",
        "research_questions",
        "literature_review",
        "methodology",
        "outline",
        "drafting",
        "revision",
        "submission",
    )
    for language in ("en", "vi"):
        for stage in stages:
            app = _app(language).run()
            app.session_state.project.current_stage_id = stage
            app.run()
            assert not app.exception, (language, stage, app.exception)
            assert not app.session_state.get("stage_suggest_cache")


def test_starter_question_prefills_but_does_not_send_and_mark_done_advances():
    app = _app().run()
    app.button(key="sw-starter-topic_gap-0").click().run()
    assert app.chat_input[0].value == "How can I narrow this topic?"
    assert app.session_state.project.messages == []
    app.button(key="sw-mark-done-topic_gap").click().run()
    assert app.session_state.project.stage_progress["topic_gap"] == 100
    assert app.session_state.project.current_stage_id == "research_questions"


def test_chat_history_filters_by_stage_and_toggle_shows_all():
    app = _app().run()
    app.session_state.project.current_stage_id = "research_questions"
    app.session_state.project.messages = [
        Message("user", "stage one only marker", "topic_gap"),
        Message("assistant", "stage two marker", "research_questions"),
    ]
    app.run()
    visible = " ".join(str(item.value) for item in app.markdown)
    assert "stage two marker" in visible and "stage one only marker" not in visible
    app.toggle(key="chat-show-all").set_value(True).run()
    visible = " ".join(str(item.value) for item in app.markdown)
    assert "stage one only marker" in visible and "stage two marker" in visible


def test_last_stage_completion_does_not_advance_past_submission():
    app = _app("vi").run()
    app.session_state.project.current_stage_id = "submission"
    app.run()
    app.button(key="sw-mark-done-submission").click().run()
    assert app.session_state.project.stage_progress["submission"] == 100
    assert app.session_state.project.current_stage_id == "submission"


def test_fake_client_spy_sees_no_calls_on_load_stage_language_or_starter_reruns():
    class Spy:
        def __init__(self):
            self.calls = []

        def complete_json(self, *args, **kwargs):
            self.calls.append((args, kwargs))
            raise AssertionError("the UI made an unexpected optional call")

        def stream_chat(self, *args, **kwargs):
            self.calls.append((args, kwargs))
            raise AssertionError("the UI made an unexpected chat call")

    spy = Spy()
    app = _app("en")
    app.session_state["chat_client"] = spy
    app.run()
    stages = (
        "topic_gap",
        "research_questions",
        "literature_review",
        "methodology",
        "outline",
        "drafting",
        "revision",
        "submission",
    )
    for stage in stages:
        app.session_state.project.current_stage_id = stage
        app.run()
        assert not app.exception, (stage, app.exception)
    app.session_state.ui_language = "vi"
    app.run()
    app.session_state.ui_language = "en"
    app.run()
    app.session_state.project.current_stage_id = "topic_gap"
    app.run()
    app.button(key="sw-starter-topic_gap-0").click().run()
    assert app.chat_input[0].value == "How can I narrow this topic?"
    assert app.session_state.project.messages == []
    assert spy.calls == []


def test_suggestion_acceptance_edit_framework_switch_and_reload_preserve_values():
    from mentor.models import Project

    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "research_questions"
    project.stage_work["research_questions"] = {
        "question_type": "descriptive",
        "framework": "peo",
        "slots": {
            "population": "adult learners",
            "exposure": "evening classes",
            "outcome": "attendance rates",
        },
    }
    app.session_state["sw-rq-suggestions"] = [
        {
            "question": "How often do adult learners attend evening classes?",
            "type": "descriptive",
            "framework": "peo",
        }
    ]
    app.run()
    app.button(key="sw-rq-suggest-main-0").click().run()
    rq = app.session_state.project.stage_work["research_questions"]
    assert rq["main_rq_type"] == "descriptive"
    assert app.session_state["sw-rq-main-type"] == "descriptive"
    app.text_input(key="sw-rq-slot-population").set_value("adult evening learners").run()
    app.text_area(key="sw-research_questions-main_rq").set_value(
        "How often do adult learners attend evening classes each week?"
    ).run()
    app.selectbox(key="sw-rq-framework").set_value("pcc").run()
    rq = app.session_state.project.stage_work["research_questions"]
    rq["slots"]["concept"] = "class attendance"
    rq["slots"]["context"] = "adult education centers"
    restored = Project.from_dict(app.session_state.project.to_dict())
    reloaded = restored.stage_work["research_questions"]
    assert reloaded["main_rq"] == "How often do adult learners attend evening classes each week?"
    assert reloaded["main_rq_type"] == "descriptive"
    assert reloaded["framework"] == "pcc"
    assert reloaded["slots"]["population"] == "adult evening learners"
    assert reloaded["slots"]["exposure"] == "evening classes"
    assert reloaded["slots"]["concept"] == "class attendance"
    assert reloaded["slots"]["context"] == "adult education centers"


def test_candidate_acceptance_keeps_candidate_type_in_selectbox_state():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "research_questions"
    project.stage_work["research_questions"] = {
        "question_type": "relational",
        "framework": "peo",
        "slots": {"population": "adult learners", "exposure": "study time", "outcome": "exam scores"},
    }
    app.run()
    app.button(key="sw-candidate-main-0").click().run()
    rq = app.session_state.project.stage_work["research_questions"]
    assert rq["main_rq_type"] == "relational"
    assert app.session_state["sw-rq-main-type"] == "relational"
    assert app.session_state.project.stage_work["research_questions"]["main_rq_type"] == "relational"


def test_spider_uses_sample_slot_and_preserves_other_framework_slots():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "research_questions"
    project.stage_work["research_questions"] = {
        "question_type": "experience",
        "framework": "peo",
        "slots": {"population": "adult learners", "exposure": "online feedback"},
    }
    app.run()
    app.selectbox(key="sw-rq-framework").set_value("spider").run()
    slots = app.session_state.project.stage_work["research_questions"]["slots"]
    assert slots["population"] == "adult learners"
    assert slots["exposure"] == "online feedback"
    app.text_input(key="sw-rq-slot-sample").set_value("adult evening learners").run()
    slots = app.session_state.project.stage_work["research_questions"]["slots"]
    assert slots["sample"] == "adult evening learners"
    assert slots["population"] == "adult learners"


def test_hypothesis_prefill_updates_saved_inputs_and_widget_keys_together():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "research_questions"
    project.stage_work["research_questions"] = {
        "main_rq_type": "comparative",
        "slots": {
            "population": "nursing students",
            "intervention": "simulation-based training",
            "comparison": "lecture-based training",
            "outcome": "clinical reasoning scores",
        },
    }
    app.run()
    data = app.session_state.project.stage_work["research_questions"]
    inputs = data["hypothesis_inputs"]
    for field, value in (
        ("population", "nursing students"),
        ("group", "simulation-based training"),
        ("comparison", "lecture-based training"),
        ("outcome", "clinical reasoning scores"),
    ):
        assert inputs[field] == value
        assert app.session_state[f"sw-hyp-{field}"] == value


def test_fifth_finer_tick_updates_auto_checklist_in_same_run():
    from mentor.stages_work.checklist import auto_done

    app = _app().run()
    app.session_state.project.current_stage_id = "research_questions"
    rq = app.session_state.project.stage_work.setdefault("research_questions", {})
    rq["finer"] = {key: True for key in ("feasible", "interesting", "novel", "ethical")}
    app.run()
    assert not auto_done("finer_done", app.session_state.project)
    app.checkbox(key="sw-finer-relevant").check().run()
    assert auto_done("finer_done", app.session_state.project)


def test_chat_needs_key_caption_changes_after_starter_click(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = _app().run()
    captions = " ".join(str(item.value) for item in app.caption)
    assert "starter questions will wait" in captions
    app.button(key="sw-starter-topic_gap-0").click().run()
    captions = " ".join(str(item.value) for item in app.caption)
    assert "Your question is still ready" in captions


def test_gap_suggestion_success_path_renders_and_keeps_unique_idea():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "topic_gap"
    app.session_state["sw-gap-ideas"] = [
        {
            "angle": "Compare classroom feedback patterns",
            "gap_type": "empirical",
            "how_to_verify": "Search recent classroom studies",
        }
    ]
    project.stage_work["topic_gap"] = {
        "ideas": [{"id": "idea-1", "angle": "Compare classroom feedback patterns", "gap_type": "empirical"}]
    }
    app.run()
    shown = " ".join(str(item.value) for item in app.text)
    assert "Compare classroom feedback patterns" in shown
    app.button(key="sw-keep-idea-0").click().run()
    ideas = app.session_state.project.stage_work["topic_gap"]["ideas"]
    assert len(ideas) == 1


def test_gap_idea_capacity_disables_keep_and_callback_preserves_existing_ideas():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "topic_gap"
    cfg = load_config()
    project.stage_work["topic_gap"] = {
        "ideas": [
            {"id": f"idea-{index}", "angle": f"Saved idea {index}", "gap_type": "empirical"}
            for index in range(cfg.stages.max_ideas)
        ]
    }
    app.session_state["sw-gap-ideas"] = [
        {"angle": "A new idea", "gap_type": "empirical", "how_to_verify": "Search papers"}
    ]
    app.run()
    assert app.button(key="sw-keep-idea-0").disabled
    assert any("idea limit has been reached" in str(item.value).lower() for item in app.caption)

    _keep_idea(
        project,
        cfg,
        {"angle": "A new idea", "gap_type": "empirical", "how_to_verify": "Search papers"},
    )
    assert len(project.stage_work["topic_gap"]["ideas"]) == cfg.stages.max_ideas
