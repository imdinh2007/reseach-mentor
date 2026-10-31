"""Stage 6 tracker, move checklist, and writing log."""

import json
import uuid
from datetime import date
from pathlib import Path

import streamlit as st

from mentor.gym.bank import load_banks
from mentor.i18n import t
from mentor.stages_work.content import section_moves
from mentor.stages_work.drafting import count_words, section_progress, section_word_counts, writing_streak
from mentor.textsafe import markdown_escape
from mentor.ui.assistant_panel import set_assistant_text
from mentor.ui.stage_work.draft_source import current_draft
from mentor.ui.stage_work.workspace import _tab_state


def _save_count(project, sid, source, key):
    sw = project.stage_work.setdefault("drafting", {})
    tracker = sw.setdefault("tracker", {})
    words = int(st.session_state.get(key, 0))
    old = tracker.get(sid, {})
    status = old.get("status", "not_started" if words == 0 else "drafting")
    tracker[sid] = {
        "current_words": words,
        "source": source,
        "updated": date.today().isoformat(),
        "status": status,
    }
    st.session_state[key] = words
    st.session_state[f"sw6-status-{sid}"] = status


def _status(project, sid, key):
    value = st.session_state[key]
    tracker = project.stage_work.setdefault("drafting", {}).setdefault("tracker", {})
    row = tracker.setdefault(sid, {})
    row.setdefault("current_words", 0)
    row.setdefault("source", "manual")
    row.setdefault("updated", date.today().isoformat())
    row["status"] = value


def _save_value(project, sid, source, words, widget=None):
    if widget and words > 1000000:
        st.session_state["drafting-count-too-large"] = True
        return
    sw = project.stage_work.setdefault("drafting", {})
    old = sw.setdefault("tracker", {}).get(sid, {})
    status = old.get("status", "not_started" if words == 0 else "drafting")
    sw["tracker"][sid] = {
        "current_words": words,
        "source": source,
        "updated": date.today().isoformat(),
        "status": status,
    }
    if widget:
        st.session_state[widget] = words
    st.session_state[f"sw6-status-{sid}"] = status


def _save_paste(project, sid, key, widget, limit):
    text = st.session_state.get(key, "")
    if len(text) > limit:
        st.session_state["draft-paste-too-long"] = True
        return
    _save_value(project, sid, "paste", count_words(text), widget)


def _toggle_move(project, sid, index, key, function_key=None):
    rows = project.stage_work.setdefault("drafting", {}).setdefault("moves", {}).setdefault(sid, [])
    if function_key:
        project.stage_work["drafting"].setdefault("section_functions", {})[sid] = st.session_state[
            function_key
        ]
    checked = bool(st.session_state[key])
    if checked and index not in rows:
        rows.append(index)
    if not checked and index in rows:
        rows.remove(index)


def _choose_function(project, sid, key, label_to_id):
    label = st.session_state[key]
    saved = project.stage_work.setdefault("drafting", {})
    functions = saved.setdefault("section_functions", {})
    selected = label_to_id[label]
    if functions.get(sid) != selected:
        saved.setdefault("moves", {}).pop(sid, None)
        for widget in list(st.session_state):
            if widget.startswith(f"sw6-move-{sid}-"):
                del st.session_state[widget]
    functions[sid] = selected


def _append_phrase(phrase, limit):
    value = st.session_state.get("assistant-text", "") + " " + phrase
    if len(value) > limit:
        st.session_state["drafting-phrase-too-long"] = True
        return
    set_assistant_text(value)


def _add_log(project, key_words, key_note, key_section, limit, note_limit):
    sw = project.stage_work.setdefault("drafting", {})
    rows = sw.setdefault("log", [])
    if len(rows) >= limit:
        st.session_state["draft-log-error"] = True
        return
    note = st.session_state.get(key_note, "")
    if len(note) > note_limit:
        st.session_state["draft-note-too-long"] = True
        return
    rows.append(
        {
            "id": f"log-{uuid.uuid4().hex}",
            "date": date.today().isoformat(),
            "words": int(st.session_state[key_words]),
            "section_id": st.session_state.get(key_section) or None,
            "note": note,
            "total": st.session_state.get("draft-log-total"),
        }
    )
    st.session_state.pop("draft-log-total", None)


