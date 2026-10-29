"""Navigation for the eight paper-writing stages."""

import streamlit as st

from mentor.config import (
    PROVIDERS,
    AppConfig,
    ConfigError,
    api_key_env_for,
    credential_revision,
    forget_api_key,
    has_api_key,
    save_api_key,
)
from mentor.models import Project
from mentor.stages import STAGES


def _provider_changed() -> None:
    st.session_state.pop("chat_client", None)
    st.session_state.pop("chat_client_rev", None)
    st.session_state.pop("chat_client_owned", None)
    st.session_state.chat_error = None


def _clear_chat_client() -> None:
    st.session_state.pop("chat_client", None)
    st.session_state.chat_client_rev = credential_revision()
    st.session_state.chat_client_owned = False
    st.session_state.chat_error = None


def render_sidebar(project: Project, cfg: AppConfig) -> None:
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

        st.caption("MENTOR MODEL")
        st.session_state.setdefault("llm_provider", cfg.llm.provider)
        key_status = {provider_name: has_api_key(cfg, provider_name) for provider_name in PROVIDERS}
        labels = {"deepseek": "DeepSeek Flash", "anthropic": "Claude Haiku 5.5"}
        st.selectbox(
            "Mentor model",
            options=PROVIDERS,
            format_func=lambda provider: labels[provider],
            key="llm_provider",
            on_change=_provider_changed,
            disabled=st.session_state.get("chat_pending") is not None,
            label_visibility="collapsed",
        )
        provider = st.session_state.llm_provider
        env_name = api_key_env_for(cfg, provider)
        if key_status[provider]:
            st.caption(f"Key loaded from {env_name}")
            if st.button("Forget key", key="forget-key", type="secondary", width="content"):
                try:
                    forget_api_key(cfg, provider)
                    _clear_chat_client()
                    st.rerun()
                except ConfigError as error:
                    st.error(str(error))
        else:
            with st.form("api-key-form", clear_on_submit=True, border=False):
                st.text_input(
                    f"{labels[provider]} API key",
                    type="password",
                    placeholder="Paste your key",
                    key="api_key_input",
                )
                submitted = st.form_submit_button("Save key")
            if submitted:
                value = st.session_state.get("api_key_input", "")
                if value:
                    try:
                        save_api_key(cfg, provider, value)
                        key_status[provider] = True
                        _clear_chat_client()
                        st.toast("Key saved")
                        st.rerun()
                    except ConfigError as error:
                        st.error(str(error))
            st.caption("Press Enter to save. Stored only in this computer's .env file.")
