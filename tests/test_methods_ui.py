import hashlib
import os
from dataclasses import replace
from pathlib import Path

from streamlit.testing.v1 import AppTest


def isolated_config(load_config):
    """Keep config-limit tests on the temporary storage directory from conftest."""
    override = os.environ.get("MENTOR_CONFIG")
    return load_config(Path(override)) if override else load_config()


def test_methods_page_loads_in_both_languages_without_a_model_call():
    for language in ("en", "vi"):
        app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
        app.session_state["ui_language"] = language
        app.run()
        app.session_state.project.current_stage_id = "methodology"
        app.run()
        assert not app.exception
        assert any(
            "Methods" in str(element.value) or "phương pháp" in str(element.value)
            for element in app.subheader
        )
        assert not app.session_state.get("methods_dataset")


def test_each_mode_renders_without_exceptions():
    for language in ("en", "vi"):
        for mode in ("chooser", "tests", "power", "analysis", "survey"):
            app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
            app.session_state["ui_language"] = language
            area = "plan" if mode == "chooser" else "quant"
            app.session_state["methods-area"] = area
            app.session_state[f"methods-mode-{area}"] = mode
            app.run()
            app.session_state.project.current_stage_id = "methodology"
            app.run()
            assert not app.exception


def test_qualitative_and_planning_modes_render_in_both_languages():
    modes = {
        "plan": ("chooser", "mixed", "planner"),
        "qual": ("approaches", "interview", "transcripts", "coding", "agreement", "trust"),
    }
    for language in ("en", "vi"):
        for area, values in modes.items():
            for mode in values:
                app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
                app.session_state["ui_language"] = language
                app.session_state["methods-area"] = area
                app.session_state[f"methods-mode-{area}"] = mode
                app.run()
                app.session_state.project.current_stage_id = "methodology"
                app.run()
                assert not app.exception, (language, area, mode, app.exception)


def test_transcript_anonymise_check_code_and_views_flow():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "transcripts"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.text_input(key="methods-new-transcript-name").set_value("Interview 1").run()
    app.text_area(key="methods-new-transcript-text").set_value(
        "Participant described an event. Contact alice@example.edu."
    ).run()
    app.button(key="methods-transcript-add").click().run()
    transcript = app.session_state.project.methods.transcripts[0]
    app.button(key=f"apply-anon-{transcript['id']}").click().run()
    assert "alice@example.edu" not in app.session_state.project.methods.transcripts[0]["text"]
    app.button(key=f"checked-{transcript['id']}").click().run()
    assert app.session_state.project.methods.transcripts[0]["checked"]
    app.segmented_control(key="methods-mode-qual").set_value("coding").run()
    app.text_input(key="methods-code-name").set_value("Experience").run()
    app.button(key="methods-add-code").click().run()
    app.segmented_control(key="methods-coding-view").set_value("code").run()
    code = app.session_state.project.methods.codebook[0]
    app.multiselect(key=f"coding-{transcript['id']}-0").set_value([code]).run()
    assert app.session_state.project.methods.codings[0]["code_ids"] == [code["id"]]
    app.segmented_control(key="methods-coding-view").set_value("views").run()
    assert not app.exception


def test_saved_guide_metadata_is_loaded_and_accepted_wording_updates_widget_state():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.methods.interview_guide = {
        "kind": "focus_group",
        "purpose": "decisions",
        "items": [{"section": "main", "text": "How did you decide?"}],
    }
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "interview"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert app.radio(key="methods-guide-kind").value == "focus_group"
    assert app.selectbox(key="methods-guide-purpose").value == "decisions"
    item = app.session_state["methods-guide-items"][0]
    digest = hashlib.sha256(b'["How did you decide?"]').hexdigest()
    app.session_state["methods_guide_review_items_hash"] = digest
    app.session_state["methods_guide_review_findings"] = [
        {"n": 1, "reason": "Clarify the prompt", "fix": "What shaped your decision?"}
    ]
    app.run()
    app.button(key="methods-guide-fix-1").click().run()
    assert item["text"] == "What shaped your decision?"
    assert app.session_state[f"methods-guide-text-{item['_ui_id']}"] == item["text"]
    assert not app.exception


