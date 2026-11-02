"""Guide content stays valid, escaped, bilingual and free of model calls."""
# ruff: noqa: E501
from __future__ import annotations

import ast
import copy
import json
import re
from dataclasses import replace
from pathlib import Path

from streamlit.testing.v1 import AppTest

from mentor.guide.content import MOCK_IDS, load_guide, resolve_topic, validate_guide
from mentor.i18n import LANGUAGES, STRINGS, translate
from mentor.textsafe import markdown_escape
from mentor.ui.guide import MOCK_RENDERERS, _esc

ROOT = Path(__file__).resolve().parents[1]


def raw_guide():
    return json.loads((ROOT / "data/guide/guide.json").read_text(encoding="utf-8"))


def test_real_guide_has_twelve_topics_in_order_and_validates():
    raw = raw_guide()
    assert validate_guide(raw) == []
    guide = load_guide()
    assert [topic.id for topic in guide.topics] == [
        "start", "stages", "chat", "writing", "draft", "references", "methods",
        "gym", "progress", "costs", "privacy", "faq",
    ]
    assert MOCK_IDS == tuple(MOCK_RENDERERS)
    assert all(2 <= len(topic.sections) <= 7 for topic in guide.topics)


def test_validator_reports_common_bad_fixtures():
    original = raw_guide()

    def broken(change):
        value = copy.deepcopy(original)
        change(value)
        return "\n".join(validate_guide(value))

    assert "duplicate topic id" in broken(lambda x: x["topics"].append(copy.deepcopy(x["topics"][0])))
    assert "duplicate section id" in broken(
        lambda x: x["topics"][0]["sections"].append(copy.deepcopy(x["topics"][0]["sections"][0]))
    )
    assert ".vi must be non-empty" in broken(
        lambda x: x["topics"][0]["title"].update(vi=" ")
    )
    assert "equal length" in broken(
        lambda x: x["topics"][0]["sections"][0]["steps"]["vi"].pop()
    )
    assert ".cost is invalid" in broken(
        lambda x: x["topics"][0]["sections"][0].update(cost="cheap")
    )
    assert ".example is unknown" in broken(
        lambda x: x["topics"][0]["sections"][0].update(example="missing")
    )
    assert ".try.page is invalid" in broken(
        lambda x: x["topics"][0]["sections"][0].__setitem__("try", {"page": "other"})
    )
    assert ".try.stage is invalid" in broken(
        lambda x: x["topics"][0]["sections"][0].__setitem__("try", {"page": "mentor", "stage": "bad"})
    )
    assert ".try.mode is invalid" in broken(
        lambda x: x["topics"][0]["sections"][0].__setitem__("try", {"page": "mentor", "stage": "methodology", "mode": "bad"})
    )
    assert ".try.mode is invalid" in broken(
        lambda x: x["topics"][0]["sections"][0].__setitem__("try", {"page": "gym", "mode": "chooser"})
    )
    assert "invalid topic id" in broken(lambda x: x["topics"][0].update(id="Bad_ID"))
    assert "invalid section id" in broken(lambda x: x["topics"][0]["sections"][0].update(id="bad id"))
    assert ".steps.en[0] must be non-empty" in broken(
        lambda x: x["topics"][0]["sections"][0]["steps"]["en"].__setitem__(0, " ")
    )
    assert ".notes.vi[0] must be non-empty" in broken(
        lambda x: x["topics"][0]["sections"][0]["notes"]["vi"].__setitem__(0, "")
    )
    assert ".steps.en must contain 2-8 lines" in broken(
        lambda x: x["topics"][0]["sections"][0]["steps"]["en"].clear()
    )
    assert ".notes.vi must contain 1-5 lines" in broken(
        lambda x: x["topics"][0]["sections"][0]["notes"]["vi"].extend(["extra"] * 5)
    )


def test_validator_enforces_section_count_limits():
    raw = raw_guide()
    one = copy.deepcopy(raw)
    one["topics"][0]["sections"] = one["topics"][0]["sections"][:1]
    assert any("2-7 sections" in problem for problem in validate_guide(one))
    eight = copy.deepcopy(raw)
    extra = []
    for index in range(8):
        section = copy.deepcopy(eight["topics"][0]["sections"][0])
        section["id"] = f"extra-{index}"
        extra.append(section)
    eight["topics"][0]["sections"] = extra
    assert any("2-7 sections" in problem for problem in validate_guide(eight))


