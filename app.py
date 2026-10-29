"""Streamlit entry point for the Research Paper Mentor dashboard."""

from pathlib import Path

import streamlit as st

from mentor.config import ConfigError, config_path_override, load_config, load_env_file
from mentor.i18n import level_label, t
from mentor.models import LEVELS, Project
from mentor.ui.assistant_panel import render_assistant_card
from mentor.ui.cards import (
    render_header,
    render_placeholder_card,
    render_progress_card,
    render_stage_progress_card,
)
from mentor.ui.chat import render_chat_card
from mentor.ui.project_form import render_project_form
from mentor.ui.sidebar import render_sidebar
from mentor.ui.theme import inject_css
from mentor.ui.upload import render_draft_card

st.set_page_config(page_title="Research Paper Mentor", layout="wide")

try:
    config_path = config_path_override()
    config = load_config(Path(config_path)) if config_path else load_config()
except ConfigError as error:
    st.error(str(error))
    st.stop()

load_env_file(config)
st.session_state.setdefault("ui_language", "en")
selected_language = st.session_state.ui_language
previous_language = st.session_state.get("_rendered_ui_language")
language_changed = previous_language is not None and previous_language != selected_language
if language_changed and st.session_state.get("editing_details"):
    old_level = st.session_state.get(f"details-level-{previous_language}")
    for level_id in LEVELS:
        if old_level == level_label(level_id):
            st.session_state["_details_level_canonical"] = level_id
            break
    canonical_level = st.session_state.get("_details_level_canonical")
    if canonical_level:
        st.session_state[f"details-level-{selected_language}"] = level_label(canonical_level)
st.session_state["_rendered_ui_language"] = selected_language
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
    render_project_form(project)

render_stage_progress_card(project)

chat_col, assistant_col = st.columns([2, 1], gap="medium")
with chat_col:
    render_chat_card(project, config)
with assistant_col:
    render_assistant_card(project, config)

render_draft_card(project, config)

render_placeholder_card(
    "references",
    t("card.references.title"),
    "menu_book",
    t("card.references.empty"),
)
