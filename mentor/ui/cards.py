"""Reusable cards for the initial project dashboard."""

from datetime import date
from html import escape

import streamlit as st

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
    """Render the project title, progress context, and current-stage chip."""
    stage = stage_by_id(project.current_stage_id)
    st.markdown(
        f'<div class="mentor-header"><div><h1>{escape(project.name)}</h1>'
        f'<div class="mentor-subline">Overall progress {project.overall_progress()}% · '
        f'Stage {stage.number} of 8 · '
        f'{escape(stage.title)}</div></div><span class="mentor-stage-pill">Stage {stage.number} · '
        f"{escape(stage.title)}</span></div>",
        unsafe_allow_html=True,
    )


def _render_heading(icon: str, title: str) -> None:
    """Render a compact, single-row card title with a Material Symbols icon."""
    st.markdown(
        f'<div class="mentor-card-heading"><span class="mentor-card-icon">{escape(icon)}</span>'
        f'<div class="mentor-section-title">{escape(title)}</div></div>',
        unsafe_allow_html=True,
    )


def _render_stats(project: Project) -> None:
    counts = stage_progress_counts(project.stage_progress, project.current_stage_id)
    days = (project.details.deadline - date.today()).days if project.details.deadline else None
    stats = (
        ("Done", counts["done"]),
        ("In progress", counts["in_progress"]),
        ("Not started", counts["not_started"]),
        ("Days to deadline", days if days is not None else "—"),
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
        _render_heading("donut_large", "Research progress")
        overall = project.overall_progress()
        st.markdown(
            f'<div class="mentor-ring-wrap">{progress_ring_svg(overall, "Overall progress")}'
            "<span>complete</span></div>",
            unsafe_allow_html=True,
        )
        _render_stats(project)


def render_stage_progress_card(project: Project) -> None:
    """Render a compact row for each paper-writing stage."""
    with st.container(key="card-stage-progress"):
        _render_heading("checklist", "Stage progress")
        for stage in STAGES:
            value = project.stage_progress.get(stage.id, 0)
            active = " active" if stage.id == project.current_stage_id else ""
            st.markdown(
                f'<div class="mentor-stage-row{active}">'
                f'<span class="mentor-stage-name">{escape(stage.title)}</span>'
                f'<span class="mentor-stage-value">{value}%</span><div class="mentor-stage-track">'
                f'<div class="mentor-stage-fill" style="width:{value}%"></div></div></div>',
                unsafe_allow_html=True,
            )


def render_summary_card(project: Project) -> None:
    """Show every project detail and whether the profile is complete."""
    with st.container(key="card-summary"):
        _render_heading("description", "Project summary")
        details = project.details
        rows = (
            ("Field", details.field),
            ("Topic", details.topic),
            ("Level", details.level),
            ("Target journal", details.target_journal),
            ("Deadline", details.deadline.isoformat() if details.deadline else ""),
        )
        complete = all(value for _, value in rows)
        status = "Details complete" if complete else "Incomplete"
        status_class = "complete" if complete else "incomplete"
        st.markdown(f'<span class="mentor-status {status_class}">{status}</span>', unsafe_allow_html=True)
        for label, value in rows:
            shown = escape(str(value)) if value else '<span class="mentor-muted">Not set yet</span>'
            st.markdown(
                f'<div class="mentor-summary-row"><span>{escape(label)}</span><strong>{shown}</strong></div>',
                unsafe_allow_html=True,
            )


def render_placeholder_card(key: str, title: str, icon: str, text: str) -> None:
    """Show a card for a feature that will be built in a later stage."""
    with st.container(key=f"card-{key}"):
        _render_heading(icon, title)
        st.markdown(f'<div class="mentor-empty">{escape(text)}</div>', unsafe_allow_html=True)


def render_key_missing_card(env_name: str) -> None:
    """Explain how to configure a missing key without displaying a secret."""
    with st.container(key="card-key-missing"):
        _render_heading("key", "Connect your writing mentor")
        st.markdown(
            f'<div class="mentor-empty">Add <code>{escape(env_name)}</code> to a local <code>.env</code> '
            "file or your shell environment. Chat will be available after it is configured.</div>",
            unsafe_allow_html=True,
        )
