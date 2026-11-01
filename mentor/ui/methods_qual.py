"""Qualitative workspace cards. Transcript text is rendered locally and never passed to a model."""

from __future__ import annotations

import hashlib
import html
import json
import secrets
from collections import OrderedDict

import altair as alt
import pandas as pd
import streamlit as st

from mentor.files.extract import extract_text
from mentor.i18n import t
from mentor.llm.client import LLMError
from mentor.methods.content import load_approaches, load_interview_bank
from mentor.methods.qual import (
    agreement,
    apply_replacements,
    co_occurrence,
    code_frequency,
    codebook_from_csv,
    codebook_to_csv,
    codings_to_csv,
    estimate_minutes,
    find_identifiers,
    guide_markdown,
    guide_text,
    lint_question,
    quotes_by_theme_markdown,
    ranked_disagreement_groups,
    saturation,
    segment,
    segments_to_csv,
    unique_name,
)
from mentor.methods.review import ReviewError, review_items
from mentor.models import GUIDE_QUESTION_MAX_CHARS
from mentor.textsafe import markdown_escape


def _within_cap(text: str, cap: int) -> bool:
    return isinstance(text, str) and len(text) <= cap


def _id():
    return secrets.token_hex(4)


def _text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _restore_omitted_transcript(transcript, text: str) -> bool:
    """Restore matching hosted text without disturbing its saved codings."""
    if len(segment(text, transcript["segment_mode"]).segments) != transcript.get("segment_count"):
        return False
    transcript["text"] = text
    transcript.pop("text_omitted", None)
    transcript.pop("segment_count", None)
    st.session_state[f"transcript-text-{transcript['id']}"] = text
    return True


def _identifier_choice_key(transcript_id, kind, value):
    digest = hashlib.sha256(f"{kind}\0{value.casefold()}".encode()).hexdigest()[:16]
    return f"anonymise-{transcript_id}-{digest}"


def _review_is_current(text, expected_hash):
    """Confirm that reviewed spans still match the current editor revision."""
    return _text_hash(text) == expected_hash


def _label(row, key):
    return row.get(key + ("_vi" if st.session_state.ui_language == "vi" else ""), row.get(key, ""))


def _upload_error_text(exc):
    return t(
        getattr(exc, "message_key", "upload.error.unreadable"),
        **(getattr(exc, "params", None) or {}),
    )


def _approaches(plan):
    rows = load_approaches()
    ids = [x["id"] for x in rows]
    saved = plan.qual_approach_id
    idx = ids.index(saved) if saved in ids else 0
    selected = st.selectbox(
        t("methods.approach_pick"),
        range(len(rows)),
        index=idx,
        format_func=lambda i: _label(rows[i], "title"),
        key="methods-qual-approach",
    )
    row = rows[selected]
    with st.container(border=True):
        st.markdown(f"### {html.escape(_label(row, 'title'))}")
        for field, title in (
            ("fits_when", "fits"),
            ("data", "data"),
            ("sample", "sample"),
            ("outputs", "outputs"),
        ):
            st.markdown(f"**{t(f'methods.qual.{title}')}**")
            st.write(_label(row, field))
        st.markdown(f"**{t('methods.qual.steps')}**")
        for i, step in enumerate(row["steps" if st.session_state.ui_language != "vi" else "steps_vi"], 1):
            st.write(f"{i}. {step}")
        st.markdown(f"**{t('methods.qual.mistakes')}**")
        for mistake in row["mistakes" if st.session_state.ui_language != "vi" else "mistakes_vi"]:
            st.write("• " + mistake)
        st.caption(t("methods.qual.sources") + ": " + " · ".join(row["key_sources"]))
        if st.button(t("methods.qual.use"), key="methods-save-qual-approach"):
            plan.qual_approach_id = row["id"]
            plan.approach = "qualitative"
            st.toast(t("methods.saved_confirmation"))


