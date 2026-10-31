from pathlib import Path

from streamlit.testing.v1 import AppTest

from mentor.config import load_config
from mentor.models import Message, ReferenceTemplate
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


def test_stage_6h_pages_load_with_outline_matrix_templates_and_session_draft():
    for language in ("en", "vi"):
        app = _app(language).run()
        project = app.session_state.project
        project.stage_work["outline"] = {
            "sections": [
                {
                    "id": "sec-intro",
                    "heading": "Introduction",
                    "target_words": 100,
                    "type_section_id": "introduction",
                }
            ],
            "word_limit": 100,
        }
        project.stage_work["literature_review"] = {
            "sources": [
                {
                    "id": "src-1",
                    "title": "A sample paper",
                    "doi": "10.123/example",
                    "venue": "Example Journal",
                    "finding": "A result",
                }
            ]
        }
        project.references.append(
            ReferenceTemplate(
                title="Template paper",
                url="https://example.org",
                license="CC BY",
                source="test",
                structure_summary="",
                doi="10.123/template",
                venue="Example Journal",
            )
        )
        app.session_state["draft"] = {
            "filename": "sample.txt",
            "kind": "txt",
            "text": "Introduction\nA short example draft.",
            "char_count": 34,
            "word_count": 5,
            "truncated": False,
            "page_limited": False,
            "sha256": "fixture",
        }
        for stage in ("drafting", "revision", "submission"):
            project.current_stage_id = stage
            app.run()
            assert not app.exception, (language, stage, app.exception)


def test_stage_6h_local_log_and_count_buttons_work_in_both_languages_without_llm_calls():
    class Spy:
        def stream_chat(self, *args, **kwargs):
            raise AssertionError("local stage work called the model")

        def complete_json(self, *args, **kwargs):
            raise AssertionError("local stage work called the model")

    for language in ("en", "vi"):
        app = _app(language).run()
        project = app.session_state.project
        project.current_stage_id = "drafting"
        project.stage_work["outline"] = {
            "paper_type": "empirical_imrad",
            "sections": [{"id": "s1", "heading": "Methods", "target_words": 100}],
        }
        app.session_state.chat_client = Spy()
        app.run()
        app.number_input(key="sw6-words-s1").set_value(18).run()
        app.button(key="sw6-save-s1").click().run()
        assert app.session_state.project.stage_work["drafting"]["tracker"]["s1"]["current_words"] == 18
        app.session_state["draft"] = {
            "filename": "count.txt", "kind": "txt", "text": "Methods\none two three",
            "char_count": 23, "word_count": 4, "truncated": False,
            "page_limited": False, "sha256": "count-fixture",
        }
        app.run()
        app.button(key="sw6-count-s1").click().run()
        assert app.session_state.project.stage_work["drafting"]["tracker"]["s1"]["current_words"] == 3
        assert app.number_input(key="sw6-words-s1").value == 3
        app.button(key="sw6-save-s1").click().run()
        assert app.session_state.project.stage_work["drafting"]["tracker"]["s1"]["current_words"] == 3
        app.text_area(key="sw6-paste-s1").set_value("four five").run()
        app.button(key="sw6-paste-count-s1").click().run()
        assert app.number_input(key="sw6-words-s1").value == 2
        assert app.session_state.project.stage_work["drafting"]["tracker"]["s1"]["current_words"] == 2
        app.session_state["draft"]["text"] = "Other section\nwords here"
        app.run()
        assert app.button(key="sw6-count-s1").disabled
        assert app.session_state.project.stage_work["drafting"]["tracker"]["s1"]["current_words"] == 2
        app.button(key="sw6-log-add").click().run()
        app.button(key="sw6-log-add").click().run()
        rows = app.session_state.project.stage_work["drafting"]["log"]
        assert len(rows) == 2 and rows[0]["id"] != rows[1]["id"]
        app.button(key=f"sw6-del-{rows[0]['id']}").click().run()
        app.button(key="sw6-log-add").click().run()
        rows = app.session_state.project.stage_work["drafting"]["log"]
        assert len(rows) == 2 and len({row["id"] for row in rows}) == 2
        assert len({f"sw6-del-{row['id']}" for row in rows}) == 2
        app.session_state.ui_language = "vi" if language == "en" else "en"
        app.run()
        assert not app.exception


