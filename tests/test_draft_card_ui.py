import pytest
from test_chat import FakeClient, make_app

import mentor.ui.upload as upload_ui


def test_preloaded_draft_part_picker_and_paragraph_copy(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient([ ["answer"] ]))
    app.session_state.project.current_stage_id = "drafting"
    first = "First sentence. " + "a" * 3980
    second = "Second sentence. " + "b" * 3980
    text = first + "\n\n" + second
    app.session_state["draft"] = {
        "filename": "draft.txt", "kind": "txt", "text": text, "char_count": len(text),
        "word_count": len(text.split()), "truncated": False, "page_limited": False, "sha256": "fixture",
    }
    app.run()
    assert not app.exception
    assert any(select.key == "draft-part-en" for select in app.selectbox)
    app.button(key="draft-to-assistant").click().run()
    copied = app.session_state["assistant-text"]
    assert len(copied) <= 3000
    assert copied.startswith("First sentence.")
    assert any("Only the first 3000 characters" in item.value for item in app.info)


def test_part_change_scopes_paragraphs_without_extra_stage_6h_model_call(tmp_path, monkeypatch):
    client = FakeClient([["Feedback reply."]])
    app = make_app(tmp_path, monkeypatch, client)
    app.session_state.project.current_stage_id = "drafting"
    first = "First paragraph " + "a" * 3900
    second = "Second paragraph " + "b" * 3900
    text = first + "\n\n" + second
    app.session_state["draft"] = {
        "filename": "draft.txt", "kind": "txt", "text": text, "char_count": len(text),
        "word_count": len(text.split()), "truncated": False, "page_limited": False, "sha256": "fixture-2",
    }
    app.run()
    paragraph_picker = next(item for item in app.selectbox if item.key == "draft-paragraph")
    assert paragraph_picker.options[0].startswith("¶1")
    part_picker = next(item for item in app.selectbox if item.key == "draft-part-en")
    part_picker.select(2).run()
    paragraph_picker = next(item for item in app.selectbox if item.key == "draft-paragraph")
    assert paragraph_picker.options[0].startswith("¶2")
    assert not app.exception
    assert any(button.key == "draft-feedback" for button in app.button)
    assert client.messages == []


@pytest.mark.parametrize("stage", ["drafting", "revision", "submission"])
def test_part_feedback_is_available_and_queues_a_request_on_stages_6_to_8(tmp_path, monkeypatch, stage):
    client = FakeClient([["Part feedback."]])
    app = make_app(tmp_path, monkeypatch, client)
    app.session_state.project.current_stage_id = stage
    app.session_state["draft"] = {
        "filename": "draft.txt", "kind": "txt", "text": "A draft paragraph.",
        "char_count": 18, "word_count": 3, "truncated": False, "page_limited": False, "sha256": stage,
    }
    app.run()
    button = next(button for button in app.button if button.key == "draft-feedback")
    assert any("18 characters" in item.value for item in app.caption)
    assert any("request counter reaches 2" in item.value for item in app.caption)
    button.click().run()
    assert not app.exception
    assert len(client.messages) == 1
    assert "A draft paragraph." in client.messages[0][-1]["content"]


def test_preview_escapes_student_markdown_and_keeps_paragraph_gap(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    app.session_state.project.current_stage_id = "drafting"
    app.session_state["draft"] = {
        "filename": "draft.txt", "kind": "txt",
        "text": "# heading *bold* [link](url) <script>x</script>\n\nSecond",
        "char_count": 42, "word_count": 5, "truncated": False, "page_limited": False, "sha256": "markup",
    }
    captured = []
    original = upload_ui.st.markdown

    def capture(value, *args, **kwargs):
        if 'aria-label="Selected part preview"' in value:
            captured.append((value, kwargs))
        return original(value, *args, **kwargs)

    monkeypatch.setattr(upload_ui.st, "markdown", capture)
    app.run()
    assert captured
    preview, kwargs = captured[0]
    assert "# heading *bold* [link](url) &lt;script&gt;x&lt;/script&gt;<br><br>Second" in preview
    assert kwargs.get("unsafe_allow_html") is True


def test_paragraph_copy_never_exceeds_limit_including_boundary_punctuation(monkeypatch):
    state = {}
    monkeypatch.setattr(upload_ui.st, "session_state", state)
    limit = 3000
    # Punctuation at index limit must not produce a copied string of limit + 1.
    upload_ui._copy_paragraph("a" * limit + "." + "b", limit)
    assert len(state["assistant-text"]) <= limit


def test_upload_failure_is_reused_for_same_file_and_retried_for_renamed_file(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    app.session_state.project.current_stage_id = "drafting"
    app.run()
    attempts = []

    def reject(filename, data, _cfg):
        attempts.append((filename, data))
        raise upload_ui.UploadError("upload.error.unreadable")

    monkeypatch.setattr(upload_ui, "extract_text", reject)
    app.file_uploader(key="draft-uploader").set_value(("bad.pdf", b"plain text", "application/pdf")).run()
    assert len(attempts) == 1
    app.file_uploader(key="draft-uploader").set_value(("bad.pdf", b"plain text", "application/pdf")).run()
    assert len(attempts) == 1
    app.file_uploader(key="draft-uploader").set_value(("bad.txt", b"plain text", "text/plain")).run()
    assert len(attempts) == 2
    assert attempts[-1][0] == "bad.txt"
