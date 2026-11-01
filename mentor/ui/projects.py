"""Projects menu actions."""

import json
import re
import uuid

import streamlit as st

from mentor.export import project_to_markdown
from mentor.i18n import stage_title, t
from mentor.models import Project
from mentor.stages import stage_by_id
from mentor.storage.backend import StoreError
from mentor.textsafe import markdown_escape
from mentor.ui.persistence import (
    _save_project_snapshot,
    activate_project,
    autosave,
    storage_error_text,
    switch_project,
)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "project"


def _markdown_download(project: Project, language: str):
    """Capture the UI language before Streamlit invokes its deferred download callable."""
    return lambda: project_to_markdown(project, language)


def _replacement_after_delete(store, owner, cfg):
    """Choose a new active project even when post-delete storage work fails."""
    try:
        entries = store.list_projects(owner)
        if entries:
            project, _ = store.load_project(owner, entries[0].id)
            return project, True, None
        project = Project.new(t("project.default_name"))
        from datetime import UTC, datetime

        project.updated_at = datetime.now(UTC).isoformat()
        _save_project_snapshot(store, owner, project, cfg)
        return project, True, None
    except StoreError as exc:
        return Project.new(t("project.default_name")), False, exc.kind


def _import_project_data(data: bytes, store, owner: str, cfg) -> Project:
    """Validate and save an import only after the current project is safely saved."""
    if not isinstance(data, bytes) or len(data) > cfg.storage.max_import_bytes or store is None:
        raise ValueError("invalid import")
    imported = Project.from_dict(json.loads(data.decode("utf-8")))
    imported.id = uuid.uuid4().hex
    names = {meta.name for meta in store.list_projects(owner)}
    base, suffix = imported.name, 2
    while imported.name in names:
        imported.name = f"{base} ({suffix})"
        suffix += 1
    if not autosave(cfg):
        raise StoreError(st.session_state.get("save_error", "unavailable"))
    from datetime import UTC, datetime

    imported.updated_at = datetime.now(UTC).isoformat()
    _save_project_snapshot(store, owner, imported, cfg)
    return imported


def _create_project(name: str, store, owner: str, cfg) -> Project:
    """Save current work before creating the next project."""
    if not name.strip():
        raise ValueError("empty project name")
    if store is None:
        raise StoreError("unavailable")
    if not autosave(cfg):
        raise StoreError(st.session_state.get("save_error", "unavailable"))
    created = Project.new(name.strip())
    from datetime import UTC, datetime

    created.updated_at = datetime.now(UTC).isoformat()
    _save_project_snapshot(store, owner, created, cfg)
    return created


def render_projects_menu(project: Project, cfg) -> None:
    with st.popover(
        t("projects.menu"), icon=":material/folder_open:", use_container_width=True, key="projects-menu"
    ):
        store, owner = st.session_state.get("_project_store"), st.session_state.get("_storage_owner", "local")
        if store:
            st.markdown(f"**{t('projects.yours')}**")
            try:
                entries = st.session_state.get("_project_list")
                if entries is None:
                    entries = store.list_projects(owner)
                    st.session_state["_project_list"] = entries
            except StoreError as exc:
                entries = []
                st.error(storage_error_text(exc.kind))
            for meta in entries:
                cols = st.columns([5, 1])
                with cols[0]:
                    row_text = (
                        f"{markdown_escape(meta.name)} · {stage_title(stage_by_id(meta.stage_id))} · "
                        f"{meta.progress}% · {meta.updated_at[:10]}"
                    )
                    st.caption(row_text)
                with cols[1]:
                    if meta.id == project.id:
                        st.caption(t("projects.open_now"))
                    elif st.button(t("projects.open"), key=f"project-open-{meta.id}"):
                        if switch_project(meta.id):
                            st.rerun()
                        st.error(storage_error_text(st.session_state.get("save_error", "unavailable")))
        st.markdown(f"**{t('projects.new')}**")
        name = st.text_input(t("form.name"), key="projects-new-name", max_chars=80)
        if st.button(t("projects.create"), key="projects-create"):
            if not name.strip():
                st.error(t("projects.name_required"))
            elif not store:
                st.error(storage_error_text("unavailable"))
            else:
                try:
                    created = _create_project(name, store, owner, cfg)
                    st.session_state.pop("_project_list", None)
                    activate_project(created, saved=True)
                    st.rerun()
                except (StoreError, ValueError) as exc:
                    kind = exc.kind if isinstance(exc, StoreError) else "invalid"
                    st.error(t("projects.limit") if kind == "limit" else storage_error_text(kind))
        st.markdown(f"**{t('projects.download_heading')}**")
        language = st.session_state.get("ui_language", "en")
        markdown_data = _markdown_download(project, language)

        def json_data():
            return json.dumps(project.to_dict(), ensure_ascii=False, indent=2)

        st.download_button(
            t("projects.download_md"),
            markdown_data,
            file_name=f"{_slug(project.name)}.md",
            mime="text/markdown",
            key="project-download-md",
        )
        st.download_button(
            t("projects.download_json"),
            json_data,
            file_name=f"{_slug(project.name)}.json",
            mime="application/json",
            key="project-download-json",
        )
        st.caption(t("projects.download_caption"))
        st.markdown(f"**{t('projects.import_heading')}**")
        uploaded = st.file_uploader(
            t("projects.import"), type=["json"], key="project-import-file", label_visibility="collapsed"
        )
        if st.button(t("projects.import_button"), key="project-import"):
            try:
                if uploaded is None:
                    raise ValueError
                imported = _import_project_data(uploaded.getvalue(), store, owner, cfg)
                st.session_state.pop("_project_list", None)
                activate_project(imported, saved=True)
                st.rerun()
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError, StoreError) as exc:
                st.error(
                    t("projects.import_error")
                    if not isinstance(exc, StoreError)
                    else storage_error_text(exc.kind)
                )
        st.markdown(f"**{t('projects.delete')}**")
        confirm = st.checkbox(
            t("projects.delete_confirm", name=markdown_escape(project.name)), key="project-delete-confirm"
        )
        if st.button(t("projects.delete_button"), key="project-delete", disabled=not confirm) and store:
            try:
                store.delete_project(owner, project.id)
                st.session_state.pop("_project_list", None)
                target, target_saved, activation_error = _replacement_after_delete(store, owner, cfg)
                if activation_error:
                    st.session_state["save_error"] = activation_error
                activate_project(target, saved=target_saved)
                for key in (
                    "_project_save_error",
                    "_last_project_size",
                    "_project_max_size",
                    "_project_list",
                ):
                    st.session_state.pop(key, None)
                st.rerun()
            except StoreError as exc:
                st.error(storage_error_text(exc.kind))