def test_no_step_or_note_is_repeated_across_sections():
    # Catches copy-pasted filler such as a generic "Review the result before continuing." line.
    for lang in ("en", "vi"):
        seen: dict[str, str] = {}
        for topic in load_guide().topics:
            for section in topic.sections:
                for line in (*section.steps[lang], *section.notes[lang]):
                    key = " ".join(line.casefold().split())
                    assert key not in seen, f"{lang}: {section.id} repeats a line from {seen[key]}: {line}"
                    seen[key] = section.id


def test_cost_badges_match_what_the_features_do():
    sections = {section.id: section for topic in load_guide().topics for section in topic.sections}
    # Grammar in the live check is a batched model call, so the badge must not say free.
    assert sections["live-check"].cost == "call"
    assert sections["cost-live"].cost == "call"
    assert sections["paragraph-check"].cost == "call"
    assert sections["strict-review"].cost == "chat"
    strict_notes = " ".join(sections["strict-review"].notes["en"])
    assert "request counter reaches 15" in strict_notes and "exactly 1 call" in strict_notes
    assert sections["gym-drill"].cost == "call"
    chat_topic = next(topic for topic in load_guide().topics if topic.id == "chat")
    assert {section.cost for section in chat_topic.sections} == {"chat"}
    # Sections built from local tools stay free; their notes name the one optional call.
    for section_id in ("stage-pair-12", "stage-7", "methods-survey", "methods-qual", "gym-daily"):
        assert sections[section_id].cost == "free"
        assert "1 AI call" in " ".join(sections[section_id].notes["en"])


def _label_patterns(lang):
    patterns = []
    for value in STRINGS[lang].values():
        parts = re.split(r"\{[a-z_]+\}", re.sub(r"</?code>", "", value))
        if len(parts) < 2 or len("".join(parts).strip()) < 4:
            continue  # plain labels are matched as text; bare "{name}" templates would match anything
        patterns.append(re.compile(".*?".join(re.escape(part) for part in parts), re.S))
    return patterns


def test_quoted_interface_labels_exist_in_the_interface():
    # Text in curly quotes renders as an interface-label chip, so it must match a real label
    # (or a filled-in template, or the start of a longer message when it ends with "…").
    data = "".join(
        (ROOT / "data/stages" / name).read_text(encoding="utf-8")
        for name in ("workspace.json", "reviewer_checklist.json", "declarations.json")
    )
    literals = {"(reply interrupted)"}  # literal suffix added in mentor/ui/chat.py
    for lang in ("en", "vi"):
        values = "\n".join([*STRINGS[lang].values(), *LANGUAGES.values(), data])
        patterns = _label_patterns(lang)
        for topic in load_guide().topics:
            for section in topic.sections:
                for line in (*section.steps[lang], *section.notes[lang]):
                    for label in re.findall(r"“([^“”]+)”", line):
                        plain = label.strip("… ").removeprefix("· ")
                        ok = (
                            label in literals
                            or plain in values
                            or any(pattern.fullmatch(label.replace("…", "")) for pattern in patterns)
                        )
                        assert ok, f"{lang} {section.id}: “{label}” is not an interface label"


def test_all_mocks_are_static_and_content_is_escaped():
    for renderer in MOCK_RENDERERS.values():
        html = renderer()
        assert "<script" not in html.lower()
        assert "javascript:" not in html.lower()
    escaped = _esc("<b>unsafe</b> [x](http://e)")
    assert "<b>" not in escaped
    assert "<a href=\"http://e\"" not in escaped
    assert "&lt;b&gt;" in escaped


def test_rendered_guide_escapes_malicious_content(monkeypatch):
    import mentor.ui.guide as guide_ui

    guide = load_guide()
    first_topic = guide.topics[0]
    first_section = first_topic.sections[0]
    hostile = '<script>alert("x")</script> [bad](javascript:alert(1))'
    hostile_title = '![x](https://example.org/image.png)'
    changed_section = replace(
        first_section,
        steps={**first_section.steps, "en": (hostile, *first_section.steps["en"][1:])},
    )
    changed_topic = replace(
        first_topic,
        title={**first_topic.title, "en": hostile_title},
        sections=(changed_section, *first_topic.sections[1:]),
    )
    changed_guide = replace(guide, topics=(changed_topic, *guide.topics[1:]))
    monkeypatch.setattr(guide_ui, "load_guide", lambda: changed_guide)
    app = run_app()
    html = "\n".join(item.proto.body for item in app.get("html"))
    assert "<script>alert" not in html
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in html
    assert 'href="javascript:' not in html
    assert any(button.label == markdown_escape(hostile_title) for button in app.button)