def test_oversized_guide_fix_does_not_replace_saved_question():
    from mentor.models import GUIDE_QUESTION_MAX_CHARS

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "interview"
    app.session_state.project.methods.interview_guide = {
        "kind": "interview",
        "purpose": "experiences",
        "items": [{"section": "main", "text": "Question?"}],
    }
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.run()
    item = app.session_state["methods-guide-items"][0]
    digest = hashlib.sha256(b'["Question?"]').hexdigest()
    app.session_state["methods_guide_review_items_hash"] = digest
    app.session_state["methods_guide_review_findings"] = [
        {"n": 1, "reason": "Too long", "fix": "x" * (GUIDE_QUESTION_MAX_CHARS + 1)}
    ]
    app.run()
    app.button(key="methods-guide-fix-1").click().run()
    assert item["text"] == "Question?"
    assert any("configured text limit" in str(error.value) for error in app.error)


def test_exact_guide_question_cap_survives_project_save_load():
    from mentor.models import GUIDE_QUESTION_MAX_CHARS, Project

    wording = "x" * GUIDE_QUESTION_MAX_CHARS
    project = Project.new("Guide cap")
    project.methods.interview_guide = {
        "kind": "interview",
        "purpose": "experiences",
        "items": [{"section": "main", "text": wording}],
    }
    restored = Project.from_dict(project.to_dict())
    assert restored.methods.interview_guide["items"][0]["text"] == wording


def test_oversized_memo_is_rejected_and_memo_listing_shows_date_and_links(monkeypatch):
    from mentor.config import load_config

    base = isolated_config(load_config)
    monkeypatch.setattr(
        "mentor.config.load_config", lambda *args: replace(base, methods=replace(base.methods, note_chars=10))
    )
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["ui_language"] = "en"
    app.run()
    methods = app.session_state.project.methods
    methods.codebook = [
        {
            "id": "c",
            "name": "![x](https://example.invalid/p)",
            "definition": "",
            "include": "",
            "exclude": "",
            "example": "",
        }
    ]
    methods.transcripts = [
        {"id": "tr", "name": "Interview 1", "text": "", "segment_mode": "paragraph", "checked": True}
    ]
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "coding"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-coding-view").set_value("memos").run()
    app.text_area(key="methods-memo-text").set_value("12345678901").run()
    app.selectbox(key="methods-memo-code").set_value(methods.codebook[0]).run()
    app.selectbox(key="methods-memo-transcript").set_value(methods.transcripts[0]).run()
    app.button(key="methods-add-memo").click().run()
    assert methods.memos[0]["text"] == "1234567890"
    methods.memos = [
        {"id": "m", "ts": "2026-10-31T10:00", "text": "literal", "code_id": "c", "transcript_id": "tr"}
    ]
    app.run()
    assert any(
        "2026-10-31 · ![x](https://example.invalid/p) · Interview 1" in str(item.value) for item in app.text
    )


def test_frequency_display_disambiguates_transcript_label_collisions():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    methods = app.session_state.project.methods
    methods.codebook = [
        {"id": "c", "name": "Context", "definition": "", "include": "", "exclude": "", "example": ""}
    ]
    methods.transcripts = [
        {"id": "tr", "name": "Segments", "text": "One", "segment_mode": "paragraph", "checked": True}
    ]
    methods.codings = [{"transcript_id": "tr", "segment": 0, "code_ids": ["c"]}]
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "coding"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-coding-view").set_value("views").run()
    headings = list(app.dataframe[0].value.columns)
    assert len(headings) == len(set(headings))
    assert "Segments" in headings and "Segments (2)" in headings


def test_coding_row_ceiling_rejects_new_assignment_without_changing_saved_rows(monkeypatch):
    from mentor.config import load_config

    base = isolated_config(load_config)
    monkeypatch.setattr(
        "mentor.config.load_config",
        lambda *args: replace(base, methods=replace(base.methods, max_coding_rows=1)),
    )
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["ui_language"] = "en"
    app.run()
    methods = app.session_state.project.methods
    methods.codebook = [
        {"id": "c", "name": "Context", "definition": "", "include": "", "exclude": "", "example": ""}
    ]
    methods.transcripts = [
        {
            "id": "tr",
            "name": "Interview",
            "text": "\n\n".join(str(i) for i in range(11)),
            "segment_mode": "paragraph",
            "checked": True,
        }
    ]
    methods.codings = [{"transcript_id": "tr", "segment": 0, "code_ids": ["c"]}]
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "coding"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-coding-view").set_value("code").run()
    app.selectbox(key="coding-page-tr").set_value(1).run()
    app.multiselect(key="coding-tr-10").set_value([methods.codebook[0]]).run()
    assert methods.codings == [{"transcript_id": "tr", "segment": 0, "code_ids": ["c"]}]
    assert any("configured text limit" in str(error.value) for error in app.error)


