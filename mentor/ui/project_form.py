"""Edit the student's project details from the summary card."""

from datetime import UTC, date, datetime
from html import escape

import streamlit as st

from mentor.i18n import level_label, t
from mentor.models import LEVELS, Project, ProjectDetails

FIELD_LABELS = {
    "name": "form.name",
    "field": "form.field",
    "topic": "form.topic",
    "level": "form.level",
    "target_journal": "form.journal",
}


def validate_details(
    name: str, field: str, topic: str, level: str, journal: str, deadline: date | None
) -> dict[str, str]:
    """Return translated message keys for required or overlong values."""
    del deadline
    values = {"name": name, "field": field, "topic": topic, "target_journal": journal}
    limits = {"name": 80, "field": 120, "topic": 500, "target_journal": 200}
    errors: dict[str, str] = {}
    for key, value in values.items():
        cleaned = value.strip()
        if key != "target_journal" and not cleaned:
            errors[key] = "form.error.required"
        elif len(cleaned) > limits[key]:
            errors[key] = "form.error.too_long"
    if level not in LEVELS:
        errors["level"] = "form.error.level"
    return errors


def _clear_form_values() -> None:
    """Clear widget state so the next edit starts from saved details."""
    for name in ("name", "field", "topic", "journal", "deadline"):
        st.session_state.pop(f"details-{name}", None)
    for language in ("en", "vi"):
        st.session_state.pop(f"details-level-{language}", None)
    st.session_state.pop("_details_level_canonical", None)
    st.session_state.editing_details = False


def _save_details(project: Project, values: tuple[str, str, str, str, str, date | None]) -> None:
    name, field, topic, level, journal, deadline = values
    errors = validate_details(name, field, topic, level, journal, deadline)
    st.session_state.details_errors = errors
    if errors:
        return
    # Storage follows the project name; stage 7 will add stable project IDs.
    project.name = name.strip()
    project.details = ProjectDetails(field.strip(), topic.strip(), level, journal.strip(), deadline)
    project.updated_at = datetime.now(UTC).isoformat()
    st.session_state.details_deadline_past = bool(deadline and deadline < date.today())
    st.session_state.details_errors = {}
    st.session_state.details_auto_opened = False
    _clear_form_values()
    st.toast(t("form.saved"))
    st.rerun()


def render_project_form(project: Project) -> None:
    """Render edit controls or the read-only project summary."""
    with st.container(key="card-summary"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown(
                f'<div class="mentor-card-heading"><span class="mentor-card-icon">description</span>'
                f'<div class="mentor-section-title">{escape(t("card.summary.title"))}</div></div>',
                unsafe_allow_html=True,
            )
            if not st.session_state.get("editing_details", False):
                if st.button(t("summary.edit"), key="edit-details", type="secondary", width="content"):
                    st.session_state.editing_details = True
                    st.session_state.details_auto_opened = False
                    st.session_state.details_errors = {}
                    st.rerun()
        if not st.session_state.get("editing_details", False):
            if st.session_state.get("details_deadline_past"):
                st.warning(t("form.deadline_past"))
            _render_read_mode(project)
            return

        details = project.details
        initial = {
            "name": project.name,
            "field": details.field,
            "topic": details.topic,
            "level": details.level or None,
            "journal": details.target_journal,
            "deadline": details.deadline,
        }
        for name, value in initial.items():
            if name == "level":
                continue
            st.session_state.setdefault(f"details-{name}", value)
        st.session_state.setdefault("_details_level_canonical", details.level or None)
        level_widget_key = f"details-level-{st.session_state.get('ui_language', 'en')}"
        level_options = {level_label(level_id): level_id for level_id in LEVELS}
        st.session_state.setdefault(
            level_widget_key,
            level_label(st.session_state._details_level_canonical)
            if st.session_state._details_level_canonical
            else None,
        )
        with st.form("project-details-form"):
            name = st.text_input(t("form.name"), key="details-name", max_chars=80)
            field = st.text_input(t("form.field"), key="details-field", max_chars=120)
            topic = st.text_area(t("form.topic"), key="details-topic", max_chars=500, height=90)
            level = st.selectbox(
                t("form.level"),
                options=list(level_options),
                index=None,
                placeholder=t("form.level_placeholder"),
                key=level_widget_key,
            )
            journal = st.text_input(t("form.journal"), key="details-journal", max_chars=200)
            deadline = st.date_input(
                t("form.deadline"),
                value=None,
                format="DD/MM/YYYY" if st.session_state.get("ui_language") == "vi" else "YYYY-MM-DD",
                key="details-deadline",
            )
            with st.container(horizontal=True, gap="small"):
                submitted = st.form_submit_button(
                    t("form.save"), type="primary", disabled=st.session_state.get("chat_pending") is not None
                )
                cancelled = st.form_submit_button(t("form.cancel"))
        if cancelled:
            st.session_state.details_errors = {}
            _clear_form_values()
            st.rerun()
        if submitted:
            level_id = level_options.get(level, "")
            st.session_state._details_level_canonical = level_id or None
            _save_details(project, (name, field, topic, level_id, journal, deadline))
        errors = st.session_state.get("details_errors", {})
        if errors:
            messages = []
            for field_name, key in errors.items():
                if key == "form.error.too_long":
                    limit = {"name": 80, "field": 120, "topic": 500, "target_journal": 200}[field_name]
                    message = t(key, field=t(FIELD_LABELS[field_name]).lower(), limit=str(limit))
                    messages.append(f"- {message}")
                elif key == "form.error.required":
                    messages.append(f"- {t(key, field=t(FIELD_LABELS[field_name]).lower())}")
                else:
                    messages.append(f"- {t(key)}")
            st.error("\n".join(messages))


def _render_read_mode(project: Project) -> None:
    details = project.details
    complete = bool(project.name.strip() and details.is_complete())
    status = t("summary.complete") if complete else t("summary.incomplete")
    status_class = "complete" if complete else "incomplete"
    st.markdown(f'<span class="mentor-status {status_class}">{status}</span>', unsafe_allow_html=True)
    values = (
        ("summary.field", details.field),
        ("summary.topic", details.topic),
        ("summary.level", level_label(details.level) if details.level else ""),
        ("summary.journal", details.target_journal),
        (
            "summary.deadline",
            details.deadline.strftime("%d/%m/%Y")
            if details.deadline and st.session_state.get("ui_language") == "vi"
            else details.deadline.isoformat()
            if details.deadline
            else "",
        ),
    )
    for label_key, value in values:
        shown = (
            escape(str(value))
            if value
            else f'<span class="mentor-muted">{escape(t("summary.not_set"))}</span>'
        )
        st.markdown(
            f'<div class="mentor-summary-row"><span>{escape(t(label_key))}</span>'
            f"<strong>{shown}</strong></div>",
            unsafe_allow_html=True,
        )
