"""Mixed-methods and methods-section planner cards."""

from __future__ import annotations

import html
import secrets

import streamlit as st

from mentor.i18n import t
from mentor.methods.content import load_mixed
from mentor.methods.planner import (
    GUIDELINES,
    auto_status,
    grouped_planner_items,
    guidelines_for,
    planner_items,
    planner_markdown,
)
from mentor.textsafe import markdown_escape


def _delete_joint_row(plan, row_ids, index):
    """Remove a row and only its id so surviving widgets retain their identities."""
    if 0 <= index < len(plan.joint_display):
        plan.joint_display.pop(index)
        row_ids.pop(index)


def _mixed(plan, cfg):
    designs = load_mixed()
    ids = [x["id"] for x in designs]
    selected = st.selectbox(
        t("methods.mixed_design"),
        range(len(designs)),
        index=ids.index(plan.mixed_design_id) if plan.mixed_design_id in ids else 0,
        format_func=lambda i: designs[i]["title_vi" if st.session_state.ui_language == "vi" else "title"],
        key="methods-mixed-design",
    )
    row = designs[selected]
    with st.container(border=True):
        st.markdown("### " + (row["title_vi"] if st.session_state.ui_language == "vi" else row["title"]))
        st.markdown(f"**{t('methods.mixed.when')}**")
        st.write(row["when_vi"] if st.session_state.ui_language == "vi" else row["when"])
        st.html(
            "<div style='display:flex;align-items:center;justify-content:center;gap:8px;flex-wrap:wrap;"
            "padding:16px;background:#EEEBFE;border-radius:12px'>"
            + "".join(
                "<span style='background:white;padding:10px;border-radius:8px'>" + html.escape(x) + "</span>"
                for x in row["sequence" if st.session_state.ui_language != "vi" else "sequence_vi"]
                .replace("→", "|→|")
                .split("|")
            )
            + "</div>"
        )
        st.markdown(f"**{t('methods.mixed.integration')}**")
        st.write(
            row["integration_point_vi"] if st.session_state.ui_language == "vi" else row["integration_point"]
        )
        st.markdown(f"**{t('methods.mixed.watch_out')}**")
        st.write(row["watch_out_vi"] if st.session_state.ui_language == "vi" else row["watch_out"])
        if st.button(t("methods.use_design"), key="methods-use-mixed-design"):
            plan.mixed_design_id = row["id"]
            plan.approach = "mixed"
            st.toast(t("methods.saved_confirmation"))
    owner = id(plan)
    if st.session_state.get("methods-joint-row-owner") != owner:
        st.session_state["methods-joint-row-owner"] = owner
        st.session_state["methods-joint-row-ids"] = [secrets.token_hex(4) for _ in plan.joint_display]
    row_ids = st.session_state.setdefault("methods-joint-row-ids", [])
    while len(row_ids) < len(plan.joint_display):
        row_ids.append(secrets.token_hex(4))
    for i, row in enumerate(plan.joint_display):
        row_id = row_ids[i]
        with st.container(border=True):
            for key in ("topic", "quant", "qual", "inference"):
                row[key] = st.text_input(
                    t(f"methods.joint.{key}"), row.get(key, ""), max_chars=cfg.methods.note_chars,
                    key=f"joint-{row_id}-{key}"
                )
        st.button(
            t("methods.delete"),
            key=f"joint-delete-{row_id}",
            on_click=_delete_joint_row,
            args=(plan, row_ids, i),
        )
    if len(plan.joint_display) < 30 and st.button(t("methods.joint_add"), key="joint-add"):
        plan.joint_display.append({"topic": "", "quant": "", "qual": "", "inference": ""})
        row_ids.append(secrets.token_hex(4))
        st.rerun()
    headings = [t(f"methods.joint.{key}") for key in ("topic", "quant", "qual", "inference")]
    md = (
        "# " + t("methods.joint_display_title") + "\n\n| " + " | ".join(headings) + " |\n"
        "|---|---|---|---|\n"
        + "\n".join(
            "| "
            + " | ".join(
                markdown_escape(r.get(k, "")).replace("\n", " ")
                for k in ("topic", "quant", "qual", "inference")
            )
            + " |"
            for r in plan.joint_display
        )
    )
    if any(
        any(str(r.get(k, "")).strip() for k in ("topic", "quant", "qual", "inference"))
        for r in plan.joint_display
    ):
        st.download_button(t("methods.joint_export_md"), md, "joint-display.md", key="joint-display-export")


def _planner(plan):
    approach = st.selectbox(
        t("methods.planner_approach"),
        ["quantitative", "qualitative", "mixed"],
        index=["quantitative", "qualitative", "mixed"].index(plan.approach)
        if plan.approach in {"quantitative", "qualitative", "mixed"}
        else 0,
        format_func=lambda x: t(f"methods.approach.{x}"),
        key="methods-planner-approach",
    )
    items = planner_items(approach)
    auto = auto_status(plan)
    done = 0
    for _section, section_items in grouped_planner_items(items):
        st.markdown(
            "### " + section_items[0]["section_vi" if st.session_state.ui_language == "vi" else "section"]
        )
        for item in section_items:
            key = item.get("auto")
            automatic = bool(key and auto.get(key))
            if key:
                st.session_state[f"planner-auto-{item['id']}"] = automatic
                st.checkbox(
                    item["hint_vi" if st.session_state.ui_language == "vi" else "hint"]
                    + (" · " + t("methods.done_lab") if automatic else ""),
                    value=automatic,
                    key=f"planner-auto-{item['id']}",
                    disabled=True,
                )
                checked = automatic
            else:
                st.session_state.setdefault(
                    f"planner-tick-{item['id']}", plan.planner_ticks.get(item["id"], False)
                )
                checked = st.checkbox(
                    item["hint_vi" if st.session_state.ui_language == "vi" else "hint"],
                    key=f"planner-tick-{item['id']}",
                )
                plan.planner_ticks[item["id"]] = checked
            done += checked
            if item.get("tool"):
                from mentor.ui.methods import go_to_mode

                st.button(
                    t("methods.open_tool"),
                    key=f"planner-open-{item['id']}",
                    on_click=go_to_mode,
                    args=(item["tool"],),
                )
    st.progress(done / len(items) if items else 0)
    st.caption(t("methods.planner_progress", done=done, total=len(items)))
    links = " · ".join(
        f"[{GUIDELINES[key][0]}]({GUIDELINES[key][1]})" for key in guidelines_for(approach, plan.design_id)
    )
    links += f" · [{GUIDELINES['equator'][0]}]({GUIDELINES['equator'][1]})"
    st.markdown(t("methods.guideline_fit", links=links), unsafe_allow_html=False)
    st.markdown("### " + t("methods.ethics"))
    st.caption(t("methods.consent_note"))
    consent = t("methods.consent_template")
    checklist = t("methods.data_checklist")
    st.download_button(
        t("methods.consent_download"), consent, "consent-template.md", key="consent-template-download"
    )
    st.download_button(
        t("methods.data_download"), checklist, "data-management-checklist.md", key="data-checklist-download"
    )
    st.download_button(
        t("methods.outline_download"),
        planner_markdown(
            approach,
            items,
            auto,
            plan.planner_ticks,
            st.session_state.ui_language,
            design_id=plan.design_id,
        ),
        "methods-outline.md",
        key="methods-outline-download",
    )


def render_plan_mode(plan, mode, cfg):
    if mode == "mixed":
        _mixed(plan, cfg)
    elif mode == "planner":
        _planner(plan)