def test_transcript_replacements_keep_latest_edit_and_review_keys_track_text_revision():
    from mentor.ui.methods_qual import _identifier_choice_key, _review_is_current, _text_hash

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "transcripts"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.text_input(key="methods-new-transcript-name").set_value("Interview").run()
    app.text_area(key="methods-new-transcript-text").set_value("Contact alice@example.edu.").run()
    app.button(key="methods-transcript-add").click().run()
    transcript = app.session_state.project.methods.transcripts[0]
    key = f"transcript-text-{transcript['id']}"
    app.text_area(key=key).set_value("Contact alice@example.edu. Interview notes were added.").run()
    app.button(key=f"apply-anon-{transcript['id']}").click().run()
    saved = app.session_state.project.methods.transcripts[0]["text"]
    assert "Interview notes were added." in saved
    assert "alice@example.edu" not in saved
    assert _text_hash("new text") != _text_hash("old text")
    assert not _review_is_current("Contact bob@example.edu.", _text_hash("Contact alice@example.edu."))
    assert _review_is_current("Contact alice@example.edu.", _text_hash("Contact alice@example.edu."))
    assert _identifier_choice_key("t", "email", "alice@example.edu") == _identifier_choice_key(
        "t", "email", "alice@example.edu"
    )
    assert _identifier_choice_key("t", "email", "alice@example.edu") != _identifier_choice_key(
        "t", "email", "bob@example.edu"
    )
    assert not app.exception


def test_matching_and_mismatching_reupload_restore_widget_text_without_touching_codings(monkeypatch):
    from types import SimpleNamespace

    from mentor.ui import methods_qual

    state = {"transcript-text-t1": ""}
    monkeypatch.setattr(methods_qual, "st", SimpleNamespace(session_state=state))
    transcript = {
        "id": "t1",
        "name": "Interview",
        "text": "",
        "segment_mode": "paragraph",
        "text_omitted": True,
        "segment_count": 2,
    }
    text = "First paragraph.\n\nSecond paragraph."
    assert methods_qual._restore_omitted_transcript(transcript, text)
    assert state["transcript-text-t1"] == text and transcript["text"] == text
    before = dict(transcript)
    assert not methods_qual._restore_omitted_transcript(transcript, "Only one paragraph.")
    assert transcript == before


def test_hosted_transcript_reupload_persists_through_two_app_reruns():
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    project = app.session_state.project
    project.current_stage_id = "methodology"
    project.methods.transcripts = [
        {
            "id": "hosted-one",
            "name": "Interview.txt",
            "text": "",
            "text_omitted": True,
            "segment_mode": "paragraph",
            "segment_count": 2,
        }
    ]
    project.methods.codebook = [{"id": "c1", "name": "Topic"}]
    project.methods.codings = [{"transcript_id": "hosted-one", "segment": 1, "code_ids": ["c1"]}]
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "transcripts"
    app.run()
    assert any("Transcript text was not saved" in str(message.value) for message in app.info)
    text = "First paragraph.\n\nSecond paragraph."
    app.file_uploader(key="methods-transcript-upload").set_value(
        ("Interview.txt", text.encode(), "text/plain")
    )
    app.button(key="methods-transcript-add").click().run()
    transcript = app.session_state.project.methods.transcripts[0]
    assert transcript["text"] == text
    assert app.session_state["transcript-text-hosted-one"] == text
    assert app.session_state.project.methods.codings == [
        {"transcript_id": "hosted-one", "segment": 1, "code_ids": ["c1"]}
    ]
    app.run()
    assert app.session_state.project.methods.transcripts[0]["text"] == text
    assert app.session_state.project.methods.codings[0]["transcript_id"] == "hosted-one"


