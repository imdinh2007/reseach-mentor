"""Draft upload, local preview, and one-part feedback actions."""

import hashlib
import math
from html import escape

import streamlit as st

from mentor.config import AppConfig, api_key_env_for, has_api_key
from mentor.files.extract import (
    ExtractedDraft,
    UploadError,
    extract_text,
    split_paragraphs,
    split_parts,
)
from mentor.files.markdown import iter_blocks, markdown_to_plain
from mentor.i18n import current_language, t
from mentor.models import Project
from mentor.ui.assistant_panel import set_assistant_text
from mentor.ui.cards import render_heading
from mentor.ui.chat import queue_draft_feedback
from mentor.writing.feedback import draft_feedback_request


def _copy_paragraph(text: str, limit: int) -> None:
    copied = text
    notice = None
    if len(copied) > limit:
        boundary = max(
            copied.rfind(".", 0, limit), copied.rfind("?", 0, limit),
            copied.rfind("!", 0, limit),
        )
        if boundary > 0:
            copied = copied[:boundary + 1]
        else:
            copied = copied[:limit]
        notice = {"key": "draft.copied", "params": {"limit": str(limit)}}
    set_assistant_text(copied)
    st.session_state["draft_copy_notice"] = notice


def _sync_part(widget_key: str) -> None:
    st.session_state.draft_part = st.session_state[widget_key]


def _draft(value: dict | ExtractedDraft | None) -> ExtractedDraft | None:
    if value is None:
        return None
    return value if isinstance(value, ExtractedDraft) else ExtractedDraft.from_dict(value)


def _upload_identity(filename: str, data: bytes) -> str:
    """Use both the filename and bytes so renamed files are retried safely."""
    digest = hashlib.sha256(data).hexdigest()
    return hashlib.sha256(f"{filename}\0{digest}".encode()).hexdigest()


def render_draft_card(project: Project, cfg: AppConfig) -> None:
    """Render extraction status and the selected part of a local draft."""
    del project
    lang = current_language()
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    key_available = has_api_key(cfg, provider)
    pending = st.session_state.get("chat_pending") is not None
    mb = math.ceil(cfg.upload.max_bytes / 1_000_000)
    with st.container(key="card-draft"):
        render_heading("upload_file", t("draft.title"))
        upload = st.file_uploader(
            t("draft.upload"), type=["docx", "pdf", "txt", "md", "html", "htm"], key="draft-uploader",
            max_upload_size=mb, help=t("draft.upload_help", mb=str(mb)),
        )
        if upload is None:
            if st.session_state.pop("draft_upload_active", False):
                st.session_state.pop("draft", None)
                st.session_state.pop("draft_error", None)
                st.session_state.pop("draft_attempt", None)
            draft = _draft(st.session_state.get("draft"))
        else:
            st.session_state.draft_upload_active = True
            raw = upload.getvalue()
            identity = _upload_identity(upload.name, raw)
            digest = hashlib.sha256(raw).hexdigest()
            existing = _draft(st.session_state.get("draft"))
            attempt = st.session_state.get("draft_attempt", {})
            same_existing = (
                existing is not None and existing.sha256 == digest and existing.filename == upload.name
            )
            if not same_existing and attempt.get("identity") != identity:
                try:
                    extracted = extract_text(upload.name, raw, cfg)
                    st.session_state.draft = extracted.to_dict()
                    st.session_state.draft_error = None
                    st.session_state.draft_attempt = {"identity": identity, "error": None}
                except UploadError as error:
                    st.session_state.pop("draft", None)
                    st.session_state.draft_error = {"key": error.message_key, "params": error.params}
                    st.session_state.draft_attempt = {
                        "identity": identity, "error": st.session_state.draft_error,
                    }
            draft = _draft(st.session_state.get("draft"))
        if error := st.session_state.get("draft_error"):
            st.error(t(error["key"], **error["params"]))
        if draft is None:
            st.markdown(f'<div class="mentor-muted">{escape(t("draft.empty"))}</div>', unsafe_allow_html=True)
            return

        paragraphs = split_paragraphs(draft.text)
        parts = split_parts(paragraphs, cfg.upload.feedback_part_chars)
        summary = t(
            "draft.summary", name=draft.filename, words=str(draft.word_count), parts=str(len(parts))
        )
        st.markdown(f'<div class="mentor-muted">{escape(summary)}</div>', unsafe_allow_html=True)
        if draft.truncated:
            st.warning(t("draft.truncated", chars=str(draft.char_count)))
        if draft.page_limited:
            st.warning(t("draft.page_limited", pages=str(cfg.upload.max_pdf_pages)))
        if not parts:
            st.info(t("draft.no_blocks"))
            return
        part_options = list(range(1, len(parts) + 1))
        part_key = f"draft-part-{lang}"
        current_part = st.session_state.get("draft_part", 1)
        st.session_state[part_key] = min(max(current_part, 1), len(parts))
        if len(parts) > 1:
            selected_part = st.selectbox(
                t("draft.title"), part_options, key=part_key,
                format_func=lambda index: t(
                    "draft.part", part=str(index), total=str(len(parts)),
                    first=str(parts[index - 1].first_paragraph),
                    last=str(parts[index - 1].last_paragraph),
                ),
                on_change=_sync_part, args=(part_key,),
                label_visibility="collapsed",
            )
        else:
            selected_part = 1
        st.session_state.draft_part = selected_part
        part = parts[selected_part - 1]
        st.markdown(
            f'<div class="mentor-draft-preview" aria-label="{escape(t("draft.preview"))}">'
            f'{escape(part.text).replace(chr(10), "<br>")}</div>', unsafe_allow_html=True,
        )
        if not key_available:
            env_name = api_key_env_for(cfg, provider)
            st.caption(t("assistant.key_hint", env_name=env_name))
        feedback_clicked = st.button(
            t("draft.feedback"), key="draft-feedback", type="primary",
            disabled=not key_available or pending,
        )
        st.caption(t("draft.feedback_caption", chars=f"{len(part.text):,}"))
        if feedback_clicked:
            display, model = draft_feedback_request(draft.filename, part, len(parts), lang)
            if queue_draft_feedback(cfg, display, model):
                st.rerun()

        paragraph_key = "draft-paragraph"
        paragraph_options = []
        paragraph_number = 0
        for index, block in enumerate(paragraphs, 1):
            if index not in range(part.first_paragraph, part.last_paragraph + 1):
                continue
            scanned = iter_blocks(block)
            if scanned and scanned[0].kind in {"paragraph", "quote"}:
                paragraph_number += 1
                paragraph_options.append((paragraph_number, block))
        if paragraph_options:
            if st.session_state.get(paragraph_key) not in paragraph_options:
                st.session_state[paragraph_key] = paragraph_options[0]
            selected = st.selectbox(
                t("draft.paragraph"), paragraph_options, key=paragraph_key,
                format_func=lambda pair: t("draft.paragraph_option", n=str(pair[0]), text=pair[1][:70]),
            )
            st.button(
                t("draft.to_assistant"), key="draft-to-assistant", type="secondary",
                on_click=_copy_paragraph,
                args=(markdown_to_plain(selected[1]), cfg.assistant.max_paragraph_chars),
            )
        else:
            st.info(t("draft.no_prose"))
        if notice := st.session_state.get("draft_copy_notice"):
            st.info(t(notice["key"], **notice["params"]))
