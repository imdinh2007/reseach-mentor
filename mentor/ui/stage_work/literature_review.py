"""Local literature strategy, synthesis matrix, and PRISMA workspace."""

from __future__ import annotations

import re
from datetime import date
from html import escape
from uuid import uuid4

import streamlit as st

from mentor.i18n import t
from mentor.scholar.base import usable_url
from mentor.stages_work.content import load_databases, load_review_structures
from mentor.stages_work.keywords import build_query, simple_query
from mentor.stages_work.literature import (
    matrix_csv,
    matrix_markdown,
    matrix_ris,
    prisma_checks,
    prisma_markdown,
    search_log_markdown,
    source_label,
    theme_map,
)
from mentor.textsafe import markdown_escape
from mentor.ui.references import run_reference_search

_CRITERION_EXAMPLE = {"inclusion": "sw3.example_inclusion", "exclusion": "sw3.example_exclusion"}
_CRITERION_TITLE = {"inclusion": "sw3.inclusion", "exclusion": "sw3.exclusion"}
_YEAR_LABEL = {"from_year": "sw3.from_year", "to_year": "sw3.to_year"}
_SOURCE_LABEL = {
    name: f"sw3.{name}"
    for name in (
        "authors",
        "year",
        "title",
        "doi",
        "url",
        "venue",
        "method",
        "sample",
        "finding",
        "limitation",
    )
}
_PRISMA_LABEL = {
    name: f"sw3.prisma.{name}"
    for name in (
        "databases",
        "registers",
        "duplicates",
        "automation",
        "other_removed",
        "screened",
        "screen_excluded",
        "sought",
        "not_retrieved",
        "assessed",
        "studies",
        "reports",
    )
}
_PRISMA_FLOW_TITLE = {
    "identified": "sw3.flow.identified",
    "removed": "sw3.flow.removed",
    "screened": "sw3.flow.screened",
    "excluded": "sw3.flow.excluded",
    "sought": "sw3.flow.sought",
    "not_retrieved": "sw3.flow.not_retrieved",
    "assessed": "sw3.flow.assessed",
    "reasons": "sw3.flow.reasons",
    "included": "sw3.flow.included",
}
_LOG_LABEL = {
    "date": "sw3.log_date",
    "query": "sw3.log_query",
    "filters": "sw3.log_filters",
    "results": "sw3.log_results",
}


def _data(project):
    return project.stage_work.setdefault("literature_review", {})


def _set(project, field, key):
    _data(project)[field] = st.session_state.get(key)


def _go_stage1(project):
    project.current_stage_id = "topic_gap"


def _use_keywords(project):
    terms = project.stage_work.get("topic_gap", {}).get("concepts", [])
    st.session_state["reference-query"] = simple_query(terms)


def _search_keywords(project, cfg):
    terms = project.stage_work.get("topic_gap", {}).get("concepts", [])
    run_reference_search(simple_query(terms), cfg)


def _add_criterion(project, field, cfg):
    rows = _data(project).setdefault(field, [])
    if len(rows) >= cfg.stages.max_criteria:
        st.session_state["sw-literature-cap"] = True
        return
    rows.append({"id": uuid4().hex, "text": ""})


def _save_criterion(project, field, ident, key):
    row = next((x for x in _data(project).get(field, []) if x["id"] == ident), None)
    if row is not None:
        row["text"] = st.session_state.get(key, "")


def _remove_row(project, field, ident):
    _data(project)[field] = [x for x in _data(project).get(field, []) if x.get("id") != ident]


def _add_log(project, cfg, database):
    data = _data(project)
    rows = data.setdefault("search_log", [])
    if len(rows) >= cfg.stages.max_search_log:
        st.session_state["sw-literature-cap"] = True
        return
    concepts = project.stage_work.get("topic_gap", {}).get("concepts", [])
    syntax = next(x["syntax"] for x in load_databases() if x["id"] == database)
    query = simple_query(concepts) if syntax == "simple" else build_query(concepts, syntax)
    if len(query) > cfg.stages.query_chars:
        st.session_state["sw-literature-query-too-long"] = True
        return
    rows.append(
        {
            "id": uuid4().hex,
            "database": database,
            "date": date.today().isoformat(),
            "query": query,
            "filters": "",
            "results": 0,
        }
    )


