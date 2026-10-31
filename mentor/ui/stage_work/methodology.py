"""Methodology overview and embedded Methods Lab tabs."""

from __future__ import annotations

import streamlit as st

from mentor.i18n import t
from mentor.methods.planner import auto_status, grouped_planner_items, planner_items
from mentor.stages_work.alignment import alignment_status
from mentor.stages_work.content import load_alignment_rules
from mentor.ui.methods import go_to_mode, render_methods_page


def _open(mode):
    go_to_mode(mode)
    st.session_state["sw-methodology-tab"] = t("sw4.tab_lab")


def _planner_tick(plan, item, key):
    plan.planner_ticks[item] = bool(st.session_state.get(key))


def _mode_title(mode, project):
    from mentor.methods.content import load_approaches, load_designs, load_mixed, load_tests

    plan = project.methods
    if mode == "approach":
        return t(f"methods.approach.{plan.approach}") if plan.approach else t("sw4.not_chosen")
    if mode == "design":
        found = next((x for x in load_designs() if x.id == plan.design_id), None)
        return (
            (found.title_vi if st.session_state.get("ui_language") == "vi" else found.title)
            if found
            else t("sw4.not_chosen")
        )
    if mode == "test":
        found = next((x for x in load_tests() if x.id == plan.test_id), None)
        return (
            (found.title_vi if st.session_state.get("ui_language") == "vi" else found.title)
            if found
            else t("sw4.not_chosen")
        )
    if mode == "sample":
        return str(plan.power[-1].get("n_total", "")) if plan.power else t("sw4.not_calculated")
    if mode == "qual":
        found = next((x for x in load_approaches() if x["id"] == plan.qual_approach_id), None)
        return (
            found.get("title_vi" if st.session_state.get("ui_language") == "vi" else "title", "")
            if found
            else t("sw4.not_chosen")
        )
    if mode == "mixed":
        found = next((x for x in load_mixed() if x["id"] == plan.mixed_design_id), None)
        return (
            found.get("title_vi" if st.session_state.get("ui_language") == "vi" else "title", "")
            if found
            else t("sw4.not_chosen")
        )
    return t("sw4.not_chosen")


def _overview(project):
    plan = project.methods
    rows = [
        ("approach", "chooser"),
        ("design", "chooser"),
        ("test", "tests"),
        ("sample", "power"),
        ("qual", "approaches"),
        ("mixed", "mixed"),
    ]
    labels = {
        "approach": "sw4.approach",
        "design": "sw4.design",
        "test": "sw4.test",
        "sample": "sw4.sample",
        "qual": "sw4.qual",
        "mixed": "sw4.mixed",
    }
    for name, mode in rows:
        left, right = st.columns([4, 1])
        left.write(f"**{t(labels[name])}:** {_mode_title(name, project)}")
        right.button(t("sw4.open"), key=f"sw4-open-{name}", on_click=_open, args=(mode,))
    st.markdown(f"**{t('sw4.progress')}**")
    if not plan.approach:
        st.info(t("sw4.no_approach"))
        st.button(t("sw4.open_chooser"), key="sw4-open-chooser", on_click=_open, args=("chooser",))
        return
    items = planner_items(plan.approach)
    grouped = grouped_planner_items(items)
    auto = auto_status(plan)
    total = len(items)
    done = sum(
        bool(auto.get(x.get("auto"), False) if x.get("auto") else plan.planner_ticks.get(x["id"], False))
        for x in items
    )
    st.progress(done / total if total else 0.0, text=t("sw4.done_total", done=str(done), total=str(total)))
    vi = st.session_state.get("ui_language") == "vi"
    for _section, rows in grouped:
        sec_done = sum(
            bool(auto.get(x.get("auto"), False) if x.get("auto") else plan.planner_ticks.get(x["id"], False))
            for x in rows
        )
        st.caption(f"{rows[0]['section_vi' if vi else 'section']} · {sec_done}/{len(rows)}")
    st.button(t("sw4.open_planner"), key="sw4-open-planner", on_click=_open, args=("planner",))


def _alignment(project):
    rq = project.stage_work.get("research_questions", {})
    plan = project.methods
    st.markdown(f"**{t('sw4.alignment_heading')}**")
    if rq.get("main_rq"):
        st.text(rq["main_rq"])
    status = alignment_status(
        rq.get("main_rq_type"), plan.approach, plan.design_id, plan.mixed_design_id, load_alignment_rules()
    )
    if "rq" in status["missing"]:
        st.info(t("sw4.missing_rq"))
        st.button(t("sw4.go_stage2"), key="sw4-go-stage2", on_click=_go_stage2, args=(project,))
    if "approach" in status["missing"]:
        st.info(t("sw4.missing_approach"))
        st.button(t("sw4.open_chooser"), key="sw4-open-alignment-chooser", on_click=_open, args=("chooser",))
    rules = {x["id"]: x for x in load_alignment_rules()}
    vi = st.session_state.get("ui_language") == "vi"
    for result in status["results"]:
        rule = rules.get(result["id"])
        text = (
            t("sw4.no_conflict")
            if result["id"] == "no_conflict"
            else (rule["message_vi"] if vi else rule["message"])
        )
        label = {"warning": t("sw4.warning"), "info": t("sw4.note"), "ok": t("sw4.ok")}[result["level"]]
        icon = {"warning": "⚠️", "info": "ℹ️", "ok": "✓"}[result["level"]]
        st.markdown(f"{icon} **{label}:** {text}")
        if rule and rule.get("open_mode"):
            st.button(
                t("sw4.open"), key=f"sw4-open-rule-{rule['id']}", on_click=_open, args=(rule["open_mode"],)
            )


def _go_stage2(project):
    project.current_stage_id = "research_questions"


def render_methodology(project, cfg):
    """Render overview and the original embedded Methods Lab."""
    from mentor.ui.stage_work.workspace import _tab_state

    labels = [t("sw4.tab_overview"), t("sw4.tab_lab")]
    _tab_state("sw-methodology-tab", labels)
    tabs = st.tabs(labels, key="sw-methodology-tab", on_change="rerun")
    with tabs[0]:
        _overview(project)
        _alignment(project)
    with tabs[1]:
        render_methods_page(cfg, embedded=True)