def test_saved_custom_function_selector_is_initialised_for_move_callback():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "drafting"
    project.stage_work["outline"] = {
        "sections": [{"id": "custom", "heading": "Local section", "target_words": 50, "type_section_id": ""}]
    }
    project.stage_work["drafting"] = {"section_functions": {"custom": "methods"}}
    app.run()
    assert app.selectbox(key="sw6-function-custom").value == "methods"
    app.checkbox(key="sw6-move-custom-0").check().run()
    assert app.session_state.project.stage_work["drafting"]["moves"]["custom"] == [0]


def test_strict_review_criteria_ids_survive_language_switch():
    app = _app("en").run()
    project = app.session_state.project
    project.current_stage_id = "revision"
    app.session_state["draft"] = {
        "filename": "draft.txt", "kind": "txt", "text": "A short draft.",
        "char_count": 14, "word_count": 3, "truncated": False, "page_limited": False,
        "sha256": "fixture",
    }
    app.run()
    app.multiselect(key="sw7-criteria").set_value(["rigour"]).run()
    selected = app.session_state["sw7-criteria"]
    app.session_state.ui_language = "vi"
    app.run()
    assert app.session_state["sw7-criteria"] == selected


def test_oversized_venue_prefill_is_rejected_before_mutating_saved_fields():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "submission"
    long_name = "J" * 201
    project.stage_work["literature_review"] = {
        "sources": [{"id": "long", "title": "Long venue paper", "venue": long_name}]
    }
    app.run()
    app.button(key=f"sw8-use-venue-{long_name.casefold()}").click().run()
    assert "name" not in project.stage_work["submission"].get("journal", {})
    assert project.stage_work["submission"].get("cover", {}) == {}
    assert app.error


def test_student_markdown_in_table_cells_is_escaped():
    hostile = "![image](https://example.org/pixel)"
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "drafting"
    project.stage_work["outline"] = {
        "sections": [{"id": "s", "heading": hostile, "target_words": 10}]
    }
    app.run()
    assert hostile not in app.table[0].value.iloc[0, 0]
    assert r"\!\[image\]" in app.table[0].value.iloc[0, 0]

    project.current_stage_id = "revision"
    project.stage_work["revision"] = {
        "responses": [{"id": "r", "reviewer": "R1", "comment": hostile, "status": "done"}]
    }
    app.run()
    assert hostile not in app.table[0].value.iloc[0, 1]
    assert r"\!\[image\]" in app.table[0].value.iloc[0, 1]


def test_enum_ids_survive_language_switch():
    app = _app("en").run()
    project = app.session_state.project
    project.current_stage_id = "revision"
    project.stage_work["revision"] = {
        "responses": [{"id": "r", "reviewer": "R1", "comment": "A comment", "status": "done"}]
    }
    app.session_state["sw7-response-edit-id"] = "r"
    app.session_state["sw7-response-status"] = "done"
    app.run()
    assert app.selectbox(key="sw7-response-status").value == "done"
    app.session_state["sw7-citation-style"] = "numeric"
    app.session_state.ui_language = "vi"
    app.run()
    assert app.selectbox(key="sw7-response-status").value == "done"
    assert app.radio(key="sw7-citation-style").value == "numeric"


def test_diagnostics_render_abbreviation_and_preview_compactly():
    from mentor.stages_work.diagnostics import diagnose

    app = _app("en").run()
    app.session_state.project.current_stage_id = "revision"
    app.session_state["sw7-result-diagnostics"] = diagnose(
        "BMI is reported. It may help. Results suggest change."
    )
    app.run()
    rendered = [item.value for item in app.text]
    assert any("BMI — BMI is reported." in value for value in rendered)


def test_diagnostics_render_hedges_and_boosters_as_one_line():
    from mentor.stages_work.diagnostics import diagnose

    app = _app("en").run()
    app.session_state.project.current_stage_id = "revision"
    app.session_state["sw7-result-diagnostics"] = diagnose(
        "It may help. Results suggest change. It clearly supports this."
    )
    app.run()
    rendered = [item.value for item in app.text]
    assert any("Hedges: 2 — may (1), suggest (1)" in value for value in rendered)
    assert not any(value == "Hedges: 2" for value in rendered)
    assert any("Boosters: 1 — clearly (1)" in value for value in rendered)