def _save_log_field(project, ident, field, key):
    row = next((x for x in _data(project).get("search_log", []) if x["id"] == ident), None)
    value = st.session_state.get(key)
    if row is not None:
        row[field] = value.isoformat() if field == "date" and isinstance(value, date) else value


def _save_database_labels(project, key):
    st.session_state.project.stage_work.setdefault("literature_review", {})["databases"] = (
        st.session_state.get(key, [])
    )


def _add_theme(project, cfg):
    rows = _data(project).setdefault("themes", [])
    if len(rows) >= cfg.stages.max_themes:
        st.session_state["sw-literature-cap"] = True
        return
    rows.append({"id": uuid4().hex, "name": ""})


def _save_theme(project, ident, key):
    row = next((x for x in _data(project).get("themes", []) if x["id"] == ident), None)
    if row is not None:
        row["name"] = st.session_state.get(key, "")


def _add_source(project, cfg, values):
    data = _data(project)
    rows = data.get("sources", [])
    caps = {
        "authors": cfg.stages.slot_chars,
        "title": cfg.stages.slot_chars,
        "venue": cfg.stages.slot_chars,
        "doi": 200,
        "url": cfg.stages.cell_chars,
    }
    over_cap = any(
        not isinstance(values.get(key, ""), str) or len(values.get(key, "")) > cap
        for key, cap in caps.items()
    )
    if over_cap:
        st.session_state["sw-literature-cap"] = True
        return
    if len(rows) >= cfg.stages.max_sources:
        st.session_state["sw-literature-cap"] = True
        return
    doi = str(values.get("doi", "")).strip().casefold()
    title = " ".join(str(values.get("title", "")).split()).casefold()
    for old in rows:
        if (doi and doi == str(old.get("doi", "")).strip().casefold()) or (
            not doi and title and title == " ".join(old.get("title", "").split()).casefold()
        ):
            st.session_state["sw-literature-duplicate"] = True
            return
    rows = data.setdefault("sources", [])
    source = {
        "id": uuid4().hex,
        "authors": "",
        "year": "",
        "title": "",
        "doi": "",
        "url": "",
        "venue": "",
        "origin": "manual",
        "checked": False,
        "method": "",
        "sample": "",
        "finding": "",
        "limitation": "",
        "cells": {},
    }
    source.update(values)
    rows.append(source)


def _add_paper(project, cfg, paper):
    authors = "; ".join(paper.authors)
    if len(authors) > cfg.stages.slot_chars:
        authors = "; ".join((*paper.authors[:3], "et al."))
    _add_source(
        project,
        cfg,
        {
            "authors": authors,
            "year": str(paper.year or ""),
            "title": paper.title,
            "doi": paper.doi,
            "url": paper.link,
            "venue": paper.venue,
            "origin": "search",
        },
    )


def _save_source_field(project, ident, field, key):
    source = next((x for x in _data(project).get("sources", []) if x["id"] == ident), None)
    if source is not None:
        value = st.session_state.get(key, "")
        invalid_year = (
            field == "year"
            and value
            and (not re.fullmatch(r"[0-9]{4}", value) or not 1900 <= int(value) <= 2100)
        )
        if invalid_year:
            st.session_state["sw-literature-invalid-year"] = True
            st.session_state[key] = source.get(field, "")
            return
        source[field] = value


def _save_cell(project, ident, theme_id, key):
    source = next((x for x in _data(project).get("sources", []) if x["id"] == ident), None)
    if source is not None:
        source.setdefault("cells", {})[theme_id] = st.session_state.get(key, "")


def _save_checked(project, ident, key):
    source = next((x for x in _data(project).get("sources", []) if x["id"] == ident), None)
    if source is not None:
        source["checked"] = bool(st.session_state.get(key))


def _set_review_structure(project, key):
    _data(project)["review_structure"] = st.session_state.get(key)


def _prisma_value(project, field, key):
    _data(project).setdefault("prisma", {})[field] = st.session_state.get(key)


