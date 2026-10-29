"""Streamlit entry point for the Research Paper Mentor dashboard."""

from pathlib import Path

import streamlit as st

from mentor.config import ConfigError, config_path_override, load_config, load_env_file
from mentor.models import Project
from mentor.ui.cards import (
    render_header,
    render_placeholder_card,
    render_progress_card,
    render_stage_progress_card,
    render_summary_card,
)
from mentor.ui.chat import render_chat_card
from mentor.ui.sidebar import render_sidebar
from mentor.ui.theme import inject_css

st.set_page_config(page_title="Research Paper Mentor", layout="wide")

try:
    config_path = config_path_override()
    config = load_config(Path(config_path)) if config_path else load_config()
except ConfigError as error:
    st.error(str(error))
    st.stop()

load_env_file(config)
if "project" not in st.session_state:
    st.session_state.project = Project.new("My research paper")

inject_css()
project = st.session_state.project
render_sidebar(project, config)
render_header(project)

progress_col, summary_col = st.columns([1, 1], gap="medium")
with progress_col:
    render_progress_card(project)
with summary_col:
    render_summary_card(project)

render_stage_progress_card(project)

chat_col, assistant_col = st.columns([2, 1], gap="medium")
with chat_col:
    render_chat_card(project, config)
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