def test_revision_and_submission_save_delete_flows_work_in_en_and_vi():
    class Spy:
        def stream_chat(self, *args, **kwargs):
            raise AssertionError("a local revision or submission action called the model")

        def complete_json(self, *args, **kwargs):
            raise AssertionError("a local revision or submission action called the model")

    for language in ("en", "vi"):
        app = _app(language).run()
        app.session_state.chat_client = Spy()
        project = app.session_state.project
        project.current_stage_id = "revision"
        app.run()
        app.radio(key="sw7-source-diagnostics").set_value("paste").run()
        app.text_area(key="sw7-paste-diagnostics").set_value(
            "One useful sentence.\nReferences\nBMJ. 2020. WHO. SPSS."
        ).run()
        app.button(key="sw7-run-diagnostics").click().run()
        assert app.session_state.project.stage_work["revision"]["diagnostics"]["words"] == 3
        app.radio(key="sw7-source-citations").set_value("paste").run()
        app.text_area(key="sw7-paste-citations").set_value(
            "Claim (Smith, 2020).\nReferences\nSmith, J. (2020). Study."
        ).run()
        app.button(key="sw7-run-citations").click().run()
        assert app.session_state.project.stage_work["revision"]["citation_check"]["cited"] == 1
        app.text_area(key="sw7-log-change").set_value("Clarified the method").run()
        app.button(key="sw7-add-log").click().run()
        app.button(key="sw7-add-log").click().run()
        rows = app.session_state.project.stage_work["revision"]["log"]
        assert len(rows) == 2 and len({row["id"] for row in rows}) == 2
        app.button(key=f"sw7-del-log-{rows[0]['id']}").click().run()
        app.button(key="sw7-add-log").click().run()
        rows = app.session_state.project.stage_work["revision"]["log"]
        assert len(rows) == 2 and len({row["id"] for row in rows}) == 2
        app.text_area(key="sw7-response-comment").set_value("Please clarify the sample.").run()
        app.text_area(key="sw7-response-response").set_value("We added details.").run()
        app.button(key="sw7-save-response").click().run()
        app.button(key="sw7-save-response").click().run()
        responses = app.session_state.project.stage_work["revision"]["responses"]
        assert len(responses) == 2 and len({row["id"] for row in responses}) == 2
        app.button(key=f"sw7-del-response-{responses[0]['id']}").click().run()
        app.button(key="sw7-save-response").click().run()
        responses = app.session_state.project.stage_work["revision"]["responses"]
        assert len(responses) == 2 and len({row["id"] for row in responses}) == 2

        project.current_stage_id = "submission"
        app.run()
        app.text_area(key="sw8-abstract").set_value("Short.").run()
        app.button(key="sw8-abstract-save").click().run()
        assert (
            app.session_state.project.stage_work["submission"]["abstract"]
            == "Short."
        )
        app.text_input(key="sw8-title").set_value("A useful research title").run()
        app.button(key="sw8-title-save").click().run()
        assert app.session_state.project.stage_work["submission"]["title"] == "A useful research title"
        assert app.session_state["sw8-cover-manuscript_title"] == "A useful research title"
        project.stage_work["literature_review"] = {
            "sources": [{"id": "src", "title": "Example paper", "venue": "Example Journal"}]
        }
        app.run()
        app.button(key="sw8-use-venue-example journal").click().run()
        assert app.session_state["sw8-cover-journal"] == "Example Journal"
        assert app.session_state.project.stage_work["submission"]["cover"]["journal"] == "Example Journal"
        app.text_input(key="sw8-journal-url").set_value("https://[bad").run()
        app.button(key="sw8-journal-save").click().run()
        assert not app.exception
        assert "url" not in app.session_state.project.stage_work["submission"].get("journal", {})
        assert app.error
        app.text_input(key="sw8-journal-url").set_value("").run()
        app.number_input(key="sw8-journal-word-limit").set_value(5000).run()
        app.button(key="sw8-journal-save").click().run()
        assert app.session_state.project.stage_work["submission"]["journal"]["word_limit"] == 5000
        app.number_input(key="sw8-journal-word-limit").set_value(0).run()
        app.button(key="sw8-journal-save").click().run()
        assert "word_limit" not in app.session_state.project.stage_work["submission"]["journal"]
        app.session_state.ui_language = "vi" if language == "en" else "en"
        app.run()
        assert not app.exception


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