def _add_prisma_reason(project, cfg):
    data = _data(project).setdefault("prisma", {})
    reasons = data.setdefault("reasons", [])
    if len(reasons) >= cfg.stages.max_prisma_reasons:
        st.session_state["sw-literature-cap"] = True
        return
    reasons.append({"id": uuid4().hex, "reason": "", "n": 0})


def _save_prisma_reason(project, ident, field, key):
    rows = _data(project).setdefault("prisma", {}).setdefault("reasons", [])
    row = next((x for x in rows if x["id"] == ident), None)
    if row is not None:
        row[field] = st.session_state.get(key)


def _remove_prisma_reason(project, ident):
    data = _data(project).setdefault("prisma", {})
    data["reasons"] = [x for x in data.get("reasons", []) if x.get("id") != ident]


def _prisma_issue_text(issue):
    return t(f"sw3.prisma.{issue['id']}", expected=str(issue.get("expected", "")))


def _render_search(project, cfg):
    data = _data(project)
    concepts = project.stage_work.get("topic_gap", {}).get("concepts", [])
    if not concepts:
        st.info(t("sw3.no_concepts"))
        st.button(t("sw3.go_stage1"), key="sw3-go-stage1", on_click=_go_stage1, args=(project,))
    else:
        st.markdown(f"**{t('sw3.keywords')}**")
        st.text(" · ".join(x.get("main", "") for x in concepts if x.get("main")))
        for syntax in ("scopus", "wos", "scholar", "openalex"):
            query = build_query(concepts, syntax)
            st.code(query or "—", language=None)
            if syntax == "scholar" and len(query) > 256:
                st.caption(t("workspace.scholar_limit"))
            if syntax in {"scholar", "openalex"} and any(
                "*" in str(term.get("main", ""))
                or any(
                    "*" in str(syn.get("text", "") if isinstance(syn, dict) else syn)
                    for syn in term.get("synonyms", [])
                )
                for term in concepts
            ):
                st.caption(t("workspace.wildcard_note"))
        st.button(t("sw3.use_keywords"), key="sw3-use-keywords", on_click=_use_keywords, args=(project,))
        st.caption(t("sw3.search_hint"))
        st.button(
            t("sw3.search_keywords"),
            key="sw3-search-keywords",
            on_click=_search_keywords,
            args=(project, cfg),
        )
    for field in ("inclusion", "exclusion"):
        st.markdown(f"**{t(_CRITERION_TITLE[field])}**")
        st.caption(t(_CRITERION_EXAMPLE[field]))
        for row in data.get(field, []):
            key = f"sw-criterion-{row['id']}"
            st.session_state.setdefault(key, row.get("text", ""))
            st.text_input(
                t("sw3.criterion"),
                key=key,
                max_chars=cfg.stages.criterion_chars,
                on_change=_save_criterion,
                args=(project, field, row["id"], key),
                label_visibility="collapsed",
            )
            st.button(
                t("sw3.remove"),
                key=f"sw-remove-{row['id']}",
                on_click=_remove_row,
                args=(project, field, row["id"]),
            )
        st.button(t("sw3.add"), key=f"sw-add-{field}", on_click=_add_criterion, args=(project, field, cfg))
    databases = load_databases()
    ids = [x["id"] for x in databases]
    tier_key = {
        "free": "sw3.database_free",
        "free_account": "sw3.database_account",
        "library": "sw3.database_library",
    }
    titles = {x["id"]: f"{markdown_escape(x['title'])} · {t(tier_key[x['tier']])}" for x in databases}
    key = "sw3-databases"
    st.session_state.setdefault(key, data.get("databases", []))
    st.multiselect(
        t("sw3.databases"),
        ids,
        format_func=lambda x: titles[x],
        key=key,
        on_change=_save_database_labels,
        args=(project, key),
    )
    for item in databases:
        tier_note = item["note_vi"] if st.session_state.get("ui_language") == "vi" else item["note"]
        if item["id"] in data.get("databases", []):
            safe_title = escape(item["title"])
            link = (
                f'<a href="{escape(item["url"], quote=True)}" target="_blank" '
                f'rel="noopener noreferrer">{safe_title}</a>'
                if usable_url(item["url"])
                else escape(item["title"])
            )
            st.html(f"<div>{link} · {escape(tier_note)}</div>")
    year_cols = st.columns(2)
    for column, field in zip(year_cols, ("from_year", "to_year"), strict=False):
        key = f"sw3-{field}"
        st.session_state.setdefault(key, data.get(field))
        with column:
            st.number_input(
                t(_YEAR_LABEL[field]),
                1900,
                date.today().year,
                value=None,
                placeholder="any",
                key=key,
                on_change=_set,
                args=(project, field, key),
            )
    if data.get("from_year") and data.get("to_year") and data["from_year"] > data["to_year"]:
        st.warning(t("sw3.year_issue"))
    if databases:
        db = st.selectbox(t("sw3.log_database"), ids, format_func=lambda x: titles[x], key="sw3-log-db")
        st.button(t("sw3.add_log"), key="sw3-add-log", on_click=_add_log, args=(project, cfg, db))
    for row in data.get("search_log", []):
        ident = row["id"]
        with st.expander(markdown_escape(f"{titles.get(row['database'], row['database'])} · {row['date']}")):
            for field in ("date", "query", "filters", "results"):
                key = f"sw-log-{ident}-{field}"
                value = row.get(field, "")
                if field == "date":
                    value = date.fromisoformat(value)
                    st.session_state.setdefault(key, value)
                    st.date_input(
                        t(_LOG_LABEL[field]),
                        key=key,
                        on_change=_save_log_field,
                        args=(project, ident, field, key),
                    )
                elif field == "results":
                    st.session_state.setdefault(key, value)
                    st.number_input(
                        t(_LOG_LABEL[field]),
                        0,
                        1_000_000,
                        key=key,
                        on_change=_save_log_field,
                        args=(project, ident, field, key),
                    )
                else:
                    cap = cfg.stages.query_chars if field == "query" else cfg.stages.criterion_chars
                    st.session_state.setdefault(key, value)
                    st.text_area(
                        t(_LOG_LABEL[field]),
                        key=key,
                        max_chars=cap,
                        on_change=_save_log_field,
                        args=(project, ident, field, key),
                        height=72,
                    )
            st.button(
                t("sw3.remove"),
                key=f"sw3-remove-log-{ident}",
                on_click=_remove_row,
                args=(project, "search_log", ident),
            )
    st.download_button(
        t("sw3.export_log"),
        search_log_markdown(data, databases),
        file_name="search-log.md",
        key="sw3-log-export",
    )


