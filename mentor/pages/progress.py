"""My progress navigation page."""

import streamlit as st

from mentor.ui.progress import render_progress_page

render_progress_page(st.session_state["_app_config"])