def test_resolve_topic_falls_back_to_first():
    guide = load_guide()
    assert resolve_topic("methods", guide) == "methods"
    assert resolve_topic("unknown", guide) == "start"
    assert resolve_topic(None, guide) == "start"


def test_workspace_tabs_are_mentioned_in_guide_steps_or_notes():
    stages = {topic.id: topic for topic in load_guide().topics if topic.id == "stages"}
    stage_sections = {
        "topic_gap": "stage-pair-12", "research_questions": "stage-pair-12",
        "literature_review": "stage-3", "methodology": "stage-45", "outline": "stage-45",
        "drafting": "stage-6", "revision": "stage-7", "submission": "stage-8",
    }
    source_by_stage = {
        "topic_gap": "topic_gap", "research_questions": "research_questions",
        "literature_review": "literature_review", "methodology": "methodology",
        "outline": "outline", "drafting": "drafting", "revision": "revision",
        "submission": "submission",
    }

    def declared_tab_labels(module):
        tree = ast.parse((ROOT / "mentor/ui/stage_work" / f"{module}.py").read_text(encoding="utf-8"))
        found = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != "tabs":
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Name):
                assignments = [
                    child.value
                    for child in ast.walk(tree)
                    if isinstance(child, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == arg.id for target in child.targets)
                    and child.lineno < node.lineno
                ]
                assignments.extend(
                    child.value
                    for child in ast.walk(tree)
                    if isinstance(child, ast.AnnAssign)
                    and isinstance(child.target, ast.Name)
                    and child.target.id == arg.id
                    and child.value is not None
                    and child.lineno < node.lineno
                )
                assert assignments, f"could not resolve {arg.id} in {module} st.tabs"
                arg = max(assignments, key=lambda expression: expression.lineno)
            literals = [item.value for item in ast.walk(arg) if isinstance(item, ast.Constant) and isinstance(item.value, str)]
            prefixes = [item for item in literals if item.endswith((".", "_"))]
            found.update(item for item in literals if item in STRINGS["en"])
            for prefix in prefixes:
                found.update(key for key in STRINGS["en"] if key.startswith(prefix))
        return found

    sections = {section.id: section for section in stages["stages"].sections}
    for stage, module in source_by_stage.items():
        labels = declared_tab_labels(module)
        assert labels, f"no tab labels discovered for {stage} ({module})"
        section = sections[stage_sections[stage]]
        for lang in ("en", "vi"):
            covered = " ".join((*section.steps[lang], *section.notes[lang]))
            for key in labels:
                label = translate(lang, key)
                assert label in covered, f"{lang} {stage} tab missing from Guide: {key}"


def run_app(language="en", page="mentor/pages/guide.py"):
    app = AppTest.from_file(ROOT / "app.py", default_timeout=30)
    app.session_state["ui_language"] = language
    app.run()
    app.switch_page(page).run()
    return app


def test_guide_page_loads_in_both_languages_and_has_no_untranslated_keys():
    for lang in ("en", "vi"):
        app = run_app(lang)
        for topic in load_guide().topics:
            app.query_params["topic"] = topic.id
            app.run()
            assert not app.exception
            text = "\n".join(str(item.value) for item in app.markdown) + "\n".join(
                item.proto.body for item in app.get("html")
            )
            assert "guide." not in text and "nav." not in text
            assert translate(lang, "nav.guide") in text
            assert topic.sections[0].title[lang] in text


def test_topic_query_param_and_selection_stay_in_sync():
    app = run_app()
    app.query_params["topic"] = "methods"
    app.run()
    assert app.query_params["topic"] == "methods"
    assert app.session_state["guide-topic-select"] == "methods"
    app.query_params["topic"] = "not-a-topic"
    app.run()
    assert app.query_params["topic"] == "start"
    app.button(key="guide-topic-methods").click().run()
    assert app.query_params["topic"] == "methods"
    app.selectbox(key="guide-topic-select").select("chat").run()
    assert app.query_params["topic"] == "chat"
    app.selectbox(key="ui_language").select("vi").run()
    assert app.query_params["topic"] == "chat"