def _render_matrix(project, cfg):
    data = _data(project)
    themes = data.get("themes", [])
    sources = data.get("sources", [])
    st.markdown(f"**{t('sw3.theme')}**")
    for theme in themes:
        key = f"sw-theme-{theme['id']}"
        st.session_state.setdefault(key, theme["name"])
        st.text_input(
            markdown_escape(theme["name"]),
            key=key,
            max_chars=cfg.stages.term_chars,
            on_change=_save_theme,
            args=(project, theme["id"], key),
        )
        st.button(
            t("sw3.remove"),
            key=f"sw-remove-theme-{theme['id']}",
            on_click=_remove_theme,
            args=(project, theme["id"]),
        )
    st.button(t("sw3.add_theme"), key="sw3-add-theme", on_click=_add_theme, args=(project, cfg))
    if sources:
        view = [
            {
                t(_SOURCE_LABEL["authors"]): str(x.get("authors", "")),
                t(_SOURCE_LABEL["year"]): str(x.get("year", "")),
                t(_SOURCE_LABEL["title"]): str(x.get("title", "")),
                t("sw3.checked"): "✓" if x.get("checked") else "—",
                t(_SOURCE_LABEL["method"]): str(x.get("method", "")),
                t(_SOURCE_LABEL["sample"]): str(x.get("sample", "")),
                t(_SOURCE_LABEL["finding"]): str(x.get("finding", "")),
                t(_SOURCE_LABEL["limitation"]): str(x.get("limitation", "")),
                **{str(th["name"]): str(x.get("cells", {}).get(th["id"], "")) for th in themes},
            }
            for x in sources
        ]
        st.dataframe(view, hide_index=True, use_container_width=True)
        labels = {x["id"]: source_label(x)[:180] or x["id"] for x in sources}
        selected = st.selectbox(
            t("sw3.source"),
            [x["id"] for x in sources],
            format_func=lambda x: markdown_escape(labels[x]),
            key="sw3-selected-source",
        )
        row = next(x for x in sources if x["id"] == selected)
        for field in (
            "authors",
            "year",
            "title",
            "doi",
            "url",
            "venue",
            "method",
            "sample",
            "finding",
            "limitation",
        ):
            cap = (
                cfg.stages.slot_chars
                if field in {"authors", "title", "venue"}
                else 200
                if field == "doi"
                else cfg.stages.cell_chars
            )
            key = f"sw-src-{row['id']}-{field}"
            st.session_state.setdefault(key, row.get(field, ""))
            short_field = field in {"authors", "year", "doi", "url", "venue", "title"}
            widget = st.text_input if short_field else st.text_area
            widget(
                t(_SOURCE_LABEL[field]),
                key=key,
                max_chars=cap,
                on_change=_save_source_field,
                args=(project, row["id"], field, key),
                **({} if short_field else {"height": 80}),
            )
        for theme in themes:
            key = f"sw-src-{row['id']}-cell-{theme['id']}"
            st.session_state.setdefault(key, row.get("cells", {}).get(theme["id"], ""))
            st.text_area(
                markdown_escape(theme["name"]),
                key=key,
                max_chars=cfg.stages.cell_chars,
                on_change=_save_cell,
                args=(project, row["id"], theme["id"], key),
                height=68,
            )
        checkkey = f"sw-src-{row['id']}-checked"
        st.session_state.setdefault(checkkey, row.get("checked", False))
        st.checkbox(
            t("sw3.checked"), key=checkkey, on_change=_save_checked, args=(project, row["id"], checkkey)
        )
        st.button(
            t("sw3.remove"),
            key=f"sw-delete-source-{row['id']}",
            on_click=_remove_row,
            args=(project, "sources", row["id"]),
        )
        st.caption(t("sw3.checked_hint"))
    active = st.session_state.get("reference_active_search")
    result = st.session_state.get("reference_search_cache", {}).get(active)
    if result and result.papers:
        st.markdown(f"**{t('sw3.latest_search')}**")
        for i, paper in enumerate(result.papers):
            st.text(f"{paper.title} · {paper.year or '—'} · {'; '.join(paper.authors)}")
            st.button(
                t("sw3.add_source"), key=f"sw3-add-paper-{i}", on_click=_add_paper, args=(project, cfg, paper)
            )
    for index, ref in enumerate(project.references):
        st.text(f"{ref.title} · {ref.year or '—'}")
        st.button(
            t("sw3.add_source"),
            key=f"sw3-template-{index}",
            on_click=_add_source,
            args=(
                project,
                cfg,
                {
                    "title": ref.title,
                    "authors": getattr(ref, "authors", ""),
                    "year": str(ref.year or ""),
                    "doi": ref.doi,
                    "url": ref.url,
                    "venue": ref.venue,
                    "origin": "template",
                },
            ),
        )
    for index, note in enumerate(project.stage_work.get("topic_gap", {}).get("gap_notes", [])):
        st.text(f"{note.get('title', '')} · {note.get('year', '') or '—'}")
        st.button(
            t("sw3.add_source"),
            key=f"sw3-gap-{index}",
            on_click=_add_source,
            args=(
                project,
                cfg,
                {
                    "title": note.get("title", ""),
                    "year": note.get("year", ""),
                    "doi": note.get("doi", ""),
                    "url": note.get("url", ""),
                    "origin": "gap_note",
                },
            ),
        )
    st.button(t("sw3.add_manual"), key="sw3-manual-source", on_click=_add_source, args=(project, cfg, {}))
    st.download_button(
        t("sw3.export_csv"), matrix_csv(sources, themes), file_name="source-matrix.csv", key="sw3-csv"
    )
    st.download_button(
        t("sw3.export_md"), matrix_markdown(sources, themes), file_name="source-matrix.md", key="sw3-md"
    )
    st.download_button(t("sw3.export_ris"), matrix_ris(sources), file_name="references.ris", key="sw3-ris")