def test_mismatching_hosted_transcript_reupload_changes_nothing():
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    project = app.session_state.project
    project.current_stage_id = "methodology"
    project.methods.transcripts = [
        {
            "id": "hosted-one",
            "name": "Interview.txt",
            "text": "",
            "text_omitted": True,
            "segment_mode": "paragraph",
            "segment_count": 2,
        }
    ]
    project.methods.codings = [{"transcript_id": "hosted-one", "segment": 1, "code_ids": []}]
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "transcripts"
    app.run()
    app.file_uploader(key="methods-transcript-upload").set_value(
        ("Interview.txt", b"One paragraph.", "text/plain")
    )
    app.button(key="methods-transcript-add").click().run()
    transcript = app.session_state.project.methods.transcripts[0]
    assert transcript["text"] == "" and transcript["text_omitted"] is True
    assert app.session_state.project.methods.codings == [
        {"transcript_id": "hosted-one", "segment": 1, "code_ids": []}
    ]
    assert any("does not match" in str(error.value) for error in app.error)


def test_manual_trust_tick_persists_across_reruns_and_can_be_unticked():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "trust"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    widget = "trust-credibility-triangulation"
    app.checkbox(key=widget).check().run()
    assert app.session_state.project.methods.trust["triangulation"] is True
    app.run()
    assert app.checkbox(key=widget).value is True
    app.checkbox(key=widget).uncheck().run()
    assert app.session_state.project.methods.trust["triangulation"] is False


def test_duplicate_audit_trail_controls_share_one_saved_choice():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "trust"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    keys = [box.key for box in app.checkbox if box.key.endswith("-audit_trail")]
    assert len(keys) == 2
    app.checkbox(key=keys[0]).check().run()
    assert app.session_state.project.methods.trust["audit_trail"] is True
    assert all(app.checkbox(key=key).value is True for key in keys)


def test_anonymisation_growth_past_configured_limit_is_rejected_without_data_loss(monkeypatch):
    from mentor.config import load_config

    base = isolated_config(load_config)
    small_config = replace(base, methods=replace(base.methods, max_transcript_chars=6))
    monkeypatch.setattr("mentor.config.load_config", lambda *args: small_config)
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["ui_language"] = "en"
    app.run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "transcripts"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.text_input(key="methods-new-transcript-name").set_value("Short").run()
    app.text_area(key="methods-new-transcript-text").set_value("x@a.co").run()
    app.button(key="methods-transcript-add").click().run()
    transcript = app.session_state.project.methods.transcripts[0]
    original = transcript["text"]
    anonymise_key = next(
        item.key for item in app.selectbox if item.key.startswith(f"anonymise-{transcript['id']}-")
    )
    app.selectbox(key=anonymise_key).set_value("[Email]").run()
    app.button(key=f"apply-anon-{transcript['id']}").click().run()
    assert transcript["text"] == original
    assert any("configured text limit" in str(item.value) for item in app.error)


def test_guide_metadata_survives_switching_tools_and_back():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.methods.interview_guide = {
        "kind": "focus_group",
        "purpose": "decisions",
        "items": [],
    }
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "interview"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert app.radio(key="methods-guide-kind").value == "focus_group"
    app.segmented_control(key="methods-mode-qual").set_value("coding").run()
    app.segmented_control(key="methods-mode-qual").set_value("interview").run()
    assert app.radio(key="methods-guide-kind").value == "focus_group"
    assert app.selectbox(key="methods-guide-purpose").value == "decisions"


def test_memo_is_rendered_as_literal_text_not_markdown():
    marker = "![image](https://example.invalid/track)"
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.methods.memos = [
        {"id": "m", "ts": "2026-10-31", "text": marker, "code_id": "", "transcript_id": ""}
    ]
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "coding"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-coding-view").set_value("memos").run()
    assert marker in [str(item.value) for item in app.text]
    assert not any(marker in str(item.value) for item in app.markdown)
    assert not app.exception


