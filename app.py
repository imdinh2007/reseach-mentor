"""Streamlit entry point and navigation shell for the Research Paper Mentor."""

from pathlib import Path
from uuid import uuid4

import streamlit as st

from mentor.config import ConfigError, config_path_override, effective_config, load_config, load_env_file
from mentor.i18n import level_label, t
from mentor.models import LEVELS
from mentor.storage.backend import StoreError
from mentor.ui.persistence import autosave, start_session, storage_error_text
from mentor.ui.sidebar import render_sidebar
from mentor.ui.theme import inject_css

st.set_page_config(page_title="Research Paper Mentor", layout="wide", initial_sidebar_state="auto")
st.session_state["_authorization_execution_id"] = uuid4().hex

try:
    config_path = config_path_override()
    config = load_config(Path(config_path)) if config_path else load_config()
    from mentor.hosted.secrets import secret_section

    config = effective_config(config, {"deploy": secret_section("deploy")})
except ConfigError as error:
    st.error(str(error))
    st.stop()

if config.deploy.mode == "local":
    load_env_file(config)
st.session_state["_app_config"] = config
inject_css()
if config.deploy.mode == "hosted":
    from mentor.hosted.gate import hosted_gate

    hosted_gate(config)
start_session(config)
autosave(config)
if st.session_state.get("_storage_error"):
    st.warning(t("storage.banner"))
elif st.session_state.get("save_error"):
    st.warning(storage_error_text(st.session_state["save_error"]))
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
pages = [
    st.Page("mentor/pages/mentor.py", title=t("nav.mentor"), icon=":material/school:", default=True),
    st.Page("mentor/pages/gym.py", title=t("nav.gym"), icon=":material/edit_note:"),
    st.Page("mentor/pages/progress.py", title=t("nav.progress"), icon=":material/monitoring:"),
    st.Page("mentor/pages/guide.py", title=t("nav.guide"), icon=":material/help:"),
]
if config.deploy.mode == "hosted" and st.session_state.get("_hosted_role") == "admin":
    pages.append(
        st.Page("mentor/pages/admin.py", title=t("nav.admin"), icon=":material/admin_panel_settings:")
    )
current_page = st.navigation(pages, position="top")
if current_page.title != t("nav.admin"):
    st.session_state.pop("adm-view", None)
render_sidebar(st.session_state.project, config, show_stages=current_page.title == t("nav.mentor"))
try:
    current_page.run()
except StoreError as error:
    if error.kind != "taken_over":
        raise
    st.session_state["_session_taken_over"] = True
    st.rerun()
finally:
    autosave(config)