def _remove_theme(project, ident):
    data = _data(project)
    data["themes"] = [x for x in data.get("themes", []) if x["id"] != ident]
    for source in data.get("sources", []):
        source.get("cells", {}).pop(ident, None)


def _render_themes(project, cfg):
    data = _data(project)
    mapped = theme_map(data.get("sources", []), data.get("themes", []), cfg.stages.theme_min_sources)
    if not mapped["themes"]:
        st.info(t("sw3.no_themes"))
        return
    maximum = max((x["count"] for x in mapped["themes"]), default=0) or 1
    for row in sorted(mapped["themes"], key=lambda x: (x["count"], x["name"].casefold())):
        count_label = t("sw3.source_one") if row["count"] == 1 else t("sw3.sources_count")
        st.markdown(
            f"**{markdown_escape(row['name'])}** · {row['count']} {count_label} · "
            f"{row['checked']} {t('sw3.checked_count')}"
        )
        width = row["count"] * 100 / maximum
        st.html(
            "<div style='height:8px;background:#ECEEF4;border-radius:8px'>"
            f"<div style='height:8px;width:{width:.1f}%;background:#6D5DF6;border-radius:8px'></div></div>"
        )
        if row["few"]:
            st.warning(t("sw3.few_sources"))
        if row["sources"]:
            st.text(" · ".join(row["sources"]))
    st.markdown(f"**{t('sw3.unmapped')}**")
    st.text(" · ".join(mapped["unmapped"]) or "—")