def test_empty_guide_has_no_txt_export_and_empty_review_fix_has_no_action():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "interview"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert not any(button.key == "methods-guide-txt" for button in app.get("download_button"))
    app.session_state["methods-guide-items"] = [{"section": "main", "text": "How did it happen?"}]
    digest = hashlib.sha256(b'["How did it happen?"]').hexdigest()
    app.session_state["methods_guide_review_items_hash"] = digest
    app.session_state["methods_guide_review_findings"] = [
        {"n": 1, "reason": "Needs a clearer wording", "fix": ""}
    ]
    app.run()
    assert not any(button.key == "methods-guide-fix-1" for button in app.button)
    assert not app.exception


def test_method_exports_use_contextual_bilingual_labels():
    from mentor.i18n import translate

    expected = {
        "methods.guide_export_md": ("Interview guide · Markdown", "Hướng dẫn phỏng vấn · Markdown"),
        "methods.guide_export_txt": ("Interview guide · TXT", "Hướng dẫn phỏng vấn · TXT"),
        "methods.joint_export_md": ("Joint display · Markdown", "Bảng tích hợp · Markdown"),
    }
    for key, (english, vietnamese) in expected.items():
        assert translate("en", key) == english
        assert translate("vi", key) == vietnamese


def test_joint_display_delete_preserves_surviving_widget_identity():
    from mentor.ui.methods_plan import _delete_joint_row

    plan = type("Plan", (), {"joint_display": [{"topic": "first"}, {"topic": "second"}]})()
    row_ids = ["first-id", "survivor-id"]
    _delete_joint_row(plan, row_ids, 0)
    assert plan.joint_display == [{"topic": "second"}]
    assert row_ids == ["survivor-id"]


def test_transcript_reordering_helper_moves_saved_saturation_order():
    from mentor.ui.methods_qual import _move_transcript

    plan = type("Plan", (), {"transcripts": [{"id": "a"}, {"id": "b"}]})()
    _move_transcript(plan, 1, -1)
    assert [row["id"] for row in plan.transcripts] == ["b", "a"]


def test_transcript_upload_error_passes_formatting_parameters():
    from mentor.files.extract import UploadError
    from mentor.ui.methods_qual import _upload_error_text

    message = _upload_error_text(UploadError("upload.error.too_large", {"limit_mb": "12"}))
    assert "12" in message


def test_agreement_summary_requires_explicit_save_action():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.methods.agreement = {"n": 1, "percent": 0.5}
    app.session_state["methods-agreement-pending"] = {"n": 2, "percent": 1.0}
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "agreement"
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert app.session_state.project.methods.agreement == {"n": 1, "percent": 0.5}
    app.button(key="methods-save-agreement").click().run()
    assert app.session_state.project.methods.agreement == {"n": 2, "percent": 1.0}
    assert not app.exception


def test_interview_review_sends_only_guide_questions_once(monkeypatch):
    import mentor.ui.llm_session as llm_session

    calls = []

    class FakeClient:
        def complete_json(self, messages, **kwargs):
            calls.append((messages, kwargs))
            return {"items": []}

    monkeypatch.setattr(llm_session, "get_session_client", lambda cfg: FakeClient())
    monkeypatch.setattr("mentor.config.has_api_key", lambda cfg, provider=None: True)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "INTERVIEW_FAKE_KEY_6D")
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "interview"
    app.session_state["methods-guide-items"] = [{"section": "main", "text": "GUIDE_QUESTION_ONLY_6D?"}]
    app.session_state.project.methods.transcripts = [
        {"id": "t", "name": "PRIVATE_NAME_6D", "text": "PRIVATE_TRANSCRIPT_6D"}
    ]
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert calls == []
    app.button(key="methods-guide-review").click().run()
    app.button(key="methods-guide-review").click().run()
    assert len(calls) == 1
    prompt = "\n".join(message["content"] for message in calls[0][0])
    assert "GUIDE_QUESTION_ONLY_6D" in prompt
    assert "PRIVATE_NAME_6D" not in prompt and "PRIVATE_TRANSCRIPT_6D" not in prompt
    assert calls[0][1]["max_tokens"] == app.session_state["_app_config"].methods.review_max_tokens
    assert "INTERVIEW_FAKE_KEY_6D" not in str(app)


def test_methodology_workspace_embeds_the_methods_lab():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert any(button.key == "methods-recommend" for button in app.button)
    app.session_state.project.current_stage_id = "topic_gap"
    app.run()
    assert not any(button.key == "methods-recommend" for button in app.button)