def test_stage3_keywords_do_not_search_stage4_open_switches_tabs_and_stage5_replace_gate():
    app = _app("en").run()
    project = app.session_state.project
    project.current_stage_id = "literature_review"
    project.stage_work["topic_gap"] = {
        "concepts": [
            {"id": "a", "main": "adult literacy", "synonyms": []},
            {"id": "b", "main": "feedback", "synonyms": []},
        ]
    }
    app.run()
    app.button(key="sw3-use-keywords").click().run()
    assert app.session_state["reference-query"] == "adult literacy feedback"
    assert "reference_active_search" not in app.session_state

    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.button(key="sw4-open-approach").click().run()
    assert app.session_state["methods-area"] == "plan"
    assert app.session_state["methods-mode-plan"] == "chooser"
    assert app.session_state["sw-methodology-tab"] == "Methods Lab"
    app.session_state.ui_language = "vi"
    app.run()
    assert app.session_state["sw-methodology-tab"] == "Phòng phương pháp"

    app = _app("en").run()
    app.session_state.project.current_stage_id = "outline"
    app.run()
    app.button(key="sw5-build").click().run()
    built = app.session_state.project.stage_work["outline"]["sections"]
    assert len(built) == 5
    app.session_state.project.stage_work["outline"]["sections"] = [
        {
            "id": "custom",
            "type_section_id": "",
            "heading": "Keep this",
            "target_words": 0,
            "claims": [],
            "figures": [],
        }
    ]
    app.run()
    app.button(key="sw5-build").click().run()
    assert app.session_state.project.stage_work["outline"]["sections"][0]["heading"] == "Keep this"
    app.checkbox(key="sw5-replace-outline").set_value(True).run()
    app.button(key="sw5-build").click().run()
    assert app.session_state.project.stage_work["outline"]["sections"][0]["heading"] == "Introduction"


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


def test_stage3_saved_reference_without_authors_field_is_addable():
    from mentor.models import ReferenceTemplate

    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "literature_review"
    project.references = [
        ReferenceTemplate(
            "[x](javascript:alert(1)) ![i](http://e/x.png)",
            "https://example.org/paper",
            "CC BY",
            "OpenAlex",
            "IMRaD",
            year=2024,
        )
    ]
    app.run()
    assert not app.exception
    app.button(key="sw3-template-0").click().run()
    assert not app.exception
    source = app.session_state.project.stage_work["literature_review"]["sources"][0]
    assert source["title"] == project.references[0].title and source["authors"] == ""


def test_stage3_same_title_templates_have_distinct_import_buttons():
    from mentor.models import ReferenceTemplate

    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "literature_review"
    project.references = [
        ReferenceTemplate("Same title", "https://example.org/one", "", "OpenAlex", "", doi="10.1/one"),
        ReferenceTemplate("Same title", "https://example.org/two", "", "OpenAlex", "", doi="10.1/two"),
    ]
    app.run()
    assert not app.exception
    app.button(key="sw3-template-1").click().run()
    assert not app.exception
    source = app.session_state.project.stage_work["literature_review"]["sources"][0]
    assert source["doi"] == "10.1/two" and source["url"] == "https://example.org/two"


def test_stage3_search_import_exports_three_authors_without_et_al_in_ris():
    from mentor.scholar.base import Paper
    from mentor.scholar.search import SearchResult
    from mentor.stages_work.literature import matrix_ris

    authors = tuple(f"Author {index} " + ("x" * 70) for index in range(1, 6))
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "literature_review"
    paper = Paper(key="paper", title="Five authors", year=2024, authors=authors)
    app.session_state.reference_search_cache = {"fixture": SearchResult([paper], {})}
    app.session_state.reference_active_search = "fixture"
    app.run()
    assert not app.exception
    app.button(key="sw3-add-paper-0").click().run()
    assert not app.exception
    source = app.session_state.project.stage_work["literature_review"]["sources"][0]
    ris = matrix_ris([source])
    assert ris.count("AU  - ") == 3
    assert "et al." not in ris


def test_stage5_build_saves_initial_default_paper_type():
    app = _app().run()
    app.session_state.project.current_stage_id = "outline"
    app.run()
    assert app.session_state.project.stage_work.get("outline", {}).get("paper_type") is None
    app.button(key="sw5-build").click().run()
    assert not app.exception
    assert app.session_state.project.stage_work["outline"]["paper_type"] == "empirical_imrad"


