"""App-level tests keep reference search local and button-triggered."""

from html.parser import HTMLParser

from test_chat import FakeClient, make_app

import mentor.ui.references as references_ui
from mentor.models import ProjectDetails, ReferenceTemplate
from mentor.scholar.base import Paper
from mentor.scholar.search import SearchResult, SourceStatus
from mentor.scholar.structure import Structure


class RenderedHtml(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(value for name, value in attrs if name == "href")

    def handle_data(self, data):
        self.text.append(data)


def rendered_html(app):
    parsed = []
    for element in app.html:
        parser = RenderedHtml()
        parser.feed(element.value)
        parsed.append(parser)
    return parsed


def test_reference_search_is_disabled_for_empty_query_in_english_and_vietnamese(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    assert app.button(key="reference-search").disabled
    assert "Search" in [button.label for button in app.button]
    app.session_state.ui_language = "vi"
    app.run()
    assert app.button(key="reference-search").disabled
    assert "Tìm kiếm" in [button.label for button in app.button]


def test_reference_search_cache_and_template_actions_make_no_llm_calls(tmp_path, monkeypatch):
    llm = FakeClient()
    app = make_app(tmp_path, monkeypatch, llm)
    app.session_state.project.details = ProjectDetails(field="biology", topic="crop health")
    app.run()
    app.text_input(key="reference-query").set_value("crop health biology").run()
    calls = []
    hostile = "Hostile [Read](https://untrusted.example/path)\n\nhttps://untrusted.example/x"
    paper = Paper(
        "fake-paper",
        hostile,
        2024,
        venue="[Read](https://untrusted.example)",
        citations=5,
        link="https://papers.example.test/article",
        license="CC BY",
        abstract="This study explores crop health.",
        sources=("OpenAlex",),
    )
    statuses = {"OpenAlex": SourceStatus(count=1), "CORE": SourceStatus(count=0)}
    app.session_state.project.references = [
        ReferenceTemplate(
            hostile,
            paper.link,
            "License [Read](https://untrusted.example/path)\n\nhttps://untrusted.example/x",
            "DOAJ",
            "summary",
        )
    ]
    monkeypatch.setattr(
        references_ui,
        "search_all",
        lambda query, cfg, **kwargs: calls.append(query) or SearchResult([paper], statuses),
    )
    structure_calls = []

    def fake_structure(*args, **kwargs):
        structure_calls.append(args[0].key)
        return Structure("abstract", [])

    monkeypatch.setattr(references_ui, "structure_for", fake_structure)

    app.button(key="reference-search").click().run()
    assert not app.exception
    assert calls == ["crop health biology"]
    parsed_html = rendered_html(app)
    assert {link for body in parsed_html for link in body.links} == {paper.link}
    rendered_text = "\n".join("".join(body.text) for body in parsed_html)
    assert "OpenAlex: 1" in rendered_text
    assert "CORE: 0" in rendered_text
    collapsed_hostile = " ".join(hostile.split())
    assert collapsed_hostile in rendered_text
    assert "License [Read](https://untrusted.example/path) https://untrusted.example/x" in rendered_text
    assert "untrusted.example" not in " ".join(
        link for body in parsed_html for link in body.links
    )
    app.session_state.project.references = []
    app.run()
    assert any(button.key == "reference-structure-0" for button in app.button)
    app.button(key="reference-search").click().run()
    assert calls == ["crop health biology"]

    app.button(key="reference-structure-0").click().run()
    assert structure_calls == [paper.key]

    app.session_state.ui_language = "vi"
    app.run()
    assert "Tìm kiếm" in [button.label for button in app.button]

    app.button(key="reference-use-0").click().run()
    assert structure_calls == [paper.key]
    assert len(app.session_state.project.references) == 1
    assert app.session_state.project.references[0].title == paper.title
    assert llm.messages == []
    app.session_state.project.references = [
        ReferenceTemplate(f"Saved {index}", f"https://example.test/{index}", "CC", "DOAJ", "summary")
        for index in range(3)
    ]
    app.run()
    assert len(app.session_state.project.references) == 3
    assert app.button(key="reference-use-0").disabled
    app.button(key="reference-template-remove-0").click().run()
    assert len(app.session_state.project.references) == 2
    assert llm.messages == []


def test_failed_reference_search_is_shown_but_same_query_retries(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    app.run()
    app.text_input(key="reference-query").set_value("retry query").run()
    calls = []

    def failed(query, cfg, **kwargs):
        calls.append(query)
        return SearchResult([], {"OpenAlex": SourceStatus(error="timeout")})

    monkeypatch.setattr(references_ui, "search_all", failed)
    app.button(key="reference-search").click().run()
    assert calls == ["retry query"]
    assert "reference_active_search" in app.session_state
    app.button(key="reference-search").click().run()
    assert calls == ["retry query", "retry query"]


def test_successful_reference_search_is_reused_from_cache(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    app.run()
    app.text_input(key="reference-query").set_value("cached query").run()
    calls = []
    monkeypatch.setattr(
        references_ui,
        "search_all",
        lambda query, cfg, **kwargs: calls.append(query)
        or SearchResult([], {"OpenAlex": SourceStatus(count=0)}),
    )
    app.button(key="reference-search").click().run()
    app.button(key="reference-search").click().run()
    assert calls == ["cached query"]


def test_reference_query_uses_setdefault_and_widget_has_no_value_argument():
    import inspect

    source = inspect.getsource(references_ui._render_references_card_body)
    assert 'setdefault("reference-query", query_default)' in source
    query_widget = next(line for line in source.splitlines() if "text_input(t(\"references.query\")" in line)
    assert "value=" not in query_widget