def test_demo_loads_and_runs_a_local_test():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("analysis").run()
    app.button(key="methods-demo").click().run()
    assert not app.exception
    app.button(key="methods-run").click().run()
    assert not app.exception
    assert app.session_state.methods_last_result.n > 100


def test_recommendations_and_power_results_can_be_saved_after_reruns():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.button(key="methods-recommend").click().run()
    app.button(key="save-design-descriptive_survey").click().run()
    assert app.session_state.project.methods.design_id == "descriptive_survey"
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("power").run()
    app.button(key="methods-calculate").click().run()
    app.button(key="save-power-plan").click().run()
    assert app.session_state.project.methods.power[-1]["n_per_group"] == 64


def test_survey_items_persist_across_mode_switch_and_clear_resets_dataset():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("survey").run()
    app.text_area(key="methods-items").set_value("How clear was the course?").run()
    app.button(key="save-survey-plan").click().run()
    assert app.session_state.project.methods.survey["items"][0]["text"] == "How clear was the course?"
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("analysis").run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("survey").run()
    assert app.text_area(key="methods-items").value == "How clear was the course?"
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("analysis").run()
    app.button(key="methods-demo").click().run()
    generation = app.session_state.methods_upload_gen
    app.button(key="methods-clear-data").click().run()
    assert "methods_dataset" not in app.session_state
    assert app.session_state.methods_upload_gen == generation + 1


def test_review_findings_are_invalidated_when_survey_text_changes():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("survey").run()
    old_text = "How clear was the course?"
    app.text_area(key="methods-items").set_value(old_text).run()
    digest = hashlib.sha256(old_text.encode()).hexdigest()
    app.session_state["methods_review_findings"] = [
        {"n": 1, "kind": "leading", "fix": "Clear?", "reason": "test"}
    ]
    app.session_state["methods_review_items_hash"] = digest
    app.text_area(key="methods-items").set_value("How useful was the course?").run()
    assert app.session_state.methods_review_findings == []


def test_duplicate_survey_items_have_stable_keys_and_restore_each_saved_reverse_flag():
    item = "The same item?"
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.run()
    app.session_state.project.methods.survey = {
        "scale_id": "agreement",
        "points": 5,
        "na": True,
        "items": [{"text": item, "reverse": True}, {"text": item, "reverse": False}],
    }
    app.session_state["methods-area"] = "quant"
    app.session_state["methods-mode-quant"] = "survey"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.text_area(key="methods-items").set_value(f"{item}\n{item}").run()
    import json

    first = hashlib.sha256(json.dumps([item, 0]).encode()).hexdigest()[:12]
    second = hashlib.sha256(json.dumps([item, 1]).encode()).hexdigest()[:12]
    assert app.session_state[f"methods-survey-reverse-{first}"] is True
    assert app.session_state[f"methods-survey-reverse-{second}"] is False
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("analysis").run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("survey").run()
    assert app.session_state[f"methods-survey-reverse-{first}"] is True


def test_dataset_state_survives_mode_widget_recreation():
    import pandas as pd

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["methods-area"] = "quant"
    app.session_state["methods-mode-quant"] = "analysis"
    app.session_state.methods_dataset = pd.DataFrame({"score": [1, 2, 3]})
    app.session_state.methods_dataset_hash = "test-hash"
    app.session_state.methods_column_types = {"score": "numeric"}
    app.session_state.methods_upload_active = True
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("chooser").run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("analysis").run()
    assert app.session_state.methods_dataset_hash == "test-hash"
    assert app.session_state.methods_dataset.iloc[0, 0] == 1


def test_categorical_columns_named_count_and_percent_render_safely():
    import pandas as pd

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state["methods-area"] = "quant"
    app.session_state["methods-mode-quant"] = "analysis"
    app.session_state.methods_dataset = pd.DataFrame(
        {"Count": ["one", "two", "one"], "Percent": ["low", "high", "low"], "Score": [1.0, 2.0, 3.0]}
    )
    app.session_state.methods_dataset_hash = "safe-names"
    app.session_state.methods_column_types = {
        "Count": "categorical",
        "Percent": "categorical",
        "Score": "numeric",
    }
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert not app.exception
    assert any("Count" in str(frame.value) for frame in app.dataframe)
    assert any("Percent" in str(frame.value) for frame in app.dataframe)


