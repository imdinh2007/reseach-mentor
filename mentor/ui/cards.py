"""Reusable cards for the project dashboard."""

from datetime import UTC, date, datetime
from html import escape

import streamlit as st

from mentor.i18n import stage_title, t
from mentor.models import Project, stage_progress_counts
from mentor.stages import STAGES, stage_by_id


def progress_ring_svg(percent: int, label: str) -> str:
    """Build an accessible SVG progress ring with a clamped percentage."""
    value = max(0, min(100, int(percent)))
    circumference = 2 * 3.14159 * 45
    offset = circumference * (1 - value / 100)
    return (
        f'<svg class="mentor-ring" viewBox="0 0 120 120" role="img" aria-label="{escape(label)}: {value}%">'
        '<circle cx="60" cy="60" r="45" fill="none" stroke="#ECEEF4" stroke-width="10"/>'
        f'<circle cx="60" cy="60" r="45" fill="none" stroke="#6D5DF6" stroke-width="10" '
        f'stroke-linecap="round" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{offset:.2f}" '
        'transform="rotate(-90 60 60)"/>'
        f'<text x="60" y="65" text-anchor="middle" class="mentor-ring-label">{value}%</text></svg>'
    )


def render_header(project: Project) -> None:
    """Render the project title, progress context, and project action."""
    stage = stage_by_id(project.current_stage_id)
    subline = t(
        "header.progress",
        percent=str(project.overall_progress()),
        number=str(stage.number),
        title=stage_title(stage),
    )
    left, menu_col, right = st.columns([5, 1, 1])
    with left:
        st.markdown(
            f'<div class="mentor-header"><div><h1>{escape(project.name)}</h1>'
            f'<div class="mentor-subline">{escape(subline)}</div></div></div>',
            unsafe_allow_html=True,
        )
    with menu_col:
        from mentor.ui.projects import render_projects_menu

        render_projects_menu(project, st.session_state["_app_config"])
    with right:
        label = t("header.cta_edit") if project.details.is_complete() else t("header.cta_setup")
        if st.button(label, key="header-cta", type="primary", use_container_width=True):
            st.session_state.editing_details = True
            st.session_state.details_auto_opened = False
            st.session_state.details_errors = {}
            st.rerun()
    save_error = st.session_state.get("save_error")
    from mentor.ui.persistence import storage_error_text

    status = storage_error_text(save_error) if save_error else t("storage.saved")
    st.markdown(
        f'<div style="color:#6B7085;font-size:12px;margin-top:-10px">{status}</div>', unsafe_allow_html=True
    )


def render_heading(icon: str, title: str, pill: str | None = None, pill_title: str | None = None) -> None:
    """Render a compact, single-row card title with a Material Symbols icon."""
    if pill is not None:
        title_attr = f' title="{escape(pill_title)}"' if pill_title else ""
        pill_html = f'<span class="mentor-chat-pill"{title_attr}>{escape(pill)}</span>'
    else:
        pill_html = ""
    st.markdown(
        f'<div class="mentor-card-heading"><span class="mentor-card-icon">{escape(icon)}</span>'
        f'<div class="mentor-section-title">{escape(title)}</div>{pill_html}</div>',
        unsafe_allow_html=True,
    )


def _render_stats(project: Project) -> None:
    counts = stage_progress_counts(project.stage_progress, project.current_stage_id)
    days = (project.details.deadline - date.today()).days if project.details.deadline else None
    stats = (
        (t("stats.done"), counts["done"]),
        (t("stats.in_progress"), counts["in_progress"]),
        (t("stats.not_started"), counts["not_started"]),
        (
            t("stats.days_overdue") if days is not None and days < 0 else t("stats.days_to_deadline"),
            abs(days) if days is not None and days < 0 else days if days is not None else "—",
        ),
    )
    cols = st.columns(4)
    for col, (label, value) in zip(cols, stats, strict=True):
        with col:
            st.markdown(
                f'<div class="mentor-stat"><strong>{value}</strong><span>{label}</span></div>',
                unsafe_allow_html=True,
            )


def render_progress_card(project: Project) -> None:
    """Render the completion ring and compact project statistics."""
    with st.container(key="card-progress"):
        render_heading("donut_large", t("card.progress.title"))
        overall = project.overall_progress()
        st.markdown(
            f'<div class="mentor-ring-wrap">{progress_ring_svg(overall, t("ring.aria"))}'
            f"<span>{escape(t('ring.complete'))}</span></div>",
            unsafe_allow_html=True,
        )
        _render_stats(project)


def render_stage_progress_card(project: Project) -> None:
    """Render a compact row for each paper-writing stage."""
    with st.container(key="card-stage-progress"):
        render_heading("checklist", t("card.stage_progress.title"))
        stage = stage_by_id(project.current_stage_id)
        current_value = project.stage_progress.get(stage.id, 0)
        steps = (0, 25, 50, 75, 100)
        display_value = min(steps, key=lambda step: abs(step - current_value))
        labels = {t(f"progress.level.{step}"): step for step in steps}
        slider_key = f"current-stage-progress-{st.session_state.get('ui_language', 'en')}"
        st.session_state[slider_key] = next(label for label, step in labels.items() if step == display_value)
        st.session_state["progress-stage-id"] = stage.id
        st.select_slider(
            stage_title(stage),
            options=list(labels),
            key=slider_key,
            on_change=_save_current_progress,
            args=(project, stage.id, slider_key, labels),
        )
        if current_value == 100 and stage.number < len(STAGES):
            if st.button(t("progress.next_stage"), key="next-stage", type="secondary"):
                project.current_stage_id = STAGES[stage.number].id
                st.session_state["progress-stage-id"] = None
                project.updated_at = datetime.now(UTC).isoformat()
                st.rerun()
        for stage in STAGES:
            value = project.stage_progress.get(stage.id, 0)
            active = " active" if stage.id == project.current_stage_id else ""
            st.markdown(
                f'<div class="mentor-stage-row{active}">'
                f'<span class="mentor-stage-name">{escape(stage_title(stage))}</span>'
                f'<span class="mentor-stage-value">{value}%</span><div class="mentor-stage-track">'
                f'<div class="mentor-stage-fill" style="width:{value}%"></div></div></div>',
                unsafe_allow_html=True,
            )


def _save_current_progress(project: Project, stage_id: str, widget_key: str, labels: dict[str, int]) -> None:
    """Save the slider value to the stage that was active when it changed."""
    project.stage_progress[stage_id] = labels[st.session_state[widget_key]]
    project.updated_at = datetime.now(UTC).isoformat()


def render_placeholder_card(key: str, title: str, icon: str, text: str) -> None:
    """Show a card for a feature that will be built in a later stage."""
    with st.container(key=f"card-{key}"):
        render_heading(icon, title)
        st.markdown(f'<div class="mentor-empty">{escape(text)}</div>', unsafe_allow_html=True)
