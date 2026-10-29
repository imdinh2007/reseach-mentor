from html import escape
from pathlib import Path

from streamlit.testing.v1 import AppTest

from mentor.ui.cards import progress_ring_svg


def test_progress_ring_clamps_and_escapes() -> None:
    svg = progress_ring_svg(120, '<Guest & "Friend">')
    assert "100%" in svg
    assert escape('<Guest & "Friend">') in svg
    assert progress_ring_svg(-4, "Progress").count("0%") >= 1


def test_app_runs_without_key_and_stage_button_works(monkeypatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(app_path).run()
    assert not app.exception
    assert any("Research mentor chat" in item.value for item in app.markdown)
    assert any("DEEPSEEK_API_KEY" in item.value for item in app.markdown)
    assistant_title = next(item.value for item in app.markdown if "Writing assistant" in item.value)
    assert ":material" not in assistant_title
    summary_text = " ".join(item.value for item in app.markdown)
    assert all(label in summary_text for label in ("Field", "Topic", "Level", "Target journal", "Deadline"))
    assert "Not set yet" in summary_text
    app.button(key="stage-literature_review").click().run()
    assert not app.exception
    assert any("Stage 3 · Literature review" in item.value for item in app.markdown)
