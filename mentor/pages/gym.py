"""Writing Gym navigation page."""

import streamlit as st

from mentor.ui.gym import render_gym_page

render_gym_page(st.session_state["_app_config"])