def _interview(plan, cfg):
    bank = load_interview_bank()
    guide = plan.interview_guide
    saved_meta = (guide.get("kind", "interview"), guide.get("purpose", "experiences"))
    st.session_state.setdefault("methods-guide-kind", saved_meta[0])
    st.session_state.setdefault("methods-guide-purpose", saved_meta[1])
    kind = st.radio(
        t("methods.guide_kind"),
        ["interview", "focus_group"],
        format_func=lambda x: t(f"methods.guide_kind.{x}"),
        horizontal=True,
        key="methods-guide-kind",
    )
    purpose = st.selectbox(
        t("methods.guide_purpose"),
        list(bank["purposes"]),
        format_func=lambda x: t(f"methods.purpose.{x}"),
        key="methods-guide-purpose",
    )
    if "methods-guide-items" not in st.session_state:
        st.session_state["methods-guide-items"] = [
            {**dict(item), "_ui_id": _id()} for item in guide.get("items", [])
        ]
    items = st.session_state["methods-guide-items"]
    for item in items:
        item.setdefault("_ui_id", _id())
    for section in ("opening", "main", "probe", "closing"):
        with st.expander(t(f"methods.section.{section}"), expanded=section == "main"):
            questions = bank["purposes"][purpose][section]
            pick = st.selectbox(
                t("methods.bank_add"),
                [""] + list(range(len(questions))),
                format_func=lambda i, questions=questions: (
                    "—" if i == "" else questions[i]["vi" if st.session_state.ui_language == "vi" else "en"]
                ),
                key=f"methods-bank-{section}",
            )
            if st.button(t("methods.add_question"), key=f"methods-add-{section}") and pick != "":
                if len(items) < cfg.methods.max_guide_items:
                    items.append({"section": section, "text": questions[pick]["en"], "_ui_id": _id()})
                    st.rerun()
            if (
                st.button(t("methods.write_question"), key=f"methods-custom-{section}")
                and len(items) < cfg.methods.max_guide_items
            ):
                items.append({"section": section, "text": "", "_ui_id": _id()})
                st.rerun()
            for item in [x for x in items if x.get("section") == section]:
                actual = items.index(item)
                item["text"] = st.text_area(
                    t("methods.question"),
                    item.get("text", ""),
                    key=f"methods-guide-text-{item['_ui_id']}",
                    height=70,
                    max_chars=GUIDE_QUESTION_MAX_CHARS,
                )
                issues = lint_question(item["text"], section)
                for issue in issues:
                    st.caption(t(f"methods.guide_lint.{issue.kind}"))
                    st.caption(t(f"methods.guide_suggest.{issue.kind}"))
                cols = st.columns(3)
                if cols[0].button("↑", key=f"methods-up-{actual}") and actual > 0:
                    items[actual - 1], items[actual] = items[actual], items[actual - 1]
                    st.rerun()
                if cols[1].button("↓", key=f"methods-down-{actual}") and actual < len(items) - 1:
                    items[actual + 1], items[actual] = items[actual], items[actual + 1]
                    st.rerun()
                if cols[2].button(t("methods.delete"), key=f"methods-del-{actual}"):
                    items.pop(actual)
                    st.rerun()
    low, high = estimate_minutes(items, kind)
    st.caption(t("methods.guide_timing", low=low, high=high))
    chosen = [x["text"] for x in items]
    current_hash = hashlib.sha256(json.dumps(chosen, ensure_ascii=False).encode("utf-8")).hexdigest()
    if st.session_state.get("methods_guide_review_items_hash") != current_hash:
        st.session_state.methods_guide_review_findings = []
    can_review = (
        bool(chosen)
        and len(chosen) <= cfg.methods.review_max_items
        and all(len(x) <= cfg.methods.review_item_chars for x in chosen)
    )
    from mentor.config import has_api_key

    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    key_ok = has_api_key(cfg, provider)
    if not key_ok:
        st.caption(t("methods.no_key"))
    if st.button(t("methods.review"), key="methods-guide-review", disabled=not (can_review and key_ok)):
        try:
            from mentor.ui.llm_session import get_session_client

            cache = st.session_state.setdefault("methods_review_cache", OrderedDict())
            found = review_items(get_session_client(cfg), chosen, st.session_state.ui_language, cfg, cache)
            st.session_state.methods_guide_review_findings = found
            st.session_state.methods_guide_review_items_hash = current_hash
        except ReviewError as exc:
            st.error(t(exc.message_key))
        except LLMError as exc:
            st.error(t(exc.message_key, **exc.params))
    findings = (
        st.session_state.get("methods_guide_review_findings", [])
        if st.session_state.get("methods_guide_review_items_hash") == current_hash
        else []
    )
    for row in findings:
        st.text(f"{row['n']}. {row['reason']}\n\n{row['fix']}")
        if row["n"] <= len(items) and row.get("fix", "").strip():
            st.button(
                t("methods.use_wording"),
                key=f"methods-guide-fix-{row['n']}",
                on_click=_set_guide_wording,
                args=(
                    items[row["n"] - 1],
                    f"methods-guide-text-{items[row['n'] - 1]['_ui_id']}",
                    row["fix"],
                    GUIDE_QUESTION_MAX_CHARS,
                ),
            )
    if st.session_state.pop("methods-guide-limit-error", False):
        st.error(t("methods.limit_reject"))
    plan.interview_guide = {
        "kind": kind,
        "purpose": purpose,
        "items": [
            {"section": item["section"], "text": item["text"]}
            for item in items[: cfg.methods.max_guide_items]
        ],
    }
    st.session_state["methods-guide-saved-meta"] = (kind, purpose)
    if items:
        st.download_button(
            t("methods.guide_export_md"),
            guide_markdown(items, st.session_state.ui_language),
            "interview-guide.md",
            key="methods-guide-md",
        )
    if items:
        st.download_button(
            t("methods.guide_export_txt"),
            guide_text(items, st.session_state.ui_language),
            "interview-guide.txt",
            key="methods-guide-txt",
        )