def test_no_llm_factory_calls_on_load_and_review_path_keeps_output_safe(monkeypatch):
    import json

    import mentor.ui.llm_session as llm_session
    import mentor.ui.methods as methods_ui
    from mentor.llm.client import LLMError

    secret = "fake-private-key-9281"
    monkeypatch.setenv("DEEPSEEK_API_KEY", secret)
    calls = []

    class FakeClient:
        def complete_json(self, messages, **kwargs):
            calls.append((messages, kwargs))
            return {
                "items": [
                    {"n": 1, "kind": "leading", "fix": '"How clear was it?"', "reason": "Direct wording"}
                ]
            }

    monkeypatch.setattr(llm_session, "get_session_client", lambda cfg: FakeClient())
    monkeypatch.setattr(methods_ui, "has_api_key", lambda cfg, provider=None: True)
    for language in ("en", "vi"):
        for mode in ("chooser", "tests", "power", "analysis", "survey"):
            app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
            app.session_state["ui_language"] = language
            app.session_state["methods-area"] = "quant"
            app.session_state["methods-mode-quant"] = mode
            app.run()
            app.session_state.project.current_stage_id = "methodology"
            app.run()
            assert not app.exception
    for area, modes in {
        "plan": ("mixed", "planner"),
        "qual": ("approaches", "interview", "transcripts", "coding", "agreement", "trust"),
    }.items():
        for mode in modes:
            app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
            app.session_state["ui_language"] = "en"
            app.session_state["methods-area"] = area
            app.session_state[f"methods-mode-{area}"] = mode
            app.run()
            app.session_state.project.current_stage_id = "methodology"
            app.run()
            assert not app.exception
    assert calls == []

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["ui_language"] = "en"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("survey").run()
    app.text_area(key="methods-items").set_value("How clear was the course?").run()
    app.button(key="methods-review").click().run()
    assert not app.exception and len(calls) == 1
    sent = str(calls[0][0])
    assert "How clear was the course?" in sent
    assert "private-project-name" not in sent
    assert secret not in sent
    rendered = " ".join(str(item.value) for item in [*app.code, *app.error, *app.caption])
    assert secret not in rendered
    assert secret not in repr(app)
    assert secret not in json.dumps(app.session_state.project.to_dict())

    class FailingClient:
        def complete_json(self, *args, **kwargs):
            raise LLMError("error.rate_limit")

    monkeypatch.setattr(llm_session, "get_session_client", lambda cfg: FailingClient())
    app.text_area(key="methods-items").set_value("How useful was the course?").run()
    app.button(key="methods-review").click().run()
    assert not app.exception
    rendered_error = " ".join(str(item.value) for item in app.error)
    assert secret not in rendered_error
    assert secret not in repr(app)
    assert secret not in json.dumps(app.session_state.project.to_dict())


def test_demo_runs_group_tests_chi_square_and_regression_through_ui():
    cases = [
        ("independent_t", "post_score"),
        ("one_way_anova", "post_score"),
        ("chi_square_independence", "passed"),
        ("simple_linear_regression", "post_score"),
    ]
    for test_id, outcome in cases:
        app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
        app.session_state["methods-area"] = "quant"
        app.session_state["methods-mode-quant"] = "analysis"
        app.session_state["methods_selected_test"] = test_id
        app.session_state["methods-run-outcome"] = outcome
        app.session_state["methods-run-group"] = "group"
        app.run()
        app.session_state.project.current_stage_id = "methodology"
        app.run()
        app.button(key="methods-demo").click().run()
        app.button(key="methods-run").click().run()
        assert not app.exception
        assert app.session_state.methods_last_result.test_id == test_id


