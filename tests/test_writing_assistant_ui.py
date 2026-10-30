import json

from test_chat import FakeClient, make_app, text_values

from mentor.models import Message


def test_check_apply_dismiss_and_cached_recheck(tmp_path, monkeypatch):
    client = FakeClient()
    client.json_reply = json.dumps({"items": [{
        "kind": "grammar", "original": "are", "fix": "\"is\"", "reason": "Subject agreement",
    }]})
    app = make_app(tmp_path, monkeypatch, client)
    app.text_area(key="assistant-text-en").set_value("This are useful.").run()
    app.button(key="assistant-check").click().run()
    assert not app.exception
    assert len(client.json_calls) == 1
    assert "Subject agreement" in text_values(app)
    app.button(key="assistant-dismiss-0").click().run()
    assert "Subject agreement" not in text_values(app)
    app.button(key="assistant-check").click().run()
    assert len(client.json_calls) == 1
    app.button(key="assistant-apply-0").click().run()
    assert app.session_state["assistant-text"] == "This is useful."
    assert app.text_area(key="assistant-text-en").value == "This is useful."
    assert "Applied" in text_values(app)


def test_no_key_disables_checker(tmp_path, monkeypatch):
    client = FakeClient()
    app = make_app(tmp_path, monkeypatch, client)
    app.text_area(key="assistant-text-en").set_value("A nonempty paragraph.").run()
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    app.run()
    button = next(button for button in app.button if button.key == "assistant-check")
    assert button.disabled
    assert client.json_calls == []


def test_populated_project_details_memory_and_history_do_not_enter_checker_prompt(tmp_path, monkeypatch):
    client = FakeClient()
    app = make_app(tmp_path, monkeypatch, client)
    app.session_state.project.details.field = "PRIVATE FIELD 9df2"
    app.session_state.project.details.topic = "PRIVATE TOPIC c0af"
    app.session_state.project.memory_summary = "PRIVATE MEMORY 8e41"
    app.session_state.project.messages.append(
        Message("user", "PRIVATE HISTORY 027c", app.session_state.project.current_stage_id)
    )
    app.text_area(key="assistant-text-en").set_value("A paragraph to check.").run()
    app.button(key="assistant-check").click().run()
    prompt = str(client.json_calls[0][0])
    private_values = (
        "PRIVATE FIELD 9df2", "PRIVATE TOPIC c0af", "PRIVATE MEMORY 8e41", "PRIVATE HISTORY 027c"
    )
    for private_value in private_values:
        assert private_value not in prompt


def test_vietnamese_labels_keep_model_suggestion_escaped_and_english(tmp_path, monkeypatch):
    client = FakeClient()
    client.json_reply = json.dumps({"items": [{
        "kind": "tone", "original": "<b>bad</b>", "fix": "\"<script>good</script>\"",
        "reason": "Use formal language",
    }]})
    app = make_app(tmp_path, monkeypatch, client)
    app.text_area(key="assistant-text-en").set_value("<b>bad</b>").run()
    app.button(key="assistant-check").click().run()
    app.session_state["ui_language"] = "vi"
    app.run()
    values = text_values(app)
    assert not app.exception
    assert "<script>good</script>" not in values
    assert "&lt;script&gt;good&lt;/script&gt;" in values
    assert "Văn phong học thuật" in values
    assert any(button.label == "Áp dụng" for button in app.button)
    assert "Use formal language" in values
    assert "sk-test-secret" not in values