def _transcripts(plan, cfg):
    from mentor.methods.qual import segment

    project = st.session_state.project
    if cfg.storage.backend == "sql":
        st.session_state.setdefault("methods-save-transcripts", project.save_transcripts)
        st.checkbox(
            t("methods.save_transcripts"),
            key="methods-save-transcripts",
            on_change=_save_transcripts_preference,
            args=(project,),
        )
        st.caption(
            t("methods.transcripts_database" if project.save_transcripts else "methods.transcripts_tab_only")
        )
    else:
        st.caption(t("methods.transcripts_local"))
    name = st.text_input(t("methods.transcript_name"), key="methods-new-transcript-name", max_chars=120)
    paste = st.text_area(
        t("methods.transcript_text"),
        key="methods-new-transcript-text",
        height=140,
        max_chars=cfg.methods.max_transcript_chars,
    )
    upload = st.file_uploader(
        t("methods.transcript_upload"), type=["txt", "docx"], key="methods-transcript-upload"
    )
    if st.button(t("methods.transcript_add"), key="methods-transcript-add"):
        text = paste
        if upload:
            try:
                extracted = extract_text(
                    upload.name, upload.getvalue(), cfg, max_chars=cfg.methods.max_transcript_chars
                )
                if extracted.truncated:
                    st.error(t("methods.transcript_upload_cap", cap=cfg.methods.max_transcript_chars))
                    return
                text = extracted.text
            except Exception as exc:
                st.error(_upload_error_text(exc))
                return
        if upload and text.strip():
            restore_name = name.strip() or upload.name
            omitted = next(
                (tr for tr in plan.transcripts if tr.get("text_omitted") and tr["name"] == restore_name),
                None,
            )
            if omitted:
                if not _restore_omitted_transcript(omitted, text):
                    st.error(t("methods.transcript_mismatch"))
                    return
                st.rerun()
        if (
            text.strip()
            and len(text) <= cfg.methods.max_transcript_chars
            and len(plan.transcripts) < cfg.methods.max_transcripts
        ):
            plan.transcripts.append(
                {
                    "id": _id(),
                    "name": unique_name(
                        name or (upload.name if upload else t("methods.transcript_unnamed")),
                        [x["name"] for x in plan.transcripts],
                    ),
                    "text": text,
                    "segment_mode": "paragraph",
                    "checked": False,
                }
            )
            st.rerun()
        elif text.strip() and len(text) > cfg.methods.max_transcript_chars:
            st.error(t("methods.limit_transcripts"))
        elif len(plan.transcripts) >= cfg.methods.max_transcripts:
            st.error(t("methods.limit_reject"))
        elif len(plan.transcripts) >= cfg.methods.max_transcripts:
            st.error(t("methods.limit_reject"))
    for tr in plan.transcripts:
        with st.container(border=True):
            locked = any(r["transcript_id"] == tr["id"] for r in plan.codings)
            segmented = segment(tr["text"], tr["segment_mode"])
            status = "coded" if locked else "checked" if tr["checked"] else "needs"
            st.text(
                f"{tr['name']} · {len(tr['text'].split())} {t('methods.words')} · "
                f"{t('methods.transcript_segments', count=len(segmented.segments))} · "
                f"{t(f'methods.transcript_status.{status}')}"
            )
            if not tr["text"]:
                st.info(t("methods.transcript_not_saved"))
            transcript_text_key = f"transcript-text-{tr['id']}"
            text_kwargs = {"value": tr["text"]} if transcript_text_key not in st.session_state else {}
            newtext = st.text_area(
                t("methods.transcript_text"),
                key=transcript_text_key,
                height=100,
                disabled=locked,
                max_chars=cfg.methods.max_transcript_chars,
                **text_kwargs,
            )
            mode = st.selectbox(
                t("methods.segment_mode"),
                ["paragraph", "speaker"],
                index=0 if tr["segment_mode"] == "paragraph" else 1,
                format_func=lambda x: t(f"methods.segment.{x}"),
                key=f"segment-mode-{tr['id']}",
                disabled=locked,
            )
            # Read the widget value before computing review spans or allowing replacement.
            original_text = tr["text"]
            tr["text"] = newtext
            if newtext != original_text:
                tr["checked"] = False
            flags = find_identifiers(newtext)
            text_hash = _text_hash(newtext)
            st.caption(t("methods.flags_count", count=len(flags)))
            choice_keys = {}
            distinct = {}
            for flag in flags:
                distinct.setdefault(flag.text.casefold(), flag)
            for value, flag in distinct.items():
                choice_key = _identifier_choice_key(tr["id"], flag.kind, value)
                choice_keys[value] = choice_key
                left = max(0, flag.start - 35)
                right = min(len(tr["text"]), flag.end + 35)
                context = (
                    f"{t(f'methods.flag.{flag.kind}')} · {sum(x.text.casefold() == value for x in flags)}: "
                )
                st.text(context + f"…{tr['text'][left:right]}…")
                st.selectbox(
                    t("methods.replace_with"),
                    [
                        "",
                        "[P1]",
                        "[Org]",
                        "[Place]",
                        "[Email]",
                        "[Phone]",
                        "[URL]",
                        "[ID]",
                        "__KEEP__",
                    ],
                    format_func=lambda x: t("methods.keep") if x == "__KEEP__" else x or "—",
                    key=choice_key,
                )
            if flags:
                st.button(
                    t("methods.apply_replacements"),
                    key=f"apply-anon-{tr['id']}",
                    on_click=_apply_transcript_replacements,
                    args=(plan, tr["id"], text_hash, flags, choice_keys, cfg.methods.max_transcript_chars),
                    disabled=locked,
                )
            changed_notice = st.session_state.pop("methods-anonymise-error", "")
            if changed_notice:
                st.error(changed_notice)
            remaining = bool(flags)
            review_key = f"review-flags-{tr['id']}-{text_hash}"
            reviewed = st.checkbox(t("methods.review_remaining"), key=review_key) if remaining else False
            if st.button(
                t("methods.mark_checked"), key=f"checked-{tr['id']}", disabled=remaining and not reviewed
            ):
                tr["checked"] = True
            if not locked:
                tr["text"] = newtext
                tr["segment_mode"] = mode
            else:
                st.warning(t("methods.transcript_locked"))
                confirm = st.checkbox(t("methods.unlock_confirm"), key=f"unlock-confirm-{tr['id']}")
                st.button(
                    t("methods.unlock_transcript"),
                    key=f"unlock-{tr['id']}",
                    disabled=not confirm,
                    on_click=_unlock_transcript,
                    args=(plan, tr["id"]),
                )
            preview = segment(tr["text"], tr["segment_mode"])
            if preview.fell_back:
                st.caption(t("methods.segment_fallback"))
            for seg in preview.segments[:3]:
                st.text(f"{seg.index + 1}. {seg.speaker}: {seg.text[:260]}")
            if st.button(t("methods.delete_transcript"), key=f"delete-transcript-{tr['id']}"):
                plan.transcripts.remove(tr)
                plan.codings = [row for row in plan.codings if row["transcript_id"] != tr["id"]]
                plan.memos = [
                    {**memo, "transcript_id": ""} if memo.get("transcript_id") == tr["id"] else memo
                    for memo in plan.memos
                ]
                st.rerun()


