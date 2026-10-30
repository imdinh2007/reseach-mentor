"""Methods Lab navigation page."""

import streamlit as st

from mentor.ui.methods import render_methods_page

render_methods_page(st.session_state["_app_config"])
