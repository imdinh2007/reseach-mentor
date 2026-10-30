"""Streamlit entry point and navigation shell for the Research Paper Mentor."""

from pathlib import Path

import streamlit as st

from mentor.config import ConfigError, config_path_override, load_config, load_env_file
from mentor.i18n import level_label, t
from mentor.models import LEVELS, Project
from mentor.ui.sidebar import render_sidebar
from mentor.ui.theme import inject_css

st.set_page_config(page_title="Research Paper Mentor", layout="wide", initial_sidebar_state="auto")

try:
    config_path = config_path_override()
    config = load_config(Path(config_path)) if config_path else load_config()
except ConfigError as error:
    st.error(str(error))
    st.stop()

load_env_file(config)
st.session_state["_app_config"] = config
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
pages = [
    st.Page("mentor/pages/mentor.py", title=t("nav.mentor"), icon=":material/school:", default=True),
    st.Page("mentor/pages/methods.py", title=t("nav.methods"), icon=":material/science:"),
    st.Page("mentor/pages/gym.py", title=t("nav.gym"), icon=":material/edit_note:"),
    st.Page("mentor/pages/progress.py", title=t("nav.progress"), icon=":material/monitoring:"),
]
current_page = st.navigation(pages, position="top")
render_sidebar(st.session_state.project, config, show_stages=current_page.title == t("nav.mentor"))
current_page.run()