def _save_transcripts_preference(project):
    """Keep the transcript storage choice on the project for its next autosave."""
    project.save_transcripts = bool(st.session_state.get("methods-save-transcripts", False))


def _apply_transcript_replacements(plan, transcript_id, expected_hash, flags, choice_keys, cap):
    transcript = next((item for item in plan.transcripts if item["id"] == transcript_id), None)
    if transcript is not None:
        text = st.session_state.get(f"transcript-text-{transcript_id}", transcript["text"])
        if not _review_is_current(text, expected_hash):
            st.session_state["methods-anonymise-error"] = t("methods.text_changed_review")
            return
        choices = {value: st.session_state.get(key, "") for value, key in choice_keys.items()}
        updated = apply_replacements(text, flags, choices)
        if len(updated) > cap:
            st.session_state["methods-anonymise-error"] = t("methods.limit_reject")
            return
        transcript["text"] = updated
        transcript["checked"] = False
        st.session_state[f"transcript-text-{transcript_id}"] = updated


def _save_trust_choice(plan, strategy_id, widget_key, twin_keys):
    value = bool(st.session_state.get(widget_key, False))
    plan.trust[strategy_id] = value
    for twin_key in twin_keys:
        st.session_state[twin_key] = value


def _set_guide_wording(item, widget_key, wording, cap):
    if not _within_cap(wording, cap):
        st.session_state["methods-guide-limit-error"] = True
        st.session_state[widget_key] = item["text"]
        return
    st.session_state.pop("methods-guide-limit-error", None)
    item["text"] = wording
    st.session_state[widget_key] = wording


def _unlock_transcript(plan, transcript_id):
    plan.codings = [row for row in plan.codings if row["transcript_id"] != transcript_id]
    st.session_state[f"unlock-confirm-{transcript_id}"] = False


def _move_transcript(plan, index, direction):
    target = index + direction
    if 0 <= target < len(plan.transcripts):
        plan.transcripts[index], plan.transcripts[target] = plan.transcripts[target], plan.transcripts[index]


