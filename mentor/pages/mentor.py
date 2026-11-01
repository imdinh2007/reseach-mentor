"""The original research mentor dashboard page."""

import streamlit as st

from mentor.i18n import t
from mentor.ui.assistant_panel import render_assistant_card
from mentor.ui.cards import render_header, render_progress_card, render_stage_progress_card
from mentor.ui.chat import render_chat_card
from mentor.ui.project_form import render_project_form
from mentor.ui.references import render_references_card
from mentor.ui.stage_work.workspace import render_workspace
from mentor.ui.upload import render_draft_card

project = st.session_state.project
config = st.session_state["_app_config"]

render_header(project)
if not st.session_state.get("guide_hint_hidden", False):
    hint_col, hide_col = st.columns([8, 1])
    with hint_col:
        st.button(t("guide.hint"), key="guide-hint-open", on_click=lambda: _open_guide())
    with hide_col:
        st.button(
            "×",
            help=t("guide.hide"),
            key="guide-hint-hide",
            on_click=lambda: st.session_state.__setitem__("guide_hint_hidden", True),
        )
if project.current_stage_id == "topic_gap" and not project.details.is_complete():
    if "editing_details" not in st.session_state:
        st.session_state.editing_details = True
        st.session_state.details_auto_opened = True
elif st.session_state.get("details_auto_opened"):
    st.session_state.editing_details = False
    st.session_state.details_auto_opened = False
progress_col, summary_col = st.columns([1, 1], gap="medium")
with progress_col:
    render_progress_card(project)
with summary_col:
    render_project_form(project)
if project.current_stage_id in {"drafting", "revision", "submission"}:
    render_draft_card(project, config)
render_workspace(project, config)
chat_col, assistant_col = st.columns([2, 1], gap="medium")
with chat_col:
    render_chat_card(project, config)
with assistant_col:
    render_assistant_card(project, config)
if project.current_stage_id in {"topic_gap", "literature_review", "outline"}:
    render_references_card(project, config)
render_stage_progress_card(project)


def _open_guide() -> None:
    st.query_params["topic"] = "start"
    st.switch_page("mentor/pages/guide.py")