def _prefill_change(project, key_words):
    total = sum(
        row.get("current_words", 0)
        for row in project.stage_work.get("drafting", {}).get("tracker", {}).values()
    )
    logs = project.stage_work.get("drafting", {}).get("log", [])
    previous = next((row.get("total") for row in reversed(logs) if isinstance(row.get("total"), int)), 0)
    change = max(0, total - previous)
    if change > 100000:
        st.session_state["draft-log-prefill-too-large"] = True
        return
    st.session_state[key_words] = change
    st.session_state["draft-log-total"] = total


def _delete_log(project, ident):
    project.stage_work.setdefault("drafting", {})["log"] = [
        r for r in project.stage_work.get("drafting", {}).get("log", []) if r["id"] != ident
    ]


def render_drafting(project, cfg):
    saved = project.stage_work.setdefault("drafting", {})
    sections = project.stage_work.get("outline", {}).get("sections", [])
    labels = [t("drafting.tab.tracker"), t("drafting.tab.moves"), t("drafting.tab.log")]
    key = "sw6-drafting-tab"
    _tab_state(key, labels)
    tabs = st.tabs(labels, key=key, on_change="rerun")
    with tabs[0]:
        if not sections:
            st.info(t("drafting.no_outline"))
            st.button(
                t("drafting.go_outline"),
                key="sw6-go-outline",
                on_click=lambda: setattr(project, "current_stage_id", "outline"),
            )
            return
        draft, body, _ = current_draft(cfg)
        counts = section_word_counts(body, {s["id"]: s.get("heading", "") for s in sections}) if draft else {}
        tracker = saved.setdefault("tracker", {})
        progress = section_progress(sections, tracker)
        st.table(
            [
                {
                    t("drafting.heading"): markdown_escape(row["heading"]),
                    t("drafting.target_col"): row["target"] if row["target"] else "—",
                    t("drafting.current_col"): row["current"],
                    t("drafting.percent_col"): f"{row['percent']:.1f}%"
                    if row["percent"] is not None
                    else "—",
                    t("drafting.status"): t(f"drafting.status.{row['status']}"),
                    t("drafting.flag"): t("drafting.over_budget")
                    if row["over_budget"]
                    else (t("drafting.short") if row["short"] else ""),
                }
                for row in progress["rows"]
            ]
        )
        st.progress(min(progress["percent"] / 100, 1.0))
        st.caption(
            t(
                "drafting.progress",
                current=str(progress["current"]),
                target=str(progress["target"]),
                percent=f"{progress['percent']:.1f}",
            )
        )
        section_key = "sw6-tracker-section"
        st.session_state.setdefault(section_key, sections[0]["id"])
        sid = st.selectbox(
            t("drafting.section"), [s["id"] for s in sections], key=section_key,
            format_func=lambda value: next(s.get("heading", "") for s in sections if s["id"] == value),
        )
        section = next(s for s in sections if s["id"] == sid)
        row = tracker.get(sid, {})
        widget = f"sw6-words-{sid}"
        st.session_state.setdefault(widget, row.get("current_words", 0))
        st.number_input(
            t("drafting.current_words"), min_value=0, max_value=1000000, step=1, key=widget
        )
        st.button(
            t("drafting.save_manual"), key=f"sw6-save-{sid}", on_click=_save_count,
            args=(project, sid, "manual", widget),
        )
        if draft:
            draft_count = counts.get(sid)
            if draft_count is None:
                st.caption(t("drafting.not_found"))
            st.button(
                t("drafting.count_draft"), key=f"sw6-count-{sid}", disabled=draft_count is None,
                on_click=_save_value, args=(project, sid, "draft", draft_count or 0, widget),
            )
        paste = f"sw6-paste-{sid}"
        st.session_state.setdefault(paste, "")
        st.text_area(t("drafting.paste_section"), key=paste)
        st.button(
            t("drafting.count_paste"), key=f"sw6-paste-count-{sid}",
            disabled=not st.session_state.get(paste, "").strip(), on_click=_save_paste,
            args=(project, sid, paste, widget, cfg.stages.section_text_chars),
        )
        if st.session_state.pop("drafting-count-too-large", False):
            st.error(t("drafting.count_too_large"))
        if st.session_state.pop("draft-paste-too-long", False):
            st.error(t("drafting.paste_too_long", chars=str(cfg.stages.section_text_chars)))
        status_key = f"sw6-status-{sid}"
        current_status = row.get("status", "not_started" if row.get("current_words", 0) == 0 else "drafting")
        if current_status not in {"not_started", "drafting", "drafted", "revised"}:
            current_status = "not_started"
        if st.session_state.get(status_key) not in {"not_started", "drafting", "drafted", "revised"}:
            st.session_state[status_key] = current_status
        st.session_state.setdefault(status_key, current_status)
        status_values = ("not_started", "drafting", "drafted", "revised")
        status_labels = {value: t(f"drafting.status.{value}") for value in status_values}
        st.selectbox(
            t("drafting.status"),
            list(status_labels),
            format_func=status_labels.get,
            key=status_key, on_change=_status, args=(project, sid, status_key),
        )
    with tabs[1]:
        if not sections:
            st.info(t("drafting.no_outline"))
            return
        move_section_key = "sw6-move-section"
        st.session_state.setdefault(move_section_key, sections[0]["id"])
        sid = st.selectbox(
            t("drafting.section"),
            [s["id"] for s in sections],
            format_func=lambda x: next(s["heading"] for s in sections if s["id"] == x),
            key=move_section_key,
        )
        section = next(s for s in sections if s["id"] == sid)
        moves = []
        role_function = None
        for typ in __import__("mentor.stages_work.content", fromlist=["load_paper_types"]).load_paper_types():
            if typ.get("id") != project.stage_work.get("outline", {}).get("paper_type"):
                continue
            typed = next(
                (row for row in typ["sections"] if row["id"] == section.get("type_section_id")), None
            )
            if typed:
                moves = typed.get("moves", [])
                roles = typed.get("role", [])
                roles = [roles] if isinstance(roles, str) else roles
                role_function = next(
                    (
                        "literature_review" if role in {"background", "literature review"} else role
                        for role in roles
                        if role
                        in {
                            "introduction",
                            "background",
                            "literature review",
                            "methods",
                            "results",
                            "discussion",
                            "conclusion",
                        }
                    ),
                    None,
                )
                break
        functions = json.loads(
            (Path(__file__).resolve().parents[3] / "data/stages/section_functions.json").read_text()
        )
        function_id = role_function or saved.setdefault("section_functions", {}).get(sid)
        if not role_function:
            function_key = f"sw6-function-{sid}"
            language = st.session_state.get("ui_language")
            label_key = "title_vi" if language == "vi" else "title"
            label_to_id = {row["id"]: row["id"] for row in functions}
            initial_function = next((row for row in functions if row["id"] == function_id), functions[0])
            st.session_state.setdefault(function_key, initial_function["id"])
            if st.session_state.get(function_key) not in label_to_id:
                st.session_state[function_key] = initial_function["id"]
            st.selectbox(
                t("drafting.function"),
                list(label_to_id),
                format_func=lambda value: next(row[label_key] for row in functions if row["id"] == value),
                key=function_key,
                on_change=_choose_function,
                args=(project, sid, function_key, label_to_id),
            )
            function_id = st.session_state[function_key]
            saved.setdefault("section_functions", {})[sid] = function_id
        function = next((row for row in functions if row["id"] == function_id), {})
        moves = section_moves(section, project.stage_work.get("outline", {}).get("paper_type"), function_id)
        saved_moves = saved.setdefault("moves", {}).setdefault(sid, [])
        for i, move in enumerate(moves):
            value = i in saved_moves
            move_key = f"sw6-move-{sid}-{i}"
            st.session_state.setdefault(move_key, value)
            st.checkbox(
                move.get("text_vi" if st.session_state.get("ui_language") == "vi" else "text", ""),
                key=move_key,
                on_change=_toggle_move,
                args=(project, sid, i, move_key, None),
            )
        banks = load_banks(Path(__file__).resolve().parents[3] / "data/gym")
        sections_for_function = set(function.get("phrase_sections", []))
        phrases = [phrase for phrase in banks.phrases if phrase.section in sections_for_function]
        phrase_sections = sorted(sections_for_function)
        if phrases and phrase_sections:
            phrase_section_key = "sw6-phrase-section"
            initial_section = phrase_sections[0]
            st.session_state.setdefault(phrase_section_key, initial_section)
            if st.session_state.get(phrase_section_key) not in phrase_sections:
                st.session_state[phrase_section_key] = initial_section
            section_labels = {value: t(f"drafting.phrase_section.{value}") for value in phrase_sections}
            phrase_section = st.selectbox(
                t("drafting.phrase_section"), phrase_sections,
                format_func=section_labels.get,
                key=phrase_section_key,
            )
            options = [p for p in phrases if p.section == phrase_section]
            phrase_key = "sw6-phrase-choice"
            phrases_by_id = {phrase.phrase: phrase for phrase in options}
            phrase_labels = {
                phrase.phrase: (
                    f"{phrase.phrase} — "
                    f"{phrase.use_vi if st.session_state.get('ui_language') == 'vi' else phrase.use}"
                )
                for phrase in options
            }
            st.session_state.setdefault(phrase_key, next(iter(phrases_by_id), ""))
            if st.session_state.get(phrase_key) not in phrases_by_id:
                st.session_state[phrase_key] = next(iter(phrases_by_id), "")
            selected_phrase = st.selectbox(
                t("drafting.phrase"), list(phrases_by_id),
                format_func=phrase_labels.get,
                key=phrase_key,
            )
            st.button(
                t("drafting.add_phrase"), key="sw6-add-phrase", disabled=not options,
                on_click=_append_phrase,
                args=(selected_phrase, cfg.assistant.max_paragraph_chars),
            )
        if st.session_state.pop("drafting-phrase-too-long", False):
            st.error(t("drafting.phrase_too_long", chars=str(cfg.assistant.max_paragraph_chars)))
    with tabs[2]:
        logs = saved.setdefault("log", [])
        wordkey = "sw6-log-words"
        st.session_state.setdefault(wordkey, 0)
        st.number_input(t("drafting.words"), 0, 100000, step=1, key=wordkey)
        sections_options = [""] + [s["id"] for s in sections]
        st.session_state.setdefault("sw6-log-section", "")
        st.selectbox(
            t("drafting.section"),
            sections_options,
            key="sw6-log-section",
            format_func=lambda x: next((s["heading"] for s in sections if s["id"] == x), ""),
        )
        note = "sw6-log-note"
        st.session_state.setdefault(note, "")
        st.text_input(t("drafting.note"), key=note)
        st.button(
            t("drafting.use_change"),
            key="sw6-log-change",
            on_click=_prefill_change,
            args=(project, wordkey),
        )
        if st.session_state.pop("draft-log-prefill-too-large", False):
            st.error(t("drafting.prefill_too_large"))
        st.button(
            t("drafting.add_log"),
            key="sw6-log-add",
            on_click=_add_log,
            args=(
                project,
                wordkey,
                note,
                "sw6-log-section",
                cfg.stages.max_log_entries,
                cfg.stages.log_note_chars,
            ),
        )
        if st.session_state.pop("draft-log-error", False):
            st.error(t("drafting.log_full"))
        if st.session_state.pop("draft-note-too-long", False):
            st.error(t("drafting.note_too_long", chars=str(cfg.stages.log_note_chars)))
        st.metric(t("drafting.streak"), writing_streak(logs, date.today()))
        st.metric(t("drafting.total_logged"), sum(r["words"] for r in logs))
        daily = {}
        daily_all = {}
        for row in logs:
            daily_all[row["date"]] = daily_all.get(row["date"], 0) + row["words"]
            day_age = (date.today() - date.fromisoformat(row["date"])).days
            if 0 <= day_age < 30:
                daily[row["date"]] = daily.get(row["date"], 0) + row["words"]
        if daily:
            st.bar_chart(daily)
        if daily_all:
            best_day = max(daily_all.items(), key=lambda item: item[1])
            st.caption(t("drafting.best_day", day=best_day[0], words=str(best_day[1])))
        for row in logs:
            st.write(f"{row['date']} · {row['words']} {t('drafting.words_label')}")
            st.button(
                t("drafting.delete"),
                key=f"sw6-del-{row['id']}",
                on_click=_delete_log,
                args=(project, row["id"]),
            )


def _set_count(key):
    # This placeholder keeps text out of saved state; count it immediately when clicked.
    return count_words(st.session_state.get(key, ""))
