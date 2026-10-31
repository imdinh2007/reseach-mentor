"""Stage 7 local checks and reviewer-facing logs."""

import hashlib
import json
import re
import uuid
from datetime import date

import streamlit as st

from mentor.i18n import t
from mentor.stages_work.citations import _split as split_citation_body
from mentor.stages_work.citations import check_citations
from mentor.stages_work.diagnostics import diagnose
from mentor.stages_work.drafting import split_body_references
from mentor.stages_work.revision import response_table_markdown, revision_log_markdown
from mentor.textsafe import markdown_escape
from mentor.ui.chat import queue_draft_feedback
from mentor.ui.stage_work.draft_source import current_draft
from mentor.ui.stage_work.workspace import _tab_state
from mentor.writing.feedback import strict_review_request


def _run_check(key, text, kind, project, cfg, max_chars, style="auto", reference_text=""):
    if not text.strip():
        return
    if len(text) > max_chars:
        st.session_state[f"{key}-too-long"] = True
        return
    if kind == "diagnostics":
        text, _ = split_body_references(text)
    if kind == "citations" and len(reference_text) > max_chars:
        st.session_state[f"{key}-too-long"] = True
        return
    digest = hashlib.sha256(text.encode()).hexdigest()
    if kind == "citations":
        digest += f":{style}:" + hashlib.sha256(reference_text.encode()).hexdigest()
    cache = st.session_state.setdefault("sw7-check-cache", {})
    if digest not in cache:
        cache[digest] = (
            diagnose(
                text,
                weak_phrases=list(
                    __import__("mentor.gym.store", fromlist=["SessionPracticeStore"])
                    .SessionPracticeStore()
                    .load_state("gym_weak")
                    .values()
                ),
                long_sentence_words=cfg.stages.long_sentence_words,
            )
            if kind == "diagnostics"
            else check_citations(text, style, reference_text)
        )
    result = cache[digest]
    st.session_state[key] = result
    if kind == "diagnostics":
        st.session_state["sw7-prev-summary"] = project.stage_work.get("revision", {}).get("diagnostics", {})
        project.stage_work.setdefault("revision", {})["diagnostics"] = {
            "date": date.today().isoformat(),
            "words": result["words"],
            "sentences": result["sentences"],
            "avg_sentence_words": result["avg_sentence_length"],
            "long_sentences": len(result["long_sentences"]),
            "passive_share": result["passive_share"],
            "hedges": result["hedges"]["count"],
            "boosters": result["boosters"]["count"],
            "first_person": result["first_person"],
            "repeated": len(result["repeated_words"]),
            "weak_words": len(result["weak_words"]),
            "undefined_abbreviations": len(result["undefined_abbreviations"]),
            "figure_table_issues": len(result["figure_table_issues"]),
        }
    else:
        project.stage_work.setdefault("revision", {})["citation_check"] = {
            "date": date.today().isoformat(),
            "style": result["style"],
            "cited": result["cited"],
            "listed": result["listed"],
            "cited_not_listed": len(result["cited_not_listed"]),
            "listed_not_cited": len(result["listed_not_cited"]),
            "year_mismatches": len(result["year_mismatches"]),
            "order_ok": result["order_ok"],
        }


def _review(project, cfg, part, parts, criteria):
    if not part:
        return
    display, model = strict_review_request(
        st.session_state.get("draft", {}).get("filename", "draft"),
        part,
        len(parts),
        criteria,
        st.session_state.get("ui_language", "en"),
    )
    queue_draft_feedback(cfg, display, model, isolated=True)
    st.rerun()


def _save_review_tick(project, ident, widget):
    project.stage_work.setdefault("revision", {}).setdefault("reviewer_ticks", {})[ident] = bool(
        st.session_state[widget]
    )


