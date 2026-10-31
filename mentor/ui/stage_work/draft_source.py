"""Read the upload card's session-only draft without copying it into the Project."""

import streamlit as st

from mentor.files.extract import ExtractedDraft, split_paragraphs, split_parts


def current_draft(cfg):
    value = st.session_state.get("draft")
    if not value:
        return None, "", []
    draft = value if isinstance(value, ExtractedDraft) else ExtractedDraft.from_dict(value)
    return draft, draft.text, split_parts(split_paragraphs(draft.text), cfg.upload.feedback_part_chars)
