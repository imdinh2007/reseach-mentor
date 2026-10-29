"""Streamlit entry point for the Stage 1 dashboard shell."""

import streamlit as st

from mentor.config import ConfigError, has_api_key, load_config, load_env_file
from mentor.models import Project
from mentor.ui.cards import (
    render_header,
    render_key_missing_card,
    render_placeholder_card,
    render_progress_card,
    render_stage_progress_card,
    render_summary_card,
)
from mentor.ui.sidebar import render_sidebar
from mentor.ui.theme import inject_css

st.set_page_config(page_title="Research Paper Mentor", layout="wide")

try:
    config = load_config()
except ConfigError as error:
    st.error(str(error))
    st.stop()

load_env_file(config)
if "project" not in st.session_state:
    st.session_state.project = Project.new("My research paper")

inject_css()
project = st.session_state.project
render_sidebar(project)
render_header(project)

progress_col, summary_col = st.columns([1, 1], gap="medium")
with progress_col:
    render_progress_card(project)
with summary_col:
    render_summary_card(project)

render_stage_progress_card(project)

chat_col, assistant_col = st.columns([2, 1], gap="medium")
with chat_col:
    if has_api_key(config):
        render_placeholder_card(
            "chat", "Research mentor chat", "forum", "Chat will be available in a later build stage."
        )
    else:
        render_key_missing_card(config.llm.api_key_env)
with assistant_col:
    render_placeholder_card(
        "assistant",
        "Writing assistant",
        "edit_note",
        "Paragraph feedback will be available in a later build stage.",
    )

render_placeholder_card(
    "references",
    "Reference articles",
    "menu_book",
    "Article search and structure templates will be available in a later build stage.",
)