def _add_revision_log(project, keys, cfg):
    saved = project.stage_work.setdefault("revision", {})
    rows = saved.setdefault("log", [])
    if len(rows) >= cfg.stages.max_revision_log:
        st.session_state["sw7-log-full"] = True
        return
    section, change, reason = (
        st.session_state.get(keys[name], "") for name in ("section", "change", "reason")
    )
    if len(section) > 100 or len(change) > cfg.stages.change_chars or len(reason) > cfg.stages.change_chars:
        st.session_state["sw7-log-too-long"] = True
        return
    rows.append(
        {
            "id": f"revision-{uuid.uuid4().hex}",
            "date": date.today().isoformat(),
            "section": section,
            "change": change,
            "reason": reason,
        }
    )


def _delete_revision_log(project, ident):
    rows = project.stage_work.setdefault("revision", {}).get("log", [])
    project.stage_work["revision"]["log"] = [row for row in rows if row["id"] != ident]


def _save_response(project, keys, cfg):
    values = {field: st.session_state.get(widget, "") for field, widget in keys.items()}
    if any(
        len(values[field]) > limit
        for field, limit in (
            ("comment", cfg.stages.review_text_chars),
            ("response", cfg.stages.review_text_chars),
            ("change", cfg.stages.change_chars),
            ("location", 100),
        )
    ):
        st.session_state["sw7-response-too-long"] = True
        return
    rows = project.stage_work.setdefault("revision", {}).setdefault("responses", [])
    ident = st.session_state.get("sw7-response-edit-id")
    row = next((item for item in rows if item.get("id") == ident), None)
    if row is None:
        if len(rows) >= cfg.stages.max_review_comments:
            st.session_state["sw7-response-full"] = True
            return
        row = {"id": f"response-{uuid.uuid4().hex}"}
        rows.append(row)
    row.update(values)
    row["reviewer"] = st.session_state.get("sw7-response-reviewer", "Editor")
    row["status"] = st.session_state.get("sw7-response-status", "todo")


def _delete_response(project, ident):
    rows = project.stage_work.setdefault("revision", {}).get("responses", [])
    project.stage_work["revision"]["responses"] = [row for row in rows if row["id"] != ident]


def _select_response(project, key):
    ident = st.session_state[key]
    row = next(
        (
            item
            for item in project.stage_work.get("revision", {}).get("responses", [])
            if item.get("id") == ident
        ),
        {},
    )
    for field in ("comment", "response", "change", "location"):
        st.session_state[f"sw7-response-{field}"] = row.get(field, "")
    st.session_state["sw7-response-reviewer"] = row.get("reviewer", "Editor")
    st.session_state["sw7-response-status"] = row.get("status", "todo")


