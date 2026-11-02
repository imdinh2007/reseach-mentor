"""Hosted administration page entry point."""

import streamlit as st

from mentor.ui.admin import render_admin_page

render_admin_page(st.session_state["_app_config"])