def _coding(plan, cfg):
    view = (
        st.segmented_control(
            t("methods.coding_view"),
            ["codebook", "code", "memos", "themes", "views"],
            format_func=lambda x: t(f"methods.coding.{x}"),
            key="methods-coding-view",
            default="codebook",
        )
        or "codebook"
    )
    if view == "codebook":
        name = st.text_input(t("methods.code_name"), key="methods-code-name", max_chars=80)
        definition = st.text_area(
            t("methods.code_definition"), key="methods-code-definition", max_chars=cfg.methods.note_chars
        )
        if (
            st.button(t("methods.add_code"), key="methods-add-code")
            and name.strip()
            and len(plan.codebook) < cfg.methods.max_codes
        ):
            plan.codebook.append(
                {
                    "id": _id(),
                    "name": unique_name(name, [x["name"] for x in plan.codebook], 80),
                    "definition": definition,
                    "include": "",
                    "exclude": "",
                    "example": "",
                }
            )
        for code in list(plan.codebook):
            with st.expander(t("methods.code_details")):
                st.text(code["name"])
                proposed = st.text_input(
                    t("methods.code_name"), code["name"], key=f"edit-code-name-{code['id']}", max_chars=80
                )
                other_names = [x["name"] for x in plan.codebook if x["id"] != code["id"]]
                code["name"] = unique_name(proposed, other_names, 80)
                for field in ("definition", "include", "exclude", "example"):
                    code[field] = st.text_area(
                        t(f"methods.code_field.{field}"),
                        code.get(field, ""),
                        key=f"edit-code-{field}-{code['id']}",
                        height=60,
                        max_chars=cfg.methods.note_chars,
                    )
            if st.button(t("methods.delete"), key=f"delete-code-{code['id']}"):
                plan.codebook.remove(code)
                plan.codings = [
                    {**r, "code_ids": [x for x in r["code_ids"] if x != code["id"]]} for r in plan.codings
                ]
                plan.codings = [r for r in plan.codings if r["code_ids"]]
                plan.memos = [
                    {**m, "code_id": ""} if m.get("code_id") == code["id"] else m for m in plan.memos
                ]
                plan.themes = [
                    {**th, "code_ids": [x for x in th["code_ids"] if x != code["id"]]} for th in plan.themes
                ]
                st.rerun()
        if plan.codebook:
            st.download_button(
                t("methods.export_csv"), codebook_to_csv(plan.codebook), "codebook.csv", key="codebook-export"
            )
        file = st.file_uploader(t("methods.import_codebook"), type=["csv"], key="codebook-import")
        if file and st.button(t("methods.import_button"), key="codebook-import-button"):
            before = len(plan.codebook)
            codes, report = codebook_from_csv(file.getvalue(), cfg, plan.codebook)
            existing = {x["name"].casefold() for x in plan.codebook}
            for row in codes:
                if row["name"].casefold() not in existing and len(plan.codebook) < cfg.methods.max_codes:
                    plan.codebook.append({"id": _id(), **row})
                    existing.add(row["name"].casefold())
            if report["error"]:
                st.error(t(f"methods.codebook_error.{report['error']}"))
            st.info(
                t(
                    "methods.codebook_import_report",
                    added=len(plan.codebook) - before,
                    duplicates=report.get("duplicate_count", len(report["duplicates"])),
                    skipped=report["skipped"] + (len(codes) if report["error"] else 0),
                )
            )
    elif view == "code":
        available = [tr for tr in plan.transcripts if tr["checked"]]
        if not available:
            st.info(t("methods.need_checked_transcript"))
            return
        tr = st.selectbox(
            t("methods.transcript_pick"),
            available,
            format_func=lambda x: x["name"],
            key="methods-code-transcript",
        )
        segs = segment(tr["text"], tr["segment_mode"]).segments
        codes = plan.codebook
        new_name = st.text_input(t("methods.code_name"), key="methods-inline-code-name", max_chars=80)
        new_definition = st.text_input(
            t("methods.code_definition"),
            key="methods-inline-code-definition",
            max_chars=cfg.methods.note_chars,
        )
        if (
            st.button(t("methods.add_code"), key="methods-inline-add-code")
            and new_name.strip()
            and len(plan.codebook) < cfg.methods.max_codes
        ):
            plan.codebook.append(
                {
                    "id": _id(),
                    "name": unique_name(new_name, [x["name"] for x in plan.codebook], 80),
                    "definition": new_definition,
                    "include": "",
                    "exclude": "",
                    "example": "",
                }
            )
            st.rerun()
        page_count = max(1, (len(segs) + 9) // 10)
        page = st.selectbox(
            t("methods.segment_page"),
            range(page_count),
            format_func=lambda n: str(n + 1),
            key=f"coding-page-{tr['id']}",
        )
        for seg in segs[page * 10 : (page + 1) * 10]:
            st.text(f"{seg.index + 1} · {seg.speaker}\n{seg.text}")
            previous = next(
                (r for r in plan.codings if r["transcript_id"] == tr["id"] and r["segment"] == seg.index),
                {"code_ids": []},
            )
            selected = st.multiselect(
                t("methods.assign_codes"),
                codes,
                default=[c for c in codes if c["id"] in previous["code_ids"]],
                format_func=lambda c: c["name"],
                key=f"coding-{tr['id']}-{seg.index}",
            )
            existing_row = next(
                (r for r in plan.codings if r["transcript_id"] == tr["id"] and r["segment"] == seg.index),
                None,
            )
            if existing_row is not None:
                plan.codings.remove(existing_row)
            if selected and (existing_row is not None or len(plan.codings) < cfg.methods.max_coding_rows):
                plan.codings.append(
                    {
                        "transcript_id": tr["id"],
                        "segment": seg.index,
                        "code_ids": [c["id"] for c in selected],
                    }
                )
            elif selected:
                st.error(t("methods.limit_reject"))
    elif view == "memos":
        text = st.text_area(t("methods.memo_text"), key="methods-memo-text", max_chars=cfg.methods.note_chars)
        memo_transcript = st.selectbox(
            t("methods.transcript_pick"),
            [""] + plan.transcripts,
            format_func=lambda x: x if isinstance(x, str) else x["name"],
            key="methods-memo-transcript",
        )
        memo_code = st.selectbox(
            t("methods.code_name"),
            [""] + plan.codebook,
            format_func=lambda x: x if isinstance(x, str) else x["name"],
            key="methods-memo-code",
        )
        if st.button(t("methods.add_memo"), key="methods-add-memo") and text.strip():
            if not _within_cap(text, cfg.methods.note_chars):
                st.error(t("methods.limit_reject"))
            elif len(plan.memos) >= cfg.methods.max_memos:
                st.error(t("methods.limit_reject"))
            else:
                plan.memos.append(
                    {
                        "id": _id(),
                        "ts": str(__import__("datetime").datetime.now().isoformat(timespec="minutes")),
                        "text": text,
                        "code_id": memo_code.get("id", "") if isinstance(memo_code, dict) else "",
                        "transcript_id": memo_transcript.get("id", "")
                        if isinstance(memo_transcript, dict)
                        else "",
                    }
                )
        for memo in plan.memos:
            import datetime

            try:
                stamp = datetime.datetime.fromisoformat(memo.get("ts", ""))
                memo_date = (stamp.astimezone() if stamp.tzinfo else stamp).date().isoformat()
            except (TypeError, ValueError):
                memo_date = memo.get("ts", "")[:10]
            code_name = next((c["name"] for c in plan.codebook if c["id"] == memo.get("code_id")), "")
            transcript_name = next(
                (x["name"] for x in plan.transcripts if x["id"] == memo.get("transcript_id")), ""
            )
            st.text(" · ".join(x for x in (memo_date, code_name, transcript_name) if x))
            st.text(memo["text"])
    elif view == "themes":
        name = st.text_input(t("methods.theme_name"), key="methods-theme-name", max_chars=80)
        definition = st.text_area(
            t("methods.theme_definition"), key="methods-theme-definition", max_chars=cfg.methods.note_chars
        )
        selected = st.multiselect(
            t("methods.theme_codes"),
            plan.codebook,
            format_func=lambda x: x["name"],
            key="methods-theme-codes",
        )
        if (
            st.button(t("methods.add_theme"), key="methods-add-theme")
            and name.strip()
            and len(plan.themes) < cfg.methods.max_themes
        ):
            plan.themes.append(
                {
                    "id": _id(),
                    "name": unique_name(name, [x["name"] for x in plan.themes], 80),
                    "definition": definition,
                    "code_ids": [x["id"] for x in selected],
                }
            )
    else:
        freq = code_frequency(plan.transcripts, plan.codings, plan.codebook)
        internal_columns = ["__code", "__segments", "__transcripts"] + [
            f"t:{tr['id']}" for tr in plan.transcripts
        ]
        display_labels = [
            t("methods.table.code"),
            t("methods.table.segments"),
            t("methods.table.transcripts"),
        ]
        display_labels.extend(tr["name"] for tr in plan.transcripts)
        seen_labels = set()
        unique_labels = []
        for label in display_labels:
            base, candidate, suffix = label, label, 2
            while candidate.casefold() in seen_labels:
                candidate = f"{base} ({suffix})"
                suffix += 1
            seen_labels.add(candidate.casefold())
            unique_labels.append(candidate)
        frequency_rows = [
            {
                "__code": v["name"],
                "__segments": v["total"],
                "__transcripts": v["transcripts"],
                **{f"t:{tr['id']}": v["by_transcript"].get(tr["name"], 0) for tr in plan.transcripts},
            }
            for v in freq.values()
        ]
        frame = pd.DataFrame(frequency_rows, columns=internal_columns).rename(
            columns=dict(zip(internal_columns, unique_labels, strict=True))
        )
        st.dataframe(
            frame,
            width="stretch",
            hide_index=True,
        )
        matrix = co_occurrence(plan.codings, plan.codebook)
        labels = {item["id"]: item["name"] for item in plan.codebook}
        st.dataframe(pd.DataFrame(matrix).rename(index=labels, columns=labels), width="stretch")
        curve = saturation(plan.transcripts, plan.codings)
        if curve:
            st.caption(t("methods.saturation_order"))
            for i, transcript in enumerate(plan.transcripts):
                left, right = st.columns(2)
                left.text(transcript["name"])
                left.button(
                    "↑",
                    key=f"saturation-up-{transcript['id']}",
                    disabled=i == 0,
                    on_click=_move_transcript,
                    args=(plan, i, -1),
                )
                right.button(
                    "↓",
                    key=f"saturation-down-{transcript['id']}",
                    disabled=i == len(plan.transcripts) - 1,
                    on_click=_move_transcript,
                    args=(plan, i, 1),
                )
            transcript_label = t("methods.table.transcripts")
            new_codes_label = t("methods.table.new_codes")
            cumulative_label = t("methods.cumulative_axis")
            frame = pd.DataFrame(
                [
                    {
                        transcript_label: next(
                            (tr["name"] for tr in plan.transcripts if tr["id"] == row["transcript_id"]), ""
                        ),
                        new_codes_label: row["new_count"],
                        cumulative_label: row["cumulative"],
                    }
                    for row in curve
                ]
            )
            chart = (
                alt.Chart(frame)
                .mark_bar(color="#6D5DF6")
                .encode(
                    x=alt.X(
                        f"{transcript_label}:N",
                        title=t("methods.transcript_axis"),
                        sort=[x["name"] for x in plan.transcripts],
                    ),
                    y=alt.Y(f"{new_codes_label}:Q", title=t("methods.new_codes_axis")),
                    tooltip=[transcript_label, new_codes_label, cumulative_label],
                )
            )
            st.altair_chart(chart, width="stretch")
        st.caption(t("methods.saturation_note"))
        if plan.themes:
            st.download_button(
                t("methods.theme_quotes"),
                quotes_by_theme_markdown(
                    plan.themes,
                    plan.codebook,
                    plan.transcripts,
                    plan.codings,
                    st.session_state.ui_language,
                ),
                "themes.md",
                key="themes-quotes",
            )


def _agreement(plan, cfg):
    if plan.transcripts:
        st.download_button(
            t("methods.second_coder_segments"),
            segments_to_csv(plan.transcripts),
            "segments.csv",
            key="segments-csv",
        )
    if plan.codings:
        st.download_button(
            t("methods.my_codings"),
            codings_to_csv(plan.transcripts, plan.codings, plan.codebook),
            "my-coding.csv",
            key="my-coding-csv",
        )
    uploaded = st.file_uploader(t("methods.their_codings"), type=["csv"], key="second-coder-csv")
    if uploaded and st.button(t("methods.compare_codings"), key="compare-codings"):
        from mentor.methods.qual import codings_from_csv

        theirs, report = codings_from_csv(uploaded.getvalue(), plan.transcripts, plan.codebook, cfg)
        if report.get("error"):
            st.error(t(f"methods.coding_error.{report['error']}"))
            return
        declared = [
            {"transcript_id": transcript_id, "segment": -1, "code_ids": []}
            for transcript_id in report.get("transcript_ids", [])
        ]
        result = agreement(plan.codings, [*theirs, *declared], plan.transcripts, plan.codebook)
        overall = result["overall"]
        st.metric(t("methods.percent_agreement"), f"{overall.po:.1%}")
        st.metric(
            t("methods.kappa"), f"{overall.kappa:.3f}" if overall.kappa is not None else t("methods.kappa_na")
        )
        st.info(
            t(
                "methods.coding_import_report",
                rows=report["rows"],
                transcripts=report["unknown_transcripts"].get("count", 0)
                if isinstance(report["unknown_transcripts"], dict)
                else 0,
                segments=report["unknown_segments"].get("count", 0)
                if isinstance(report["unknown_segments"], dict)
                else 0,
                codes=report["unknown_codes"].get("count", 0)
                if isinstance(report["unknown_codes"], dict)
                else 0,
            )
        )
        st.caption(t("methods.kappa_note"))
        st.session_state["methods-agreement-pending"] = {
            "n": overall.n,
            "percent": overall.po,
            **({"kappa": overall.kappa} if overall.kappa is not None else {}),
            "per_code": {
                code_id: {
                    "percent": result["per_code"][code_id].po,
                    **(
                        {"kappa": result["per_code"][code_id].kappa}
                        if result["per_code"][code_id].kappa is not None
                        else {}
                    ),
                }
                for code_id in result["per_code"]
            },
        }
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        t("methods.table.code"): c["name"],
                        t("methods.table.agreement"): f"{result['per_code'][c['id']].po:.1%}",
                        t("methods.kappa"): f"{result['per_code'][c['id']].kappa:.3f}"
                        if result["per_code"][c["id"]].kappa is not None
                        else t("methods.kappa_na"),
                    }
                    for c in plan.codebook
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        transcript_names = {item["id"]: item["name"] for item in plan.transcripts}
        for group in ranked_disagreement_groups(
            result["disagreements"], counts=result["disagreement_counts"]
        ):
            code_id, count = group["code_id"], group["count"]
            code_name = next((code["name"] for code in plan.codebook if code["id"] == code_id), code_id)
            st.text(f"{code_name} · {count}")
            for disagreement in group["references"]:
                mine_label = t("methods.yes") if disagreement["mine"] else t("methods.no")
                their_label = t("methods.yes") if disagreement["theirs"] else t("methods.no")
                st.text(
                    f"{transcript_names.get(disagreement['transcript_id'], '')} · "
                    f"{disagreement['segment'] + 1}: {mine_label} / {their_label}"
                )
    pending = st.session_state.get("methods-agreement-pending")
    if pending and st.button(t("methods.save_agreement"), key="methods-save-agreement"):
        plan.agreement = pending
        st.session_state.pop("methods-agreement-pending", None)
        st.toast(t("methods.saved_confirmation"))