def test_fisher_zero_cell_renders_and_saves_through_complete_ui_path():
    import pandas as pd

    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["methods-area"] = "quant"
    app.session_state["methods-mode-quant"] = "analysis"
    app.session_state.methods_selected_test = "fisher_exact"
    app.session_state.methods_dataset = pd.DataFrame(
        {"Treatment": ["yes"] * 4 + ["no"] * 4, "Outcome": ["yes"] * 4 + ["no"] * 4}
    )
    app.session_state.methods_dataset_hash = "fisher-zero-cell"
    app.session_state.methods_column_types = {"Treatment": "categorical", "Outcome": "categorical"}
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.button(key="methods-run").click().run()

    assert not app.exception
    assert app.session_state.methods_last_result.statistic is None
    assert any("∞ (zero cell)" in str(item.value) for item in app.text)
    markdown = "\n".join(str(item.value) for item in app.code)
    assert "∞ (zero cell)" in markdown
    assert any("∞ (zero cell)" in line for line in markdown.splitlines())

    app.button(key="save-analysis-result").click().run()
    saved = app.session_state.project.methods.results[-1]
    assert saved["test_id"] == "fisher_exact"
    assert saved["statistic"] is None
    assert saved["effect"] is None
    assert saved["effect_note"] == "infinite"


def test_mcnemar_paired_binary_reading_renders_in_english_and_vietnamese():
    import pandas as pd

    frame = pd.DataFrame(
        {"Before": ["yes", "yes", "no", "no", "yes"], "After": ["no", "yes", "yes", "no", "no"]}
    )
    for language, expected in (
        ("en", "The proportion did not change significantly between the paired measurements"),
        ("vi", "Tỷ lệ không thay đổi có ý nghĩa thống kê giữa hai phép đo ghép cặp"),
    ):
        app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
        app.session_state["ui_language"] = language
        app.session_state["methods-area"] = "quant"
        app.session_state["methods-mode-quant"] = "analysis"
        app.session_state.methods_selected_test = "mcnemar"
        app.session_state.methods_dataset = frame.copy()
        app.session_state.methods_dataset_hash = f"mcnemar-{language}"
        app.session_state.methods_column_types = {"Before": "categorical", "After": "categorical"}
        app.run()
        app.session_state.project.current_stage_id = "methodology"
        app.run()
        app.button(key="methods-run").click().run()

        assert not app.exception
        assert app.session_state.methods_last_result.test_id == "mcnemar"
        rendered = " ".join(str(item.value) for item in app.text)
        assert expected in rendered
        assert "association" not in rendered.lower()
        assert "mối liên hệ" not in rendered.lower()


def test_mixed_xlsx_like_frame_display_does_not_log_uploaded_values_or_column_names(caplog):
    import logging

    import pandas as pd

    secret_value = "CELL_VALUE_PRIVATE_9482"
    secret_column = "COLUMN_NAME_PRIVATE_5821"
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["methods-area"] = "quant"
    app.session_state["methods-mode-quant"] = "analysis"
    app.session_state.methods_dataset = pd.DataFrame({secret_column: [1, secret_value, None]})
    app.session_state.methods_dataset_hash = "mixed-frame"
    app.session_state.methods_column_types = {secret_column: "categorical"}
    with caplog.at_level(logging.INFO, logger="streamlit"):
        app.run()
        app.session_state.project.current_stage_id = "methodology"
        app.run()
    assert not app.exception
    logs = "\n".join(record.getMessage() for record in caplog.records if record.name.startswith("streamlit"))
    assert secret_value not in logs
    assert secret_column not in logs


def test_estimated_sample_is_rendered_for_every_power_kind():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    app.session_state["methods-area"] = "quant"
    app.session_state["methods-mode-quant"] = "power"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    for kind in ("independent", "paired", "anova", "proportions", "correlation", "survey"):
        app.selectbox(key="methods-power-type").set_value(kind).run()
        app.button(key="methods-calculate").click().run()
        assert not app.exception
        sample_lines = [str(item.value) for item in app.text if "Estimated sample size:" in str(item.value)]
        assert len(sample_lines) == 1
        assert sample_lines[0].split(":", maxsplit=1)[1].strip()


def test_survey_item_over_500_characters_shows_error_and_does_not_save():
    app = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30).run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-area").set_value("quant").run()
    app.segmented_control(key="methods-mode-quant").set_value("survey").run()
    app.session_state.project.methods.survey = {
        "scale_id": "agreement",
        "points": 5,
        "na": True,
        "items": [{"text": "Keep this", "reverse": False}],
    }
    app.text_area(key="methods-items").set_value("x" * 501).run()
    app.button(key="save-survey-plan").click().run()
    assert any("500 characters" in str(item.value) for item in app.error)
    assert app.session_state.project.methods.survey["items"][0]["text"] == "Keep this"
