"""Student-facing worksheets for stage 1; all checks and queries run locally."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date
from html import escape
from uuid import uuid4

import streamlit as st

from mentor.config import has_api_key, scholar_keys
from mentor.i18n import level_label, t
from mentor.llm.client import LLMError
from mentor.scholar.base import usable_url
from mentor.scholar.search import search_all, search_cache_key
from mentor.stages_work.content import load_gap_types
from mentor.stages_work.keywords import build_query, simple_query
from mentor.stages_work.suggest import SuggestError, suggest_gap_angles
from mentor.stages_work.topic import build_gap_statement, check_gap_statement, check_topic
from mentor.ui.llm_session import get_session_client


def _data(project):
    return project.stage_work.setdefault("topic_gap", {})


def _save(project, field: str, key: str) -> None:
    _data(project)[field] = st.session_state.get(key, "")


def _build_topic(project, cfg) -> None:
    data = _data(project)
    angle, sub_area = data.get("angle", "").strip(), data.get("sub_area", "").strip()
    topic = f"{angle} of {sub_area}" if angle and sub_area else angle or sub_area
    if data.get("population", "").strip():
        topic += f" among {data['population'].strip()}"
    if data.get("context", "").strip():
        topic += f" in {data['context'].strip()}"
    key = "sw-topic_gap-focused_topic"
    if len(topic) > cfg.stages.statement_chars:
        st.session_state["sw-topic-generated-error"] = True
        return
    data["focused_topic"] = topic
    st.session_state[key] = topic


def _append_concept(project):
    _data(project).setdefault("concepts", []).append({"id": uuid4().hex, "main": "", "synonyms": []})


def _append_synonym(project, cid):
    concept = next((row for row in _data(project).get("concepts", []) if row.get("id") == cid), None)
    if concept is not None:
        concept.setdefault("synonyms", []).append({"id": uuid4().hex, "text": ""})


def _save_concept(project, cid, field, key):
    concept = next((row for row in _data(project).get("concepts", []) if row.get("id") == cid), None)
    if concept is not None:
        concept[field] = st.session_state.get(key, "")


def _save_synonym(project, cid, ident, key):
    concept = next((row for row in _data(project).get("concepts", []) if row.get("id") == cid), None)
    synonym = (
        next((row for row in concept.setdefault("synonyms", []) if row.get("id") == ident), None)
        if concept
        else None
    )
    if synonym is not None:
        synonym["text"] = st.session_state.get(key, "")


def _remove_synonym(project, cid, ident):
    concept = next((row for row in _data(project).get("concepts", []) if row.get("id") == cid), None)
    if concept is not None:
        concept["synonyms"] = [row for row in concept.setdefault("synonyms", []) if row.get("id") != ident]


def _remove_concept(project, cid):
    data = _data(project)
    data["concepts"] = [concept for concept in data.get("concepts", []) if concept.get("id") != cid]


def _keep_idea(project, cfg, idea):
    ideas = _data(project).setdefault("ideas", [])
    if any(row.get("angle", "").casefold() == idea["angle"].casefold() for row in ideas):
        return
    if len(ideas) >= cfg.stages.max_ideas:
        return
    ideas.append({"id": uuid4().hex, "angle": idea["angle"], "gap_type": idea["gap_type"]})


def _remove_idea(project, ident):
    data = _data(project)
    data["ideas"] = [idea for idea in data.get("ideas", []) if idea.get("id") != ident]


def _choose_gap(project, gap_type):
    _data(project)["gap_type"] = gap_type


def _add_manual_note(project):
    _data(project).setdefault("gap_notes", []).append(
        {"id": uuid4().hex, "title": "", "url": "", "doi": "", "year": "", "missing": ""}
    )


def _remove_note(project, ident):
    data = _data(project)
    data["gap_notes"] = [note for note in data.get("gap_notes", []) if note.get("id") != ident]


def _save_note_field(project, ident, field, key):
    note = next((row for row in _data(project).get("gap_notes", []) if row.get("id") == ident), None)
    if note is not None:
        note[field] = st.session_state.get(key, "")


def _add_paper_note(project, cfg, paper):
    notes = _data(project).setdefault("gap_notes", [])
    if len(notes) >= cfg.stages.max_gap_notes:
        st.session_state["sw-note-cap-hit"] = True
        return
    notes.append(
        {
            "id": uuid4().hex,
            "title": paper.title[:500],
            "url": paper.link,
            "doi": paper.doi[:200],
            "year": str(paper.year or ""),
            "missing": "",
        }
    )


def _save_significance(project, field, key):
    _data(project).setdefault("significance", {})[field] = bool(st.session_state.get(key, False))


def _save_significance_note(project, field, key):
    _data(project).setdefault("significance", {})[f"{field}_note"] = st.session_state.get(key, "")


def _build_gap_statement(project, cfg):
    data = _data(project)
    slots = {**data, "context": data.get("gap_context", "")}
    statement = build_gap_statement(slots)
    key = "sw-topic_gap-gap_statement"
    if len(statement) > cfg.stages.statement_chars:
        st.session_state["sw-gap-generated-error"] = True
        return
    data["gap_statement"] = statement
    st.session_state[key] = statement


def _text(project, field: str, label: str, *, area: bool = False, cap: int = 300):
    key = f"sw-topic_gap-{field}"
    st.session_state.setdefault(key, _data(project).get(field, ""))
    widget = st.text_area if area else st.text_input
    widget(label, key=key, max_chars=cap, on_change=_save, args=(project, field, key))


def _topic(project, cfg):
    data = _data(project)
    for field, label in (
        ("broad_area", "workspace.broad_area"),
        ("sub_area", "workspace.sub_area"),
        ("population", "workspace.population"),
        ("context", "workspace.context"),
        ("angle", "workspace.angle"),
    ):
        _text(project, field, t(label), cap=cfg.stages.slot_chars)
    st.button(t("workspace.build_topic"), key="sw-build-topic", on_click=_build_topic, args=(project, cfg))
    if st.session_state.pop("sw-topic-generated-error", False):
        st.error(t("workspace.generated_too_long"))
    _text(project, "focused_topic", t("workspace.focused_topic"), area=True, cap=cfg.stages.statement_chars)
    data = _data(project)
    if data.get("focused_topic", "").strip():
        for issue in check_topic(data.get("focused_topic", ""), data):
            st.warning(f"{t(issue.message_key)} — {t(issue.hint_key)}")


def _keywords(project, cfg):
    data = _data(project)
    concepts = data.setdefault("concepts", [])
    for index, concept in enumerate(concepts):
        cid = concept.get("id", str(index))
        key = f"sw-concept-{cid}-main"
        st.session_state.setdefault(key, concept.get("main", ""))
        st.text_input(
            t("workspace.main_term"),
            key=key,
            max_chars=cfg.stages.term_chars,
            on_change=_save_concept,
            args=(project, cid, "main", key),
        )
        synonyms = concept.setdefault("synonyms", [])
        st.button(
            t("workspace.remove_concept"),
            key=f"sw-concept-{cid}-remove",
            on_click=_remove_concept,
            args=(project, cid),
        )
        for synonym in synonyms:
            sid = synonym["id"]
            skey = f"sw-concept-{cid}-syn-{sid}"
            st.session_state.setdefault(skey, synonym.get("text", ""))
            st.text_input(
                t("workspace.synonym"),
                key=skey,
                max_chars=cfg.stages.term_chars,
                on_change=_save_synonym,
                args=(project, cid, sid, skey),
            )
            st.button(
                t("workspace.remove_synonym"),
                key=f"sw-concept-{cid}-remove-syn-{sid}",
                on_click=_remove_synonym,
                args=(project, cid, sid),
            )
        st.button(
            t("workspace.add_synonym"),
            key=f"sw-concept-{cid}-add-synonym",
            on_click=_append_synonym,
            args=(project, cid),
            disabled=len(synonyms) >= cfg.stages.max_synonyms,
        )
    st.button(
        t("workspace.add_concept"),
        key="sw-add-concept",
        on_click=_append_concept,
        args=(project,),
        disabled=len(concepts) >= cfg.stages.max_concepts,
    )
    syntax = st.selectbox(
        t("workspace.syntax"), ["scopus", "wos", "scholar", "openalex"], key="sw-query-syntax"
    )
    query = build_query(concepts, syntax)
    if query:
        st.code(query)
        if syntax == "scholar" and len(query) > 256:
            st.caption(t("workspace.scholar_limit"))
        if syntax in {"scholar", "openalex"} and any(
            "*" in str(s.get("text", "") if isinstance(s, dict) else s)
            for c in concepts
            for s in [c.get("main", ""), *c.get("synonyms", [])]
        ):
            st.caption(t("workspace.wildcard_note"))
    else:
        st.caption(t("workspace.add_keywords"))


def _gap_finder(project, cfg):
    data = _data(project)
    st.caption(t("workspace.gap_source"))
    for item in load_gap_types():
        language = st.session_state.get("ui_language", "en")
        title = item["title_vi"] if language == "vi" else item["title"]
        with st.expander(title):
            st.write(item["definition_vi"] if language == "vi" else item["definition"])
            st.caption(item["example_vi"] if language == "vi" else item["example"])
            st.caption(item["question_vi"] if language == "vi" else item["question"])
            st.button(
                t("workspace.choose_gap"),
                key=f"sw-gap-type-{item['id']}",
                on_click=_choose_gap,
                args=(project, item["id"]),
            )
    if data.get("gap_type"):
        st.caption(
            t(
                "workspace.selected_gap",
                title=next(
                    (
                        x["title_vi"] if st.session_state.get("ui_language") == "vi" else x["title"]
                        for x in load_gap_types()
                        if x["id"] == data["gap_type"]
                    ),
                    "",
                ),
            )
        )
    st.caption(t("workspace.search_later"))
    concepts = data.get("concepts", [])
    query = simple_query(concepts)
    if not query:
        st.info(t("workspace.gap_search_placeholder"))
    search_clicked = st.button(t("workspace.search_papers"), key="sw-find-papers", disabled=not query)
    keys = scholar_keys(cfg)
    from_year = date.today().year - cfg.scholar.recent_years
    if search_clicked:
        cache_key = search_cache_key(query, from_year, keys)
        cache = st.session_state.setdefault("reference_search_cache", OrderedDict())
        if cache_key not in cache:
            with st.spinner(t("workspace.searching_papers")):
                cache[cache_key] = search_all(query, cfg, keys=keys, today=date.today())
            while len(cache) > cfg.scholar.cache_entries:
                cache.popitem(last=False)
        st.session_state["topic_gap_search_active"] = cache_key
    result = st.session_state.get("reference_search_cache", {}).get(
        st.session_state.get("topic_gap_search_active")
    )
    if result:
        if not result.papers:
            st.caption(t("workspace.no_papers"))
        notes = data.setdefault("gap_notes", [])
        noted = {note.get("url") for note in notes}
        for index, paper in enumerate(result.papers):
            if usable_url(paper.link):
                link = (
                    f'<a href="{escape(paper.link, quote=True)}" target="_blank" '
                    f'rel="noopener noreferrer">{escape(paper.title)}</a>'
                )
                st.markdown(
                    link,
                    unsafe_allow_html=True,
                )
            else:
                st.text(paper.title)
            st.caption(" · ".join(part for part in (str(paper.year or ""), paper.venue) if part))
            if paper.link not in noted:
                st.button(
                    t("workspace.add_paper_note"),
                    key=f"sw-note-paper-{index}",
                    on_click=_add_paper_note,
                    args=(project, cfg, paper),
                    disabled=len(notes) >= cfg.stages.max_gap_notes,
                )
    notes = data.setdefault("gap_notes", [])
    st.button(
        t("workspace.add_manual_note"),
        key="sw-add-manual-note",
        on_click=_add_manual_note,
        args=(project,),
        disabled=len(notes) >= cfg.stages.max_gap_notes,
    )
    for index, note in enumerate(list(notes)):
        nid = note.get("id", str(index))
        title_key = f"sw-note-title-{nid}"
        url_key = f"sw-note-url-{nid}"
        doi_key = f"sw-note-doi-{nid}"
        year_key = f"sw-note-year-{nid}"
        st.session_state.setdefault(title_key, note.get("title", ""))
        st.session_state.setdefault(url_key, note.get("url", ""))
        st.session_state.setdefault(doi_key, note.get("doi", ""))
        st.session_state.setdefault(year_key, note.get("year", ""))
        st.text_input(
            t("workspace.paper_title"),
            key=title_key,
            max_chars=500,
            on_change=_save_note_field,
            args=(project, nid, "title", title_key),
        )
        st.text_input(
            t("workspace.paper_url"),
            key=url_key,
            max_chars=500,
            on_change=_save_note_field,
            args=(project, nid, "url", url_key),
        )
        st.text_input(
            t("workspace.paper_doi"),
            key=doi_key,
            max_chars=200,
            on_change=_save_note_field,
            args=(project, nid, "doi", doi_key),
        )
        st.text_input(
            t("workspace.paper_year"),
            key=year_key,
            max_chars=4,
            on_change=_save_note_field,
            args=(project, nid, "year", year_key),
        )
        key = f"sw-note-{nid}"
        st.session_state.setdefault(key, note.get("missing", ""))
        st.text_area(
            t("workspace.missing_note"),
            key=key,
            max_chars=cfg.stages.note_chars,
            on_change=_save_note_field,
            args=(project, nid, "missing", key),
        )
        st.button(
            t("workspace.remove_note"),
            key=f"sw-remove-note-{nid}",
            on_click=_remove_note,
            args=(project, nid),
        )
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    if not has_api_key(cfg, provider):
        st.caption(t("workspace.suggest_needs_key"))
    if st.button(
        t("workspace.suggest_angles"), key="sw-suggest-angles", disabled=not has_api_key(cfg, provider)
    ):
        try:
            topic = data.get("focused_topic") or project.details.topic
            result = suggest_gap_angles(
                get_session_client(cfg),
                topic=topic,
                field=project.details.field,
                level=level_label(project.details.level) if project.details.level else "",
                main_terms=[
                    item.get("main", "") for item in data.get("concepts", []) if isinstance(item, dict)
                ],
                language=st.session_state.get("ui_language", "en"),
                cfg=cfg,
                cache=st.session_state.setdefault("stage_suggest_cache", OrderedDict()),
            )
            st.session_state["sw-gap-ideas"] = result
        except (SuggestError, LLMError):
            st.error(t("workspace.suggest_error"))
    if st.session_state.get("sw-gap-ideas"):
        st.caption(t("workspace.ideas_not_facts"))
        at_capacity = len(data.get("ideas", [])) >= cfg.stages.max_ideas
        if at_capacity:
            st.caption(t("workspace.idea_cap"))
        for index, idea in enumerate(st.session_state.get("sw-gap-ideas", [])):
            st.text(f"{idea['angle']} · {idea['how_to_verify']}")
            st.button(
                t("workspace.keep_idea"),
                key=f"sw-keep-idea-{index}",
                on_click=_keep_idea,
                args=(project, cfg, idea),
                disabled=at_capacity,
            )
    for idea in list(data.get("ideas", [])):
        st.text(idea["angle"])
        st.button(
            t("workspace.remove_idea"),
            key=f"sw-remove-idea-{idea['id']}",
            on_click=_remove_idea,
            args=(project, idea["id"]),
        )


def _gap_statement(project, cfg):
    data = _data(project)
    for field, label in (
        ("known", "workspace.known"),
        ("unknown", "workspace.unknown"),
        ("gap_context", "workspace.context"),
        ("why", "workspace.why"),
    ):
        _text(project, field, t(label), area=True, cap=cfg.stages.slot_chars)
        st.caption(t(f"workspace.gap_hint.{field}"))
    st.button(
        t("workspace.build_statement"), key="sw-build-gap", on_click=_build_gap_statement, args=(project, cfg)
    )
    if st.session_state.pop("sw-gap-generated-error", False):
        st.error(t("workspace.generated_too_long"))
    _text(project, "gap_statement", t("workspace.gap_statement"), area=True, cap=cfg.stages.statement_chars)
    slots = {**data, "context": data.get("gap_context", "")}
    if data.get("gap_statement", "").strip():
        for issue in check_gap_statement(data.get("gap_statement", ""), slots):
            st.warning(f"{t(issue.message_key)} — {t(issue.hint_key)}")


def _significance(project, cfg):
    data = _data(project).setdefault("significance", {})
    for field in ("benefit", "change", "now"):
        key = f"sw-significance-{field}"
        st.session_state.setdefault(key, bool(data.get(field, False)))
        st.checkbox(
            t(f"workspace.significance.{field}"),
            key=key,
            on_change=_save_significance,
            args=(project, field, key),
        )
        note_key = f"sw-significance-note-{field}"
        st.session_state.setdefault(note_key, data.get(f"{field}_note", ""))
        st.text_input(
            t("workspace.significance.note"),
            key=note_key,
            max_chars=cfg.stages.note_chars,
            on_change=_save_significance_note,
            args=(project, field, note_key),
        )


def render_topic_gap(project, cfg) -> None:
    """Render stage 1's five local worksheet tabs."""
    tabs = st.tabs(
        [
            t(f"workspace.topic_tab.{name}")
            for name in ("topic", "keywords", "finder", "statement", "significance")
        ]
    )
    with tabs[0]:
        _topic(project, cfg)
    with tabs[1]:
        _keywords(project, cfg)
    with tabs[2]:
        _gap_finder(project, cfg)
    with tabs[3]:
        _gap_statement(project, cfg)
    with tabs[4]:
        _significance(project, cfg)