def test_try_it_sets_routing_state_and_hint_is_session_dismissible(monkeypatch):
    switched = []
    import streamlit as st

    monkeypatch.setattr(st, "switch_page", lambda page: switched.append(page))
    app = run_app(page="mentor/pages/mentor.py")
    assert any(button.key == "guide-hint-open" for button in app.button)
    app.button(key="guide-hint-hide").click().run()
    assert app.session_state["guide_hint_hidden"]
    visited = run_app(page="mentor/pages/mentor.py")
    visited.switch_page("mentor/pages/guide.py").run()
    assert visited.session_state["guide_hint_hidden"]
    assert not any(button.key == "guide-hint-open" for button in visited.button)
    app = run_app(page="mentor/pages/guide.py")
    assert app.session_state["guide_hint_hidden"]
    for lang in ("en", "vi"):
        app = run_app(lang)
        app.query_params["topic"] = "stages"
        app.run()
        app.button(key="guide-try-stage-pair-12").click().run()
        assert app.session_state.project.current_stage_id == "topic_gap"
        assert switched[-1] == "mentor/pages/mentor.py"
        app.switch_page("mentor/pages/mentor.py").run()
        assert not app.exception
        assert app.session_state.project.current_stage_id == "topic_gap"
        assert any(tab.label == translate(lang, "workspace.topic_tab.topic") for tab in app.tabs)

        app = run_app(lang)
        app.query_params["topic"] = "methods"
        app.run()
        app.button(key="guide-try-methods-power").click().run()
        assert app.session_state["methods-area"] == "quant"
        assert app.session_state["methods-mode-quant"] == "power"
        app.switch_page("mentor/pages/mentor.py").run()
        assert not app.exception
        assert app.session_state["sw-methodology-tab"] == translate(lang, "sw4.tab_lab")
        assert any(tab.label == translate(lang, "sw4.tab_lab") for tab in app.tabs)
        assert app.segmented_control(key="methods-area").value == "quant"
        assert app.segmented_control(key="methods-mode-quant").value == "power"

        app = run_app(lang)
        app.query_params["topic"] = "gym"
        app.run()
        app.button(key="guide-try-gym-daily").click().run()
        assert switched[-1] == "mentor/pages/gym.py"
        app.switch_page("mentor/pages/gym.py").run()
        assert not app.exception
        assert app.segmented_control(key="gym-mode").value == "daily"


def test_guide_load_and_topic_changes_do_not_construct_an_llm_client(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Guide must not call or construct an LLM client")

    monkeypatch.setattr("mentor.ui.llm_session.get_session_client", forbidden)
    monkeypatch.setattr("streamlit.switch_page", lambda page: None)
    for lang in ("en", "vi"):
        app = run_app(lang)
        for topic in load_guide().topics:
            app.query_params["topic"] = topic.id
            app.run()
            assert not app.exception
            app.selectbox(key="guide-topic-select").select(topic.id).run()
            app.run()
            assert not app.exception
        for topic in load_guide().topics:
            for section in topic.sections:
                if section.try_target is None:
                    continue
                app = run_app(lang)
                app.query_params["topic"] = topic.id
                app.run()
                app.button(key=f"guide-try-{section.id}").click().run()
                assert not app.exception


def test_navigation_lists_guide_last_and_hint_controls_are_translated():
    app = run_app(page="mentor/pages/mentor.py")
    titles = [page.title for page in app._pages.values()] if hasattr(app, "_pages") else []
    if titles:
        assert titles == ["Mentor", "Writing Gym", "My progress", "Guide"]
    assert translate("en", "guide.hide") == "Hide"
    assert translate("vi", "guide.hide") == "Ẩn"
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    # The hosted-only Admin page is intentionally outside the workspace tab inventory.
    page_lines = [line.strip() for line in source.splitlines() if "st.Page(" in line and "pages/admin.py" not in line]
    assert [line.split('"')[1] for line in page_lines] == [
        "mentor/pages/mentor.py", "mentor/pages/gym.py",
        "mentor/pages/progress.py", "mentor/pages/guide.py",
    ]