def _trust(plan, cfg):
    from mentor.methods.content import load_planner

    strategies = load_planner()["trust"]
    automatic = {
        "journal_started": bool(plan.journal),
        "agreement_checked": bool(plan.agreement),
    }
    by_criterion = {}
    for strategy in strategies:
        by_criterion.setdefault(strategy["criterion"], []).append(strategy)
    for criterion, rows in by_criterion.items():
        with st.container(border=True):
            st.markdown(f"### {t(f'methods.trust.{criterion}')}")
            for strategy in rows:
                strategy_id = strategy["id"]
                is_auto = strategy.get("auto") is not None
                auto_done = bool(automatic.get(strategy.get("auto"), False)) if is_auto else False
                label = strategy["label_vi" if st.session_state.ui_language == "vi" else "label"]
                hint = strategy["hint_vi" if st.session_state.ui_language == "vi" else "hint"]
                widget_key = f"trust-{criterion}-{strategy_id}"
                twin_keys = [
                    f"trust-{row['criterion']}-{row['id']}" for row in strategies if row["id"] == strategy_id
                ]
                if is_auto:
                    st.session_state[widget_key] = auto_done
                    plan.trust[strategy_id] = auto_done
                else:
                    st.session_state.setdefault(widget_key, plan.trust.get(strategy_id, False))
                st.checkbox(
                    label + (" · " + t("methods.done_lab") if auto_done else ""),
                    key=widget_key,
                    disabled=is_auto,
                    on_change=None if is_auto else _save_trust_choice,
                    args=() if is_auto else (plan, strategy_id, widget_key, twin_keys),
                )
                st.caption(hint)
    import datetime

    journal_date = st.date_input(
        t("methods.journal_date"), value=datetime.date.today(), key="methods-journal-date"
    )
    text = st.text_area(
        t("methods.journal_entry"), key="methods-journal-entry", max_chars=cfg.methods.note_chars
    )
    if (
        st.button(t("methods.journal_add"), key="methods-journal-add")
        and text.strip()
        and len(plan.journal) < cfg.methods.max_journal_entries
    ):
        if _within_cap(text, cfg.methods.note_chars):
            plan.journal.append({"date": journal_date.isoformat(), "text": text})
    for index, entry in sorted(enumerate(plan.journal), key=lambda pair: pair[1]["date"], reverse=True):
        st.text(f"{entry['date']} · {entry['text']}")
        if st.button(t("methods.delete"), key=f"delete-journal-{index}"):
            plan.journal.pop(index)
            st.rerun()
    if plan.journal:
        st.download_button(
            t("methods.journal_export"),
            "\n\n".join(f"## {x['date']}\n\n{markdown_escape(x['text'])}" for x in plan.journal),
            "reflexive-journal.md",
            key="journal-export",
        )


def render_qual_mode(plan, cfg, mode):
    if mode == "approaches":
        _approaches(plan)
    elif mode == "interview":
        _interview(plan, cfg)
    elif mode == "transcripts":
        _transcripts(plan, cfg)
    elif mode == "coding":
        _coding(plan, cfg)
    elif mode == "agreement":
        _agreement(plan, cfg)
    elif mode == "trust":
        _trust(plan, cfg)
