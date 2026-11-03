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
from mentor.i18n import LANGUAGES, stage_title, t
from mentor.models import Project
from mentor.stages import STAGES
from mentor.ui.brand import brand_logo


def _provider_changed() -> None:
    widget_key = f"llm-provider-{st.session_state.ui_language}"
    labels = st.session_state._provider_option_values
    st.session_state.llm_provider = labels[st.session_state[widget_key]]
    st.session_state._llm_provider_canonical = st.session_state.llm_provider
    st.session_state.pop("chat_client", None)
    st.session_state.pop("chat_client_rev", None)
    st.session_state.pop("chat_client_owned", None)
    st.session_state.chat_error = None


def _clear_chat_client() -> None:
    st.session_state.pop("chat_client", None)
    st.session_state.chat_client_rev = credential_revision()
    st.session_state.chat_client_owned = False
    # A new credential can change whether grammar checks can run.
    st.session_state.live_error = None
    st.session_state.live_status = None
    st.session_state.live_more_pending = False
    st.session_state.chat_error = None


def _save_language() -> None:
    st.session_state._ui_language_canonical = st.session_state.ui_language


def render_sidebar(project: Project, cfg: AppConfig, show_stages: bool = True) -> None:
    """Render stage navigation and rerun after a selection changes."""
    with st.sidebar:
        st.markdown(
            f'<div class="mentor-brand">{brand_logo(28)} {t("brand.name")}</div>', unsafe_allow_html=True
        )
        if show_stages:
            st.caption(t("sidebar.workflow"))
            with st.container(key="stage-nav"):
                for stage in STAGES:
                    if st.button(
                        f":material/{stage.icon}: {stage_title(stage)}",
                        key=f"stage-{stage.id}",
                        type="primary" if project.current_stage_id == stage.id else "secondary",
                        use_container_width=True,
                    ):
                        project.current_stage_id = stage.id
                        st.rerun()

        st.caption(t("sidebar.model"))
        st.session_state.setdefault("llm_provider", cfg.llm.provider)
        st.session_state.setdefault("_llm_provider_canonical", st.session_state.llm_provider)
        key_status = {provider_name: has_api_key(cfg, provider_name) for provider_name in PROVIDERS}
        labels = {
            "deepseek": t("sidebar.deepseek"),
            "anthropic": t("sidebar.anthropic"),
        }
        options = {
            provider: labels[provider]
            if key_status[provider]
            else t("sidebar.no_key", model=labels[provider])
            for provider in PROVIDERS
        }
        reverse_options = {label: provider for provider, label in options.items()}
        st.session_state._provider_option_values = reverse_options
        widget_key = f"llm-provider-{st.session_state.ui_language}"
        st.session_state[widget_key] = options[st.session_state.llm_provider]
        st.selectbox(
            t("sidebar.model_label"),
            options=list(reverse_options),
            key=widget_key,
            on_change=_provider_changed,
            disabled=st.session_state.get("chat_pending") is not None,
            label_visibility="collapsed",
        )
        provider = st.session_state.llm_provider
        env_name = api_key_env_for(cfg, provider)
        if cfg.deploy.mode == "hosted":
            policy = st.session_state.get("_hosted_key_policy", "student")
            if policy == "owner":
                from mentor.hosted.admin import month_usage
                from mentor.storage.backend import StoreError

                quota = int(st.session_state.get("_hosted_quota", 0))
                from mentor.hosted.accounts import AccountStore
                from mentor.hosted.secrets import secret_section

                stores = st.session_state.get("_project_store")
                if stores is None or not getattr(stores, "engine", None):
                    st.caption(t("hosted.unavailable"))
                else:
                    try:
                        used_rows = month_usage(
                            AccountStore(stores.engine),
                            st.session_state.get("_hosted_email", ""),
                            st.session_state.get("_hosted_email", ""),
                            secret_section("admin").get("emails", []),
                        )
                    except StoreError:
                        st.caption(t("hosted.unavailable"))
                    else:
                        used = sum(used_rows["owner"].values())
                        st.caption(t("hosted.owner_key", used=max(0, quota - used), quota=quota))
            elif key_status[provider]:
                st.caption(t("sidebar.key_loaded", env_name=t("hosted.key_session")))
                if st.button(
                    t("hosted.forget_key"), key="forget-session-key", type="secondary", width="content"
                ):
                    st.session_state.get("_session_api_keys", {}).pop(provider, None)
                    st.session_state["_session_key_revision"] = (
                        st.session_state.get("_session_key_revision", 0) + 1
                    )
                    _clear_chat_client()
                    st.rerun()
            else:
                with st.form("hosted-api-key-form", clear_on_submit=True, border=False):
                    st.text_input(t("hosted.key_session"), type="password", key="hosted_api_key_input")
                    submitted = st.form_submit_button(t("sidebar.save_key"))
                if submitted:
                    value = st.session_state.get("hosted_api_key_input", "").strip()
                    if value:
                        import re

                        if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{8,512}", value):
                            st.error(t("error.invalid_key"))
                            st.stop()
                        st.session_state.setdefault("_session_api_keys", {})[provider] = value
                        st.session_state["_session_key_revision"] = (
                            st.session_state.get("_session_key_revision", 0) + 1
                        )
                        _clear_chat_client()
                        st.rerun()
                st.caption(t("hosted.key_help"))
        elif key_status[provider]:
            st.caption(t("sidebar.key_loaded", env_name=env_name))
            if st.button(t("sidebar.forget_key"), key="forget-key", type="secondary", width="content"):
                try:
                    forget_api_key(cfg, provider)
                    _clear_chat_client()
                    st.rerun()
                except ConfigError as error:
                    st.error(t(error.message_key, **error.params) if error.message_key else str(error))
        else:
            with st.form("api-key-form", clear_on_submit=True, border=False):
                st.text_input(
                    t("sidebar.key_label", model=labels[provider]),
                    type="password",
                    placeholder=t("sidebar.key_placeholder"),
                    key="api_key_input",
                )
                submitted = st.form_submit_button(t("sidebar.save_key"))
            if submitted:
                value = st.session_state.get("api_key_input", "")
                if value:
                    try:
                        save_api_key(cfg, provider, value)
                        key_status[provider] = True
                        _clear_chat_client()
                        st.toast(t("sidebar.key_saved"))
                        st.rerun()
                    except ConfigError as error:
                        st.error(t(error.message_key, **error.params) if error.message_key else str(error))
            st.caption(t("sidebar.key_help"))

        st.session_state.setdefault("ui_language", "en")
        st.selectbox(
            t("language.label"),
            options=list(LANGUAGES),
            format_func=LANGUAGES.get,
            key="ui_language",
            on_change=_save_language,
        )
        if cfg.deploy.mode == "hosted":
            st.caption(t("hosted.email", email=st.session_state.get("_hosted_email", "")))
            if st.button(t("hosted.sign_out"), key="hosted-signout"):
                st.logout()
                st.stop()
