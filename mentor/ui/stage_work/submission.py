"""Stage 8 journal fit and manuscript preparation tools."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from mentor.i18n import t
from mentor.stages_work.drafting import section_progress
from mentor.stages_work.model import valid_http_url
from mentor.stages_work.submission import (
    check_abstract,
    check_title,
    count_venues,
    cover_letter_markdown,
    cover_letter_text,
    credit_statement,
    keyword_candidates,
    submission_markdown,
)
from mentor.ui.stage_work.workspace import _tab_state

DATA = Path(__file__).resolve().parents[3] / "data/stages"
CRediT_ROLES = [
    "Conceptualization",
    "Data curation",
    "Formal analysis",
    "Funding acquisition",
    "Investigation",
    "Methodology",
    "Project administration",
    "Resources",
    "Software",
    "Supervision",
    "Validation",
    "Visualization",
    "Writing – original draft",
    "Writing – review & editing",
]


def _save_value(project, key, widget, cap, error_key):
    value = st.session_state.get(widget, "")
    if len(value) > cap:
        st.session_state[error_key] = True
        return
    project.stage_work.setdefault("submission", {})[key] = value


def _save_journal(project, keys):
    journal = project.stage_work.setdefault("submission", {}).setdefault("journal", {})
    values = {name: st.session_state[key] for name, key in keys.items()}
    for field, options in (
        (
            "reference_style",
            ["apa", "harvard", "chicago_author_date", "vancouver", "ieee", "other", "unknown"],
        ),
        ("access", ["subscription", "hybrid", "full_oa", "diamond_oa", "unknown"]),
    ):
        if values[field] not in options:
            values[field] = "unknown"
    url = values.get("url", "")
    caps = {"name": 200, "issn": 30, "url": 2000, "apc_note": 200}
    if any(isinstance(values.get(field), str) and len(values[field]) > cap for field, cap in caps.items()):
        st.session_state["sw8-journal-too-long"] = True
        return
    if url and not valid_http_url(url):
        st.session_state["sw8-journal-url-error"] = True
        return
    if values.get("word_limit") == 0:
        journal.pop("word_limit", None)
        values.pop("word_limit")
    journal.update(values)


def _fit_tick(project, ident, widget):
    project.stage_work.setdefault("submission", {}).setdefault("journal", {}).setdefault("checks", {})[
        ident
    ] = bool(st.session_state[widget])


def _use_journal(project, name, issn, cover_cap):
    if len(name) > 200 or len(issn) > 30 or len(name) > cover_cap:
        st.session_state["sw8-use-journal-too-long"] = True
        return
    journal = project.stage_work.setdefault("submission", {}).setdefault("journal", {})
    journal["name"], journal["issn"] = name, issn
    # Keep already-rendered keyed fields in sync on the next run.
    st.session_state["sw8-journal-name"] = name
    st.session_state["sw8-journal-issn"] = issn
    cover = project.stage_work.setdefault("submission", {}).setdefault("cover", {})
    if not cover.get("journal") and not st.session_state.get("sw8-cover-journal"):
        st.session_state["sw8-cover-journal"] = name
        cover["journal"] = name


def _save_abstract(project, key, cap, limit_key, structured_key):
    value = st.session_state.get(key, "")
    if len(value) > cap:
        st.session_state["sw8-abstract-error"] = True
        return
    project.stage_work.setdefault("submission", {})["abstract"] = value
    limit = st.session_state[limit_key]
    if isinstance(limit, int) and not isinstance(limit, bool):
        project.stage_work.setdefault("submission", {})["abstract_word_limit"] = limit
    project.stage_work.setdefault("submission", {})["structured"] = bool(st.session_state[structured_key])


def _save_title(project, key, cap):
    if len(st.session_state.get(key, "")) > cap:
        st.session_state["sw8-title-error"] = True
        return
    _save_value(project, "title", key, cap, "sw8-title-error")
    saved = project.stage_work.setdefault("submission", {})
    cover = saved.setdefault("cover", {})
    if not cover.get("manuscript_title") and not st.session_state.get("sw8-cover-manuscript_title"):
        cover["manuscript_title"] = st.session_state.get(key, "")
        st.session_state["sw8-cover-manuscript_title"] = st.session_state.get(key, "")


def _save_keywords(project, key, cap):
    raw = st.session_state.get(key, "")
    values = [value.strip() for value in raw.split(",") if value.strip()]
    if (
        len(values) > cap
        or any(len(value) > 60 for value in values)
        or len({x.casefold() for x in values}) != len(values)
    ):
        st.session_state["sw8-keywords-error"] = True
        return
    project.stage_work.setdefault("submission", {})["keywords"] = values


def _save_cover(project, keys, cap):
    values = {key: st.session_state.get(widget, "") for key, widget in keys.items()}
    if any(len(value) > cap for value in values.values()):
        st.session_state["sw8-cover-error"] = True
        return
    values.update(
        {
            key: bool(st.session_state.get(key, False))
            for key in ("not_elsewhere", "authors_approved", "conflicts_declared")
        }
    )
    project.stage_work.setdefault("submission", {})["cover"] = values


def _save_declaration(project, ident, status_key, note_key, cap):
    note = st.session_state.get(note_key, "")
    if len(note) > cap:
        st.session_state[f"sw8-declaration-too-long-{ident}"] = True
        return
    rows = project.stage_work.setdefault("submission", {}).setdefault("declarations", [])
    row = next((item for item in rows if item.get("id") == ident), None)
    if row is None:
        row = {"id": ident}
        rows.append(row)
    status = st.session_state[status_key]
    row.update({"status": status, "note": note})


def _add_author(project, name_key, roles_key, max_authors):
    name = st.session_state.get(name_key, "").strip()
    authors = project.stage_work.setdefault("submission", {}).setdefault("authors", [])
    if not name or len(name) > 100 or len(authors) >= max_authors:
        st.session_state["sw8-author-error"] = True
        return
    authors.append({"name": name, "roles": st.session_state.get(roles_key, [])})


def render_submission(project, cfg):
    labels = [
        t(f"submission.tab.{key}")
        for key in ("finder", "fit", "abstract", "title", "cover", "declarations", "export")
    ]
    key = "sw8-submission-tab"
    _tab_state(key, labels)
    tabs = st.tabs(labels, key=key, on_change="rerun")
    saved = project.stage_work.setdefault("submission", {})

    with tabs[0]:
        papers = [
            {"venue": row.get("venue", ""), "title": row.get("title", ""), "doi": row.get("doi", "")}
            for row in project.stage_work.get("literature_review", {}).get("sources", [])
        ]
        papers.extend({"venue": row.venue, "title": row.title, "doi": row.doi} for row in project.references)
        active = st.session_state.get("reference_active_search")
        cached = st.session_state.get("reference_search_cache", {}).get(active, {})
        papers.extend(getattr(cached, "papers", cached.get("papers", []) if isinstance(cached, dict) else []))
        venues = count_venues(papers)
        if not venues:
            st.info(t("submission.empty_venues"))
        link_cols = st.columns(3)
        link_cols[0].link_button(t("submission.scopus"), "https://www.scopus.com/sources")
        link_cols[1].link_button(t("submission.doaj"), "https://doaj.org/")
        link_cols[2].link_button(t("submission.think_check_submit"), "https://thinkchecksubmit.org/")
        for venue in venues[: cfg.stages.max_journals]:
            st.text(f"{venue['name']} · {venue['count']}")
            if venue["issns"]:
                st.text(t("submission.issns", values=", ".join(venue["issns"])))
            if venue["examples"]:
                st.text(" · ".join(venue["examples"]))
            if venue["preprint"]:
                st.caption(t("submission.preprint"))
            st.link_button(t("submission.sjr"), venue["sjr"])
            st.button(
                t("submission.use_journal"),
                key=f"sw8-use-venue-{venue['key']}",
                on_click=_use_journal,
                args=(
                    project,
                    venue["name"],
                    venue["issns"][0] if venue["issns"] else "",
                    cfg.stages.cover_field_chars,
                ),
            )
        if st.session_state.pop("sw8-use-journal-too-long", False):
            st.error(t("submission.over_char_limit", chars="200"))
        st.caption(t("submission.ranking_note"))

    with tabs[1]:
        journal = saved.setdefault("journal", {})
        name_key, issn_key = "sw8-journal-name", "sw8-journal-issn"
        st.session_state.setdefault(name_key, journal.get("name", ""))
        st.session_state.setdefault(issn_key, journal.get("issn", ""))
        st.text_input(t("submission.journal_name"), key=name_key)
        st.text_input(t("submission.issn"), key=issn_key)
        journal_keys = {"name": name_key, "issn": issn_key}
        for field in ("url", "apc_note"):
            widget = f"sw8-journal-{field}"
            st.session_state.setdefault(widget, journal.get(field, ""))
            st.text_input(t(f"submission.{field}"), key=widget)
            journal_keys[field] = widget
        word_key = "sw8-journal-word-limit"
        st.session_state.setdefault(word_key, journal.get("word_limit", 0))
        st.number_input(t("submission.word_limit"), min_value=0, max_value=1000000, key=word_key)
        journal_keys["word_limit"] = word_key
        for field, values in (
            (
                "reference_style",
                ["apa", "harvard", "chicago_author_date", "vancouver", "ieee", "other", "unknown"],
            ),
            ("access", ["subscription", "hybrid", "full_oa", "diamond_oa", "unknown"]),
        ):
            widget = f"sw8-journal-{field}"
            default_value = journal.get(field, "unknown")
            if default_value not in values:
                default_value = "unknown"
            if st.session_state.get(widget) not in values:
                st.session_state[widget] = default_value
            st.session_state.setdefault(widget, default_value)
            option_labels = {value: t(f"submission.option.{value}") for value in values}
            st.selectbox(
                t(f"submission.{field}"),
                values,
                format_func=option_labels.get,
                key=widget,
            )
            journal_keys[field] = widget
        st.button(
            t("submission.save"), key="sw8-journal-save", on_click=_save_journal, args=(project, journal_keys)
        )
        if st.session_state.pop("sw8-journal-too-long", False):
            st.error(t("submission.over_char_limit", chars="200"))
        if st.session_state.pop("sw8-journal-url-error", False):
            st.error(t("submission.url_error"))
        checks = json.loads((DATA / "journal_fit.json").read_text(encoding="utf-8"))
        saved_checks = journal.setdefault("checks", {})
        for item in checks:
            widget = f"sw8-fit-{item['id']}"
            st.session_state.setdefault(widget, saved_checks.get(item["id"], False))
            st.checkbox(
                item["title_vi" if st.session_state.get("ui_language") == "vi" else "title"],
                key=widget,
                on_change=_fit_tick,
                args=(project, item["id"], widget),
            )
        word_limit = journal.get("word_limit")
        outline_limit = project.stage_work.get("outline", {}).get("word_limit")
        tracker = section_progress(
            project.stage_work.get("outline", {}).get("sections", []),
            project.stage_work.get("drafting", {}).get("tracker", {}),
        )
        current_words = tracker["current"]
        if word_limit and outline_limit:
            delta = outline_limit - word_limit
            st.caption(
                t(
                    "submission.word_fit_outline",
                    result=t("submission.over_by", words=str(delta))
                    if delta > 0
                    else t("submission.within_by", words=str(abs(delta))),
                )
            )
        if word_limit and current_words:
            delta = current_words - word_limit
            st.caption(
                t(
                    "submission.word_fit_current",
                    result=t("submission.over_by", words=str(delta))
                    if delta > 0
                    else t("submission.within_by", words=str(abs(delta))),
                )
            )
        citation = project.stage_work.get("revision", {}).get("citation_check", {})
        style = journal.get("reference_style")
        expected_style = (
            "author-year"
            if style in {"apa", "harvard", "chicago_author_date"}
            else "numeric"
            if style in {"vancouver", "ieee"}
            else None
        )
        if expected_style and citation and expected_style != citation.get("style"):
            st.warning(t("submission.style_mismatch"))

    with tabs[2]:
        abstract_key = "sw8-abstract"
        st.session_state.setdefault(abstract_key, saved.get("abstract", ""))
        st.text_area(t("submission.abstract"), key=abstract_key)
        limit_key = "sw8-abstract-limit"
        st.session_state.setdefault(
            limit_key, saved.get("abstract_word_limit", cfg.stages.abstract_word_limit)
        )
        st.number_input(
            t("submission.abstract_limit"),
            min_value=1,
            max_value=cfg.stages.abstract_word_limit,
            key=limit_key,
        )
        structured_key = "sw8-structured"
        st.session_state.setdefault(structured_key, saved.get("structured", False))
        st.checkbox(t("submission.structured"), key=structured_key)
        st.button(
            t("submission.save"),
            key="sw8-abstract-save",
            on_click=_save_abstract,
            args=(project, abstract_key, cfg.stages.abstract_chars, limit_key, structured_key),
        )
        if st.session_state.pop("sw8-abstract-error", False):
            st.error(t("submission.over_char_limit", chars=str(cfg.stages.abstract_chars)))
        if saved.get("abstract"):
            result = check_abstract(
                saved["abstract"],
                saved.get("abstract_word_limit", cfg.stages.abstract_word_limit),
                saved.get("structured", False),
            )
            for issue in result["issues"]:
                params = {"count": str(issue.get("count", "")), "term": issue.get("term", "")}
                if "label" in issue:
                    params["label"] = t(f"submission.abstract_part.{issue['label']}")
                if "move" in issue:
                    params["move"] = t(f"submission.abstract_move.{issue['move']}")
                message = t(f"submission.abstract_issue.{issue['id']}", **params)
                (st.error if issue["level"] == "error" else st.info)(message)

    with tabs[3]:
        title_key = "sw8-title"
        st.session_state.setdefault(title_key, saved.get("title", ""))
        st.text_input(t("submission.title"), key=title_key)
        st.button(
            t("submission.save"),
            key="sw8-title-save",
            on_click=_save_title,
            args=(project, title_key, cfg.stages.title_chars),
        )
        if st.session_state.pop("sw8-title-error", False):
            st.error(t("submission.over_char_limit", chars=str(cfg.stages.title_chars)))
        for issue in check_title(saved.get("title", "")):
            st.info(t(f"submission.title_issue.{issue['id']}", term=issue.get("term", "")))
        candidates = keyword_candidates(
            saved.get("abstract", "") + " " + current_draft_text(), saved.get("title", "")
        )
        for candidate in candidates:
            label = candidate["text"] + (
                " · " + t("submission.repeats_title") if candidate["repeats_title"] else ""
            )
            st.text(label)
        keywords_key = "sw8-keywords"
        st.session_state.setdefault(keywords_key, ", ".join(saved.get("keywords", [])))
        st.text_input(t("submission.keywords"), key=keywords_key)
        st.button(
            t("submission.save_keywords"),
            key="sw8-keywords-save",
            on_click=_save_keywords,
            args=(project, keywords_key, cfg.stages.max_keywords),
        )
        if st.session_state.pop("sw8-keywords-error", False):
            st.error(t("submission.keywords_error"))
        count = len(saved.get("keywords", []))
        if not 4 <= count <= 6:
            st.warning(t("submission.keyword_count", count=str(count)))

    with tabs[4]:
        fields = (
            "editor_name",
            "journal",
            "manuscript_title",
            "article_type",
            "contribution",
            "why_journal",
            "corresponding_author",
        )
        cover = saved.setdefault("cover", {})
        cover_keys = {}
        for field in fields:
            widget = f"sw8-cover-{field}"
            prefill = (
                saved.get("title", "")
                if field == "manuscript_title"
                else (saved.get("journal", {}).get("name", "") if field == "journal" else "")
            )
            st.session_state.setdefault(widget, cover.get(field, prefill))
            label = t(f"submission.cover.{field}")
            if field in {"contribution", "why_journal"}:
                st.text_area(label, key=widget)
            else:
                st.text_input(label, key=widget)
            st.caption(t(f"submission.cover_help.{field}"))
            cover_keys[field] = widget
        for field in ("not_elsewhere", "authors_approved", "conflicts_declared"):
            st.session_state.setdefault(field, cover.get(field, False))
            st.checkbox(t(f"submission.cover.{field}"), key=field)
        st.button(
            t("submission.save_cover"),
            key="sw8-cover-save",
            on_click=_save_cover,
            args=(project, cover_keys, cfg.stages.cover_field_chars),
        )
        if st.session_state.pop("sw8-cover-error", False):
            st.error(t("submission.over_char_limit", chars=str(cfg.stages.cover_field_chars)))
        letter = cover_letter_text(saved.get("cover", {}))
        st.download_button(t("submission.download_txt"), letter, file_name="cover-letter.txt")
        st.download_button(
            t("submission.download_md"),
            cover_letter_markdown(saved.get("cover", {})),
            file_name="cover-letter.md",
        )

    with tabs[5]:
        declarations = json.loads((DATA / "declarations.json").read_text(encoding="utf-8"))
        saved_rows = {row["id"]: row for row in saved.get("declarations", [])}
        for item in declarations:
            row = saved_rows.get(item["id"], {})
            title = item["title_vi" if st.session_state.get("ui_language") == "vi" else "title"]
            help_text = item["help_vi" if st.session_state.get("ui_language") == "vi" else "help"]
            st.markdown(f"**{title}**")
            st.caption(help_text)
            if item.get("link"):
                st.link_button(t("submission.learn_more"), item["link"])
            if item["id"] == "contributions":
                authors = saved.get("authors", [])
                st.text(credit_statement(authors))
                name_key, roles_key = "sw8-author-name", "sw8-author-roles"
                st.session_state.setdefault(name_key, "")
                st.session_state.setdefault(roles_key, [])
                st.text_input(t("submission.author_name"), key=name_key)
                st.multiselect(t("submission.credit_roles"), CRediT_ROLES, key=roles_key)
                st.button(
                    t("submission.add_author"),
                    key="sw8-author-add",
                    on_click=_add_author,
                    args=(project, name_key, roles_key, cfg.stages.max_authors),
                )
                if st.session_state.pop("sw8-author-error", False):
                    st.error(t("submission.author_error", count=str(cfg.stages.max_authors)))
            status_key, note_key = f"sw8-decl-status-{item['id']}", f"sw8-decl-note-{item['id']}"
            status_options = ["todo", "done", "na"]
            default_status = row.get("status", "todo")
            if default_status not in status_options:
                default_status = "todo"
            if st.session_state.get(status_key) not in status_options:
                st.session_state[status_key] = default_status
            st.session_state.setdefault(status_key, default_status)
            st.session_state.setdefault(note_key, row.get("note", ""))
            status_labels = {value: t(f"submission.status.{value}") for value in status_options}
            st.selectbox(
                t("submission.declaration_status"),
                status_options,
                format_func=status_labels.get,
                key=status_key,
                on_change=_save_declaration,
                args=(project, item["id"], status_key, note_key, cfg.stages.declaration_note_chars),
            )
            st.text_area(
                t("submission.declaration_note"),
                key=note_key,
                on_change=_save_declaration,
                args=(project, item["id"], status_key, note_key, cfg.stages.declaration_note_chars),
            )
            if st.session_state.pop(f"sw8-declaration-too-long-{item['id']}", False):
                st.error(t("submission.over_char_limit", chars=str(cfg.stages.declaration_note_chars)))

    with tabs[6]:
        st.download_button(
            t("submission.download"),
            submission_markdown(project.stage_work),
            file_name="submission-checklist.md",
        )


def current_draft_text():
    value = st.session_state.get("draft")
    if not value:
        return ""
    return value.get("text", "") if isinstance(value, dict) else value.text