def test_local_workspace_buttons_do_not_call_the_chat_client():
    class FailIfCalled:
        def complete_json(self, *args, **kwargs):
            raise AssertionError("a local workspace button called the optional client")

        def stream_chat(self, *args, **kwargs):
            raise AssertionError("a local workspace button called the chat client")

    app = _app().run()
    app.session_state.chat_client = FailIfCalled()
    project = app.session_state.project
    project.current_stage_id = "literature_review"
    project.stage_work["topic_gap"] = {"concepts": [{"main": "care"}, {"main": "health"}]}
    project.stage_work["literature_review"] = {"databases": ["scopus"]}
    app.run()
    local_buttons = (
        "sw3-use-keywords",
        "sw-add-inclusion",
        "sw-add-exclusion",
        "sw3-add-log",
        "sw3-add-theme",
        "sw3-manual-source",
        "sw3-prisma-add-reason",
    )
    for key in local_buttons:
        app.button(key=key).click().run()
        assert not app.exception

    project.current_stage_id = "methodology"
    app.run()
    app.button(key="sw4-open-approach").click().run()
    assert not app.exception

    project.current_stage_id = "outline"
    app.run()
    for key in ("sw5-build", "sw5-apply-budget", "sw5-add-section"):
        app.button(key=key).click().run()
        assert not app.exception


def test_stage3_year_edit_rejects_invalid_value_and_unset_range_stays_unset():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "literature_review"
    project.stage_work["literature_review"] = {
        "sources": [{"id": "source", "title": "Paper", "authors": "A", "year": "2020", "cells": {}}]
    }
    app.run()
    assert app.number_input(key="sw3-from_year").value is None
    assert app.number_input(key="sw3-to_year").value is None
    app.text_input(key="sw-src-source-year").set_value("TBD").run()
    assert app.session_state.project.stage_work["literature_review"]["sources"][0]["year"] == "2020"
    assert any("1900" in error.value for error in app.error)
    app.text_input(key="sw-src-source-year").set_value("²²²²").run()
    assert not app.exception
    assert app.session_state.project.stage_work["literature_review"]["sources"][0]["year"] == "2020"


def test_stage3_hostile_theme_name_is_escaped_as_widget_label():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "literature_review"
    project.stage_work["literature_review"] = {
        "themes": [{"id": "hostile", "name": "**Injected**"}],
        "sources": [{"id": "s", "title": "Paper", "cells": {}}],
    }
    app.run()
    label = app.text_area(key="sw-src-s-cell-hostile").label
    assert label != "**Injected**" and "\\*\\*" in label


def test_stage5_unavailable_reference_budget_uses_guide_radio():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "outline"
    project.stage_work["outline"] = {
        "paper_type": "empirical_imrad",
        "budget_source": "references",
        "word_limit": 1000,
    }
    app.run()
    assert app.radio(key="sw5-budget-source").value == "guide"
    app.session_state.reference_structures = {
        "structure": {"level": "full", "sections": [{"role": "methods", "words": 100}]}
    }
    app.run()
    assert app.radio(key="sw5-budget-source").value == "references"
    app.session_state.reference_structures = {}
    app.run()
    assert app.radio(key="sw5-budget-source").value == "guide"
    assert app.session_state.project.stage_work["outline"]["budget_source"] == "references"


def test_stage5_budget_radio_resyncs_none_available_none():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "outline"
    project.stage_work["outline"] = {"paper_type": "empirical_imrad", "budget_source": "references"}
    app.run()
    assert app.radio(key="sw5-budget-source").value == "guide"


def test_stage5_budget_radio_change_saves_source_and_updates_shown_budget():
    app = _app().run()
    project = app.session_state.project
    project.current_stage_id = "outline"
    project.stage_work["outline"] = {
        "paper_type": "empirical_imrad",
        "budget_source": "guide",
        "word_limit": 1000,
    }
    app.session_state.reference_structures = {
        "full": {
            "level": "full",
            "sections": [
                {"role": "introduction", "words": 100},
                {"role": "methods", "words": 300},
            ],
        }
    }
    app.run()
    before = app.dataframe[0].value.copy()
    assert len(app.radio(key="sw5-budget-source").options) == 2
    app.radio(key="sw5-budget-source").set_value("references").run()
    assert not app.exception
    assert app.session_state.project.stage_work["outline"]["budget_source"] == "references"
    after = app.dataframe[0].value
    assert not before.equals(after)
