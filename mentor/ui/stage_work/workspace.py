"""Shared stage workspace card used across all eight workflow stages."""

from __future__ import annotations

from html import escape

import streamlit as st

from mentor.i18n import stage_title, t
from mentor.stages import STAGES, stage_by_id
from mentor.stages_work.checklist import auto_done
from mentor.stages_work.content import load_workspace
from mentor.ui.cards import render_heading


def _tab_state(key: str, labels: list[str]) -> None:
    """Keep a translated tab selection valid after a language switch."""
    selected = st.session_state.get(key)
    previous = st.session_state.get(f"{key}-labels", [])
    if selected not in labels:
        index = previous.index(selected) if selected in previous else 0
        st.session_state[key] = labels[min(index, len(labels) - 1)]
    st.session_state[f"{key}-labels"] = labels


def _prefill(text: str) -> None:
    """Put a starter question in the chat widget before it is created."""
    st.session_state["chat-input"] = text
    st.session_state["workspace-starter-clicked"] = True


def _mark_done(project) -> None:
    """Complete this stage and move the student forward without making a call."""
    current = project.current_stage_id
    project.stage_progress[current] = 100
    index = next(i for i, stage in enumerate(STAGES) if stage.id == current)
    if index < len(STAGES) - 1:
        project.current_stage_id = STAGES[index + 1].id


def _render_tools(project, cfg, stage_id: str) -> None:
    if stage_id in {"topic_gap", "research_questions"}:
        from mentor.ui.stage_work.research_questions import render_research_questions
        from mentor.ui.stage_work.topic_gap import render_topic_gap

        (render_topic_gap if stage_id == "topic_gap" else render_research_questions)(project, cfg)
    elif stage_id == "methodology":
        from mentor.ui.stage_work.methodology import render_methodology

        render_methodology(project, cfg)
    elif stage_id == "literature_review":
        from mentor.ui.stage_work.literature_review import render_literature_review

        render_literature_review(project, cfg)
    elif stage_id == "outline":
        from mentor.ui.stage_work.outline import render_outline

        render_outline(project, cfg)
    elif stage_id in {"drafting", "revision", "submission"}:
        from mentor.ui.stage_work.drafting import render_drafting
        from mentor.ui.stage_work.revision import render_revision
        from mentor.ui.stage_work.submission import render_submission

        {"drafting": render_drafting, "revision": render_revision, "submission": render_submission}[stage_id](
            project, cfg
        )
    else:
        st.caption(t("workspace.later_tools"))


def render_workspace(project, cfg) -> None:
    """Render stage goal, checklist, tools, starter questions, and completion action."""
    stage = stage_by_id(project.current_stage_id)
    content = load_workspace()[stage.id]
    lang = st.session_state.get("ui_language", "en")
    saved = project.stage_work.setdefault(stage.id, {})
    with st.container(key="card-workspace", border=True):
        render_heading(stage.icon, t("workspace.heading", number=str(stage.number), title=stage_title(stage)))
        st.write(content["goal_vi"] if lang == "vi" else content["goal"])
        st.markdown(f"**{t('workspace.produce')}**")
        complete = 0
        for item in content["produce"]:
            item_id = item["id"]
            label = item["label_vi"] if lang == "vi" else item["label"]
            rule = item.get("auto")
            if rule:
                done = auto_done(rule, project)
                complete += int(done)
                marker = t("workspace.auto_suffix")
                st.markdown(
                    f"{'✓' if done else '○'} {escape(label)} "
                    f"<span style='opacity:.65'>· {escape(marker)}</span>",
                    unsafe_allow_html=True,
                )
            else:
                ticks = saved.setdefault("ticks", {})
                key = f"sw-tick-{stage.id}-{item_id}"
                st.session_state.setdefault(key, ticks.get(item_id, False))
                st.checkbox(label, key=key)
                ticks[item_id] = bool(st.session_state[key])
                complete += int(ticks[item_id])
        st.caption(t("workspace.done_count", done=str(complete), total=str(len(content["produce"]))))
        _render_tools(project, cfg, stage.id)
        st.markdown(f"**{t('workspace.starters')}**")
        for index, starter in enumerate(content["starters"]):
            text = starter["text_vi"] if lang == "vi" else starter["text"]
            st.button(text, key=f"sw-starter-{stage.id}-{index}", on_click=_prefill, args=(text,))
        from mentor.config import has_api_key

        provider = st.session_state.get("llm_provider", cfg.llm.provider)
        if not has_api_key(cfg, provider):
            message = (
                "workspace.chat_needs_key_after_click"
                if st.session_state.get("workspace-starter-clicked")
                else "workspace.chat_needs_key"
            )
            st.caption(t(message))
        button_label = t("workspace.mark_done_last") if stage.number == 8 else t("workspace.mark_done")
        st.button(
            button_label, key=f"sw-mark-done-{stage.id}", type="primary", on_click=_mark_done, args=(project,)
        )
