import json

from test_chat import FakeClient, make_app


def test_stage_five_apply_bumps_live_editor_revision(tmp_path, monkeypatch):
    client = FakeClient()
    client.json_reply = json.dumps({"items": [{
        "kind": "grammar", "original": "are", "fix": "\"is\"", "reason": "Subject agreement",
    }]})
    app = make_app(tmp_path, monkeypatch, client)
    app.text_area(key="assistant-text-en").set_value("This are useful.").run()
    app.button(key="assistant-check").click().run()
    revision = app.session_state.get("assistant_text_rev", 0)
    app.button(key="assistant-apply-0").click().run()
    assert app.session_state.assistant_text_rev == revision + 1


def test_draft_copy_bumps_live_editor_revision(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    app.session_state.project.current_stage_id = "drafting"
    paragraph = "A copied paragraph from a draft."
    app.session_state["draft"] = {
        "filename": "draft.txt", "kind": "txt", "text": paragraph, "char_count": len(paragraph),
        "word_count": len(paragraph.split()), "truncated": False, "page_limited": False, "sha256": "revision",
    }
    app.run()
    revision = app.session_state.get("assistant_text_rev", 0)
    app.button(key="draft-to-assistant").click().run()
    assert app.session_state.assistant_text_rev == revision + 1