def render_revision(project, cfg):
    labels = [t(f"revision.tab.{key}") for key in ("checks", "citations", "reviewer", "log", "responses")]
    key = "sw7-revision-tab"
    _tab_state(key, labels)
    tabs = st.tabs(labels, key=key, on_change="rerun")
    draft, text, parts = current_draft(cfg)
    for tab, kind in ((tabs[0], "diagnostics"), (tabs[1], "citations")):
        with tab:
            options = ("uploaded", "selected_part", "paste")
            source_labels = {value: t(f"revision.{value}") for value in options}
            source_key = f"sw7-source-{kind}"
            if st.session_state.get(source_key) not in options:
                st.session_state[source_key] = "uploaded"
            source = st.radio(
                t("revision.source"), options, format_func=source_labels.get, key=source_key
            )
            selected = text
            if source == "selected_part" and parts:
                part_number = min(max(int(st.session_state.get("draft_part", 1)), 1), len(parts))
                selected = parts[part_number - 1].text
            if source == "paste":
                pkey = f"sw7-paste-{kind}"
                st.session_state.setdefault(pkey, "")
                selected = st.text_area(t("revision.paste"), key=pkey)
            style, reference_text = "auto", ""
            if kind == "citations":
                style_options = ("auto", "author-year", "numeric")
                style_labels = {value: t(f"revision.style.{value}") for value in style_options}
                style_key = "sw7-citation-style"
                if st.session_state.get(style_key) not in style_options:
                    st.session_state[style_key] = "auto"
                style = st.radio(
                    t("revision.citation_style"),
                    style_options,
                    format_func=style_labels.get,
                    key=style_key,
                )
                if not split_citation_body(selected)[1]:
                    ref_key = "sw7-reference-list"
                    st.session_state.setdefault(ref_key, "")
                    reference_text = st.text_area(t("revision.reference_list"), key=ref_key)
            if st.button(
                t("revision.check"),
                key=f"sw7-run-{kind}",
                on_click=_run_check,
                args=(
                    f"sw7-result-{kind}",
                    selected,
                    kind,
                    project,
                    cfg,
                    cfg.context.max_upload_chars,
                    style,
                    reference_text,
                ),
            ):
                pass
            if st.session_state.pop(f"sw7-result-{kind}-too-long", False):
                st.error(t("revision.text_too_long", chars=str(cfg.context.max_upload_chars)))
            result = st.session_state.get(f"sw7-result-{kind}")
            if result and kind == "diagnostics":
                st.caption(t("revision.heuristic"))
                metric_cols = st.columns(5)
                labels = ("words", "sentences", "average", "passive", "long_sentences")
                values = (
                    result["words"], result["sentences"], result["avg_sentence_length"],
                    f"{result['passive_share']:.1%}", len(result["long_sentences"]),
                )
                for col, label, value in zip(metric_cols, labels, values, strict=True):
                    col.metric(t(f"revision.metric.{label}"), value)
                previous = st.session_state.get("sw7-prev-summary", {})
                if previous:
                    st.caption(
                        t(
                            "revision.change_summary",
                            before=str(previous.get("long_sentences", 0)),
                            after=str(len(result["long_sentences"])),
                        )
                    )
                for issue in result["long_sentences"][: cfg.stages.max_issues_shown]:
                    st.text(f"{issue['index']}. {issue['length']} · {issue['preview']}")
                for metric in ("hedges", "boosters"):
                    items = result[metric]["top"][: cfg.stages.max_issues_shown]
                    details = ", ".join(f"{item['text']} ({item['count']})" for item in items)
                    key = f"revision.{metric}_summary" if details else f"revision.{metric}_summary_empty"
                    st.text(t(key, count=str(result[metric]["count"]), items=details))
                st.text(t("revision.first_person_count", count=str(result["first_person"])))
                st.caption(t("revision.we_note"))
                for issue_key in (
                    "repeated_words",
                    "weak_words",
                    "undefined_abbreviation_details",
                    "figure_table_issues",
                ):
                    rows = result[issue_key][: cfg.stages.max_issues_shown]
                    if rows:
                        label_key = (
                            "undefined_abbreviations"
                            if issue_key == "undefined_abbreviation_details"
                            else issue_key
                        )
                        st.text(t(f"revision.{label_key}"))
                        for issue in rows:
                            value = (
                                t(
                                    "revision.abbreviation_preview",
                                    abbreviation=issue.get("abbreviation", ""),
                                    preview=issue.get("preview", ""),
                                )
                                if issue_key == "undefined_abbreviation_details"
                                else issue.get("preview", issue.get("word", ""))
                                if isinstance(issue, dict)
                                else issue
                            )
                            if issue_key == "figure_table_issues":
                                backwards = re.fullmatch(
                                    r"(Figure|Table) (\d+) is first cited before \1 (\d+)", value
                                )
                                missing = re.fullmatch(
                                    r"(Figure|Table) (\d+) is cited but \1 (\d+) never is", value
                                )
                                if backwards:
                                    kind = t(
                                        "revision.figure"
                                        if backwards.group(1) == "Figure"
                                        else "revision.table"
                                    )
                                    value = t(
                                        "revision.figure_backwards",
                                        kind=kind,
                                        first=backwards.group(2),
                                        expected=backwards.group(3),
                                    )
                                elif missing:
                                    kind = t(
                                        "revision.figure"
                                        if missing.group(1) == "Figure"
                                        else "revision.table"
                                    )
                                    value = t(
                                        "revision.figure_missing",
                                        kind=kind,
                                        cited=missing.group(2),
                                        missing=missing.group(3),
                                    )
                            st.text(f"• {value}")
            elif result:
                st.caption(t("revision.heuristic"))
                cols = st.columns(3)
                cols[0].metric(t("revision.metric.cited"), result["cited"])
                cols[1].metric(t("revision.metric.listed"), result["listed"])
                cols[2].metric(t("revision.metric.style"), t(f"revision.style.{result['style']}"))
                if result["style"] == "numeric" and not result.get("order_ok", True):
                    st.info(t("revision.citation_order"))
                if result.get("gaps"):
                    shown_gaps = result["gaps"][: cfg.stages.max_issues_shown]
                    more = result.get("gaps_more", 0) + len(result["gaps"]) - len(shown_gaps)
                    suffix = t("revision.more_items", count=str(more)) if more else ""
                    st.text(
                        t("revision.citation_gaps", values=", ".join(map(str, shown_gaps)) + suffix)
                    )
                if result.get("unusual_numbers"):
                    shown = result["unusual_numbers"][: cfg.stages.max_issues_shown]
                    more = len(result["unusual_numbers"]) - len(shown)
                    suffix = t("revision.more_items", count=str(more)) if more else ""
                    values = ", ".join(map(str, shown)) + suffix
                    st.text(t("revision.unusual_citation_numbers", values=values))
                for name in ("cited_not_listed", "listed_not_cited", "year_mismatches"):
                    values = result[name][: cfg.stages.max_issues_shown]
                    if values:
                        st.text(t(f"revision.{name}"))
                        for value in values:
                            if result["style"] == "author-year":
                                surname, year = value
                                label = result.get("display_labels", {}).get(
                                    f"{surname}|{year}", f"{surname.title()} {year}"
                                )
                                st.text(f"• {label}")
                            else:
                                st.text(f"• [{value}]")
    with tabs[2]:
        checklist = json.loads(
            (
                __import__("pathlib").Path(__file__).resolve().parents[3]
                / "data/stages/reviewer_checklist.json"
            ).read_text()
        )
        rev = project.stage_work.setdefault("revision", {})
        ticks = rev.setdefault("reviewer_ticks", {})
        for item in checklist:
            w = f"sw7-review-tick-{item['id']}"
            st.session_state.setdefault(w, ticks.get(item["id"], False))
            st.checkbox(
                item["title_vi" if st.session_state.get("ui_language") == "vi" else "title"],
                key=w,
                on_change=_save_review_tick,
                args=(project, item["id"], w),
            )
            st.caption(item["question_vi" if st.session_state.get("ui_language") == "vi" else "question"])
        if draft:
            options = list(range(1, len(parts) + 1))
            selected = st.session_state.get("draft_part", 1)
            selected = min(max(selected, 1), len(options))
            part = parts[selected - 1]
            criteria_options = {item["id"]: item for item in checklist}
            initial_criteria = list(criteria_options)
            if not set(st.session_state.get("sw7-criteria", initial_criteria)) <= set(initial_criteria):
                st.session_state["sw7-criteria"] = initial_criteria
            st.session_state.setdefault("sw7-criteria", initial_criteria)
            language = st.session_state.get("ui_language")
            st.multiselect(
                t("revision.criteria"),
                initial_criteria,
                format_func=lambda ident: criteria_options[ident][
                    "title_vi" if language == "vi" else "title"
                ],
                key="sw7-criteria",
            )
            criteria = list(st.session_state["sw7-criteria"])
            from mentor.config import has_api_key

            provider = st.session_state.get("llm_provider", cfg.llm.provider)
            enabled = has_api_key(cfg, provider) and st.session_state.get("chat_pending") is None
            st.button(
                t("revision.strict_review"),
                key="sw7-strict-review",
                disabled=not enabled,
                on_click=_review,
                args=(project, cfg, part, parts, criteria),
            )
        else:
            st.caption(t("revision.upload_draft"))
    with tabs[3]:
        revision = project.stage_work.setdefault("revision", {})
        logs = revision.setdefault("log", [])
        keys = {field: f"sw7-log-{field}" for field in ("section", "change", "reason")}
        for widget in keys.values():
            st.session_state.setdefault(widget, "")
        headings = [
            row.get("heading", "") for row in project.stage_work.get("outline", {}).get("sections", [])
        ]
        if headings:
            st.selectbox(t("revision.section"), ["", *headings], key=keys["section"])
        else:
            st.text_input(t("revision.section"), key=keys["section"])
        st.text_area(t("revision.change"), key=keys["change"])
        st.text_area(t("revision.reason"), key=keys["reason"])
        st.button(
            t("revision.add_log"), key="sw7-add-log", on_click=_add_revision_log, args=(project, keys, cfg)
        )
        if st.session_state.pop("sw7-log-full", False):
            st.error(t("revision.log_full"))
        if st.session_state.pop("sw7-log-too-long", False):
            st.error(t("revision.log_too_long", change=str(cfg.stages.change_chars)))
        for row in logs:
            st.text(f"{row.get('date', '')} · {row.get('section', '')} · {row.get('change', '')}")
            st.button(
                t("revision.delete"),
                key=f"sw7-del-log-{row['id']}",
                on_click=_delete_revision_log,
                args=(project, row["id"]),
            )
        st.download_button(t("revision.export_log"), revision_log_markdown(logs), file_name="revision-log.md")
    with tabs[4]:
        revision = project.stage_work.setdefault("revision", {})
        rows = revision.setdefault("responses", [])
        edit_key = "sw7-response-edit-id"
        st.session_state.setdefault(edit_key, "new")
        st.selectbox(
            t("revision.edit_response"),
            ["new", *[row["id"] for row in rows]],
            key=edit_key,
            on_change=_select_response,
            args=(project, edit_key),
        )
        inputs = {}
        fields = ("comment", "response", "change", "location")
        for field in fields:
            widget = f"sw7-response-{field}"
            st.session_state.setdefault(widget, "")
            inputs[field] = widget
            st.text_area(t(f"revision.response.{field}"), key=widget)
        reviewer_key, status_key = "sw7-response-reviewer", "sw7-response-status"
        st.session_state.setdefault(reviewer_key, "Editor")
        status_options = ["todo", "done"]
        if st.session_state.get(status_key) not in status_options:
            st.session_state[status_key] = "todo"
        st.session_state.setdefault(status_key, status_options[0])
        status_labels = {value: t(f"revision.status.{value}") for value in status_options}
        st.selectbox(t("revision.reviewer"), [*[f"R{i}" for i in range(1, 10)], "Editor"], key=reviewer_key)
        st.selectbox(
            t("revision.response.status"),
            status_options,
            format_func=status_labels.get,
            key=status_key,
        )
        st.button(
            t("revision.save_response"),
            key="sw7-save-response",
            on_click=_save_response,
            args=(project, inputs, cfg),
        )
        if st.session_state.pop("sw7-response-too-long", False):
            st.error(t("revision.response_too_long", chars=str(cfg.stages.review_text_chars)))
        if st.session_state.pop("sw7-response-full", False):
            st.error(t("revision.responses_full"))
        if rows:
            st.table(
                [
                    {
                        t("revision.reviewer"): row.get("reviewer", "Editor")
                        if isinstance(row.get("reviewer", "Editor"), str)
                        else "Editor",
                        t("revision.response.comment"): markdown_escape(row.get("comment", "")),
                        t("revision.response.status"): t(f"revision.status.{row.get('status', 'todo')}"),
                    }
                    for row in rows
                ]
            )
            for row in rows:
                st.button(
                    t("revision.delete"),
                    key=f"sw7-del-response-{row['id']}",
                    on_click=_delete_response,
                    args=(project, row["id"]),
                )
        st.download_button(
            t("revision.export_responses"),
            response_table_markdown(rows),
            file_name="responses-to-reviewers.md",
        )
