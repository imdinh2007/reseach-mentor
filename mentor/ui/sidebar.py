"""Navigation for the eight paper-writing stages."""

import streamlit as st

from mentor.models import Project
from mentor.stages import STAGES


def render_sidebar(project: Project) -> None:
    """Render stage navigation and rerun after a selection changes."""
    with st.sidebar:
        st.markdown(
            '<div class="mentor-brand"><span>✦</span> Research Paper Mentor</div>', unsafe_allow_html=True
        )
        st.caption("PAPER WORKFLOW")
        for stage in STAGES:
            if st.button(
                f":material/{stage.icon}: {stage.title}",
                key=f"stage-{stage.id}",
                type="primary" if project.current_stage_id == stage.id else "secondary",
                use_container_width=True,
            ):
                project.current_stage_id = stage.id
                st.rerun()