def _render_structure(project):
    structures = load_review_structures()
    data = _data(project)
    ids = [x["id"] for x in structures]
    key = "sw3-review-structure"
    st.session_state.setdefault(key, data.get("review_structure", ids[0]))
    st.selectbox(
        t("sw3.structure"),
        ids,
        format_func=lambda x: next(
            y["title_vi"] if st.session_state.get("ui_language") == "vi" else y["title"]
            for y in structures
            if y["id"] == x
        ),
        key=key,
        on_change=_set_review_structure,
        args=(
            project,
            key,
        ),
    )
    selected = next(x for x in structures if x["id"] == st.session_state[key])
    vi = st.session_state.get("ui_language") == "vi"
    st.caption(selected["when_vi"] if vi else selected["when"])
    for row in selected["paragraphs"]:
        role = row["role_vi"] if vi else row["role"]
        does = row["does_vi"] if vi else row["does"]
        if selected["id"] == "thematic" and "per theme" in row["role"].lower():
            themes = _data(project).get("themes", [])
            if themes:
                for theme in themes:
                    labels = [
                        source_label(s)
                        for s in _data(project).get("sources", [])
                        if str(s.get("cells", {}).get(theme["id"], "")).strip()
                    ]
                    st.text(f"{theme['name']} — {does}: " + (", ".join(labels) or "—"))
                continue
        st.markdown(f"**{escape(role)}** — {escape(does)}")


