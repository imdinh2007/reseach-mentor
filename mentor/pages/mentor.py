"""The original research mentor dashboard page."""

import streamlit as st

from mentor.i18n import t
from mentor.ui.assistant_panel import render_assistant_card
from mentor.ui.cards import render_header, render_progress_card, render_stage_progress_card
from mentor.ui.chat import render_chat_card
from mentor.ui.project_form import render_project_form
from mentor.ui.references import render_references_card
from mentor.ui.upload import render_draft_card

project = st.session_state.project
config = st.session_state["_app_config"]


def _open_methods_lab() -> None:
    from mentor.ui.methods import go_to_mode

    go_to_mode("chooser")


if project.current_stage_id == "methodology":
    with st.container(border=True):
        st.caption(t("methods.cta"))
        if st.button(t("methods.open"), key="open-methods-lab", type="primary", on_click=_open_methods_lab):
            st.switch_page("mentor/pages/methods.py")


render_header(project)
progress_col, summary_col = st.columns([1, 1], gap="medium")
with progress_col:
    render_progress_card(project)
with summary_col:
    render_project_form(project)
render_stage_progress_card(project)
chat_col, assistant_col = st.columns([2, 1], gap="medium")
with chat_col:
    render_chat_card(project, config)
with assistant_col:
    render_assistant_card(project, config)
render_draft_card(project, config)
render_references_card(project, config)
