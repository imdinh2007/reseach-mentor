from test_chat import FakeClient, make_app

import mentor.ui.upload as upload_ui


def test_preloaded_draft_part_picker_and_paragraph_copy(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient([ ["answer"] ]))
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


def test_markdown_and_html_uploads_expose_only_prose_and_copy_plain_text(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    markdown = (
        "# Heading\n\nProse **with emphasis** text.\n\n"
        "| Name | Value |\n| --- | --- |\n| a | b |"
    )
    app.file_uploader(key="draft-uploader").set_value(("draft.md", markdown.encode(), "text/markdown")).run()
    assert not app.exception
    picker = next(item for item in app.selectbox if item.key == "draft-paragraph")
    assert len(picker.options) == 1
    assert picker.options[0].startswith("¶1")
    app.button(key="draft-to-assistant").click().run()
    assert app.session_state["assistant-text"] == "Prose with emphasis text."

    html = "<article><h1>Heading</h1><p>HTML prose survives.</p></article>"
    app.file_uploader(key="draft-uploader").set_value(("draft.html", html.encode(), "text/html")).run()
    assert not app.exception
    picker = next(item for item in app.selectbox if item.key == "draft-paragraph")
    assert len(picker.options) == 1 and picker.options[0].startswith("¶1")


def test_picker_does_not_expose_blank_line_list_continuation(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    source = "- First paragraph.\n\n  Continuation."
    app.file_uploader(key="draft-uploader").set_value(
        ("draft.md", source.encode(), "text/markdown")
    ).run()
    assert not app.exception
    assert not any(item.key == "draft-paragraph" for item in app.selectbox)
    assert any("no prose paragraphs" in item.value.lower() for item in app.info)


def test_table_only_upload_preview_and_feedback_payload_keep_structure(tmp_path, monkeypatch):
    client = FakeClient([["Feedback reply."]])
    app = make_app(tmp_path, monkeypatch, client)
    table = "| Item | Result |\n| --- | --- |\n| A | 2 |"
    app.file_uploader(key="draft-uploader").set_value(("table.md", table.encode(), "text/markdown")).run()
    assert not app.exception
    assert any("| Item | Result |" in item.value for item in app.markdown)
    assert any("no prose paragraphs" in item.value.lower() for item in app.info)
    app.button(key="draft-feedback").click().run()
    assert not app.exception and len(client.messages) == 1
    assert "| Item | Result |" in client.messages[0][-1]["content"]


def test_part_change_scopes_paragraphs_and_feedback_uses_selected_part(tmp_path, monkeypatch):
    client = FakeClient([["Feedback reply."]])
    app = make_app(tmp_path, monkeypatch, client)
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
    assert paragraph_picker.options[0].startswith("¶1")
    app.button(key="draft-feedback").click().run()
    assert not app.exception
    assert len(client.messages) == 1
    assert "Second paragraph" in client.messages[0][-1]["content"]
    assert "First paragraph" not in client.messages[0][-1]["content"]


def test_preview_escapes_student_markdown_and_keeps_paragraph_gap(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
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
    assert "Second" in preview
    assert "# heading" in preview and "&lt;script&gt;" in preview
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