def _render_prisma(project, cfg):
    data = _data(project).get("prisma", {})
    fields = (
        "databases",
        "registers",
        "duplicates",
        "automation",
        "other_removed",
        "screened",
        "screen_excluded",
        "sought",
        "not_retrieved",
        "assessed",
        "studies",
        "reports",
    )
    st.caption(t("sw3.prisma_note"))
    st.markdown(f"[{t('sw3.prisma_link')}]({escape('https://www.prisma-statement.org/', quote=True)})")
    for start in range(0, len(fields), 3):
        cols = st.columns(3)
        for column, field in zip(cols, fields[start : start + 3], strict=False):
            key = f"sw3-prisma-{field}"
            st.session_state.setdefault(key, data.get(field))
            with column:
                st.number_input(
                    t(_PRISMA_LABEL[field]),
                    0,
                    1_000_000,
                    key=key,
                    on_change=_prisma_value,
                    args=(project, field, key),
                )
    st.markdown(f"**{t('sw3.prisma.reasons')}**")
    for reason in data.get("reasons", []):
        ident = reason["id"]
        text_key = f"sw3-prisma-reason-{ident}"
        st.session_state.setdefault(text_key, reason.get("reason", ""))
        st.text_input(
            t("sw3.prisma.reason"),
            key=text_key,
            max_chars=cfg.stages.term_chars,
            on_change=_save_prisma_reason,
            args=(project, ident, "reason", text_key),
        )
        n_key = f"sw3-prisma-reason-n-{ident}"
        st.session_state.setdefault(n_key, reason.get("n"))
        st.number_input(
            t("sw3.prisma.reason_count"),
            0,
            1_000_000,
            key=n_key,
            on_change=_save_prisma_reason,
            args=(project, ident, "n", n_key),
        )
        st.button(
            t("sw3.remove"),
            key=f"sw3-prisma-remove-{ident}",
            on_click=_remove_prisma_reason,
            args=(project, ident),
        )
    st.button(
        t("sw3.prisma.add_reason"),
        key="sw3-prisma-add-reason",
        on_click=_add_prisma_reason,
        args=(project, cfg),
    )
    issues = prisma_checks(data)
    for issue in issues:
        st.warning(_prisma_issue_text(issue))
    st.download_button(
        t("sw3.prisma_export"), prisma_markdown(data), file_name="prisma-counts.md", key="sw3-prisma-export"
    )
    groups = [
        (
            ("identified", ["databases", "registers"]),
            ("removed", ["duplicates", "automation", "other_removed"]),
        ),
        (("screened", ["screened"]), ("excluded", ["screen_excluded"])),
        (("sought", ["sought"]), ("not_retrieved", ["not_retrieved"])),
        (("assessed", ["assessed"]), ("reasons", ["reasons"])),
        (("included", ["studies", "reports"]), None),
    ]

    def _flow_box(box):
        name, keys = box
        values = []
        for key in keys:
            if key == "reasons":
                values.extend(
                    escape(str(row.get("reason", "")))
                    + ": "
                    + escape(t("sw3.prisma.n", value=str(row.get("n", "?"))))
                    for row in data.get("reasons", [])
                )
            else:
                values.append(
                    f"{escape(t(_PRISMA_LABEL[key]))}: "
                    f"{escape(t('sw3.prisma.n', value=str(data.get(key, '?'))))}"
                )
        return (
            "<div class='prisma-box'><b>"
            + escape(t(_PRISMA_FLOW_TITLE[name]))
            + "</b><br>"
            + "<br>".join(values)
            + "</div>"
        )

    rows = []
    for index, (main, side) in enumerate(groups):
        rows.append(_flow_box(main))
        rows.append(_flow_box(side) if side else "<div></div>")
        if index < len(groups) - 1:
            rows.extend(["<div class='prisma-arrow'>↓</div>", "<div></div>"])
    st.html(
        "<style>.prisma-flow{display:grid;grid-template-columns:2fr 1fr;gap:6px}"
        ".prisma-box{padding:12px;border:1px solid #ECEEF4;border-radius:12px;"
        "background:#fff;margin:4px}.prisma-arrow{text-align:center;color:#6D5DF6}"
        "@media(max-width:640px){.prisma-flow{display:block}.prisma-arrow{margin:4px}}</style>"
        "<div class='prisma-flow'>" + "".join(rows) + "</div>"
    )


def render_literature_review(project, cfg):
    """Render the five local literature review tools."""
    from mentor.ui.stage_work.workspace import _tab_state

    labels = [
        t("sw3.tab_search"),
        t("sw3.tab_matrix"),
        t("sw3.tab_theme"),
        t("sw3.tab_structure"),
        t("sw3.tab_prisma"),
    ]
    _tab_state("sw-literature-tab", labels)
    tabs = st.tabs(labels, key="sw-literature-tab", on_change="rerun")
    with tabs[0]:
        _render_search(project, cfg)
    with tabs[1]:
        _render_matrix(project, cfg)
    with tabs[2]:
        _render_themes(project, cfg)
    with tabs[3]:
        _render_structure(project)
    with tabs[4]:
        _render_prisma(project, cfg)
    if st.session_state.pop("sw-literature-cap", False):
        st.error(t("sw3.cap_error"))
    if st.session_state.pop("sw-literature-invalid-year", False):
        st.error(t("sw3.invalid_year"))
    if st.session_state.pop("sw-literature-query-too-long", False):
        st.error(t("sw3.query_too_long"))
    if st.session_state.pop("sw-literature-duplicate", False):
        st.info(t("sw3.duplicate"))
