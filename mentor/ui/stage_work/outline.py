"""Paper type picker, word allocation, editable outline, and export."""

from __future__ import annotations

from html import escape
from uuid import uuid4

import streamlit as st

from mentor.i18n import t
from mentor.stages_work.content import load_paper_types
from mentor.stages_work.outline import (
    effective_budget_source,
    outline_issues,
    outline_markdown,
    section_lookup,
    shares_from_structures,
    word_budget,
)
from mentor.textsafe import markdown_escape

_BUDGET_SOURCE_LABELS = {"guide": "sw5.source_guide", "references": "sw5.source_references"}
_ISSUE_LABELS = {
    "no_claims": "sw5.issue.no_claims",
    "unlinked_claim": "sw5.issue.unlinked_claim",
    "over_budget": "sw5.issue.over_budget",
    "duplicate_heading": "sw5.issue.duplicate_heading",
}


def _data(project):
    return project.stage_work.setdefault("outline", {})


def _save(project, field, key):
    _data(project)[field] = st.session_state.get(key)


def _save_section(project, sid, field, key):
    row = next((x for x in _data(project).get("sections", []) if x["id"] == sid), None)
    if row is not None:
        row[field] = st.session_state.get(key)


def _save_claim(project, sid, cid, field, key):
    section = next((x for x in _data(project).get("sections", []) if x["id"] == sid), None)
    claim = next((x for x in section.get("claims", []) if x["id"] == cid), None) if section else None
    if claim is not None:
        claim[field] = st.session_state.get(key)


def _set_paper_type(project, key):
    _data(project)["paper_type"] = st.session_state.get(key)


def _save_budget_source(project, key):
    _data(project)["budget_source"] = st.session_state.get(key)


def _build_outline(project, cfg, typ):
    data = _data(project)
    if len(typ["sections"]) > cfg.stages.max_sections:
        st.session_state["sw5-too-many-sections"] = True
        return
    if data.get("sections") and not st.session_state.get("sw5-replace-outline", False):
        return
    data["paper_type"] = typ["id"]
    data["sections"] = [
        {
            "id": uuid4().hex,
            "type_section_id": section["id"],
            "heading": section["title"],
            "target_words": 0,
            "claims": [],
            "figures": [],
        }
        for section in typ["sections"]
    ]


def _budget_apply(project, budget):
    for section in _data(project).get("sections", []):
        sid = section.get("type_section_id")
        if sid in budget:
            section["target_words"] = budget[sid]
            st.session_state[f"sw-sec-{section['id']}-target_words"] = budget[sid]


def _add_section(project, cfg):
    data = _data(project)
    rows = data.setdefault("sections", [])
    if len(rows) >= cfg.stages.max_sections:
        st.session_state["sw5-cap"] = True
        return
    rows.append(
        {
            "id": uuid4().hex,
            "type_section_id": "",
            "heading": "",
            "target_words": 0,
            "claims": [],
            "figures": [],
        }
    )


def _remove_section(project, sid):
    _data(project)["sections"] = [x for x in _data(project).get("sections", []) if x["id"] != sid]


def _move_section(project, sid, direction):
    rows = _data(project).get("sections", [])
    index = next((i for i, x in enumerate(rows) if x["id"] == sid), -1)
    other = index + direction
    if index >= 0 and 0 <= other < len(rows):
        rows[index], rows[other] = rows[other], rows[index]


def _add_claim(project, sid, cfg):
    section = next((x for x in _data(project).get("sections", []) if x["id"] == sid), None)
    if section is None:
        return
    claims = section.setdefault("claims", [])
    if len(claims) >= cfg.stages.max_claims:
        st.session_state["sw5-cap"] = True
        return
    claims.append({"id": uuid4().hex, "text": "", "sources": []})


def _remove_claim(project, sid, cid):
    section = next((x for x in _data(project).get("sections", []) if x["id"] == sid), None)
    if section:
        section["claims"] = [x for x in section.get("claims", []) if x["id"] != cid]


def _add_figure(project, sid, cfg):
    section = next((x for x in _data(project).get("sections", []) if x["id"] == sid), None)
    if not section:
        return
    figures = section.setdefault("figures", [])
    if len(figures) >= cfg.stages.max_figures:
        st.session_state["sw5-cap"] = True
        return
    figures.append({"id": uuid4().hex, "kind": "figure", "caption": ""})


def _save_figure(project, sid, fid, field, key):
    section = next((x for x in _data(project).get("sections", []) if x["id"] == sid), None)
    row = next((x for x in section.get("figures", []) if x["id"] == fid), None) if section else None
    if row is not None:
        row[field] = st.session_state.get(key)


def _remove_figure(project, sid, fid):
    section = next((x for x in _data(project).get("sections", []) if x["id"] == sid), None)
    if section:
        section["figures"] = [x for x in section.get("figures", []) if x["id"] != fid]


def _type_tab(project, cfg, types):
    data = _data(project)
    ids = [x["id"] for x in types]
    key = "sw5-paper-type"
    st.session_state.setdefault(key, data.get("paper_type", ids[0]))
    vi = st.session_state.get("ui_language") == "vi"
    st.selectbox(
        t("sw5.choose_type"),
        ids,
        format_func=lambda x: markdown_escape(
            next(y["title_vi"] if vi else y["title"] for y in types if y["id"] == x)
        ),
        key=key,
        on_change=_set_paper_type,
        args=(
            project,
            key,
        ),
    )
    selected = next(x for x in types if x["id"] == st.session_state[key])
    st.caption(selected["when_vi"] if vi else selected["when"])
    st.caption(t("sw5.cars_note"))
    if selected.get("guideline"):
        g = selected["guideline"]
        st.markdown(f"[{markdown_escape(g['name'])}]({escape(g['url'], quote=True)})")
    for section in selected["sections"]:
        title = markdown_escape(section["title_vi"] if vi else section["title"])
        st.markdown(f"**{title} · {section['share']}%**")
        st.caption(section["purpose_vi"] if vi else section["purpose"])
        for move in section["moves"]:
            st.markdown(f"- {move['text_vi'] if vi else move['text']}")
    if data.get("sections"):
        st.checkbox(t("sw5.replace"), key="sw5-replace-outline")
    st.button(t("sw5.build"), key="sw5-build", on_click=_build_outline, args=(project, cfg, selected))
    if st.session_state.pop("sw5-too-many-sections", False):
        st.error(t("sw5.section_cap"))


def _word_budget_tab(project, cfg, types):
    data = _data(project)
    typ = next((x for x in types if x["id"] == data.get("paper_type")), None)
    key = "sw5-word-limit"
    st.session_state.setdefault(key, data.get("word_limit", 0))
    st.number_input(
        t("sw5.limit"),
        0,
        cfg.stages.max_word_limit,
        key=key,
        on_change=_save,
        args=(project, "word_limit", key),
    )
    st.caption(t("sw5.guide_note"))
    structures = [
        x
        for x in st.session_state.get("reference_structures", {}).values()
        if (x.get("level") if isinstance(x, dict) else getattr(x, "level", "")) == "full"
    ]
    choices = ["guide", "references"] if structures else ["guide"]
    sourcekey = "sw5-budget-source"
    effective_source = effective_budget_source(data.get("budget_source"), bool(structures))
    synced_key = "sw5-budget-source-availability"
    availability = bool(structures)
    if st.session_state.get(synced_key) != availability:
        st.session_state[sourcekey] = effective_source
        st.session_state[synced_key] = availability
    else:
        st.session_state.setdefault(sourcekey, effective_source)
    st.radio(
        t("sw5.source"),
        choices,
        format_func=lambda x: t(_BUDGET_SOURCE_LABELS[x]),
        key=sourcekey,
        on_change=_save_budget_source,
        args=(project, sourcekey),
    )
    if effective_source == "references" and structures:
        st.caption(t("sw5.reference_count", count=str(len(structures))))
    if not structures:
        st.caption(t("sw5.no_papers"))
    sections = typ["sections"] if typ else []
    guide = {x["id"]: float(x["share"]) for x in sections}
    shares = (
        shares_from_structures(sections, structures)
        if effective_source == "references" and structures
        else None
    )
    shares = shares or guide
    budget = word_budget(int(data.get("word_limit", 0) or 0), shares, [x["id"] for x in sections])
    if sections:
        st.dataframe(
            [
                {
                    t("sw3.column.section"): x["title"],
                    t("sw3.column.share"): f"{shares[x['id']]:.1f}",
                    t("sw3.column.words"): budget.get(x["id"], 0),
                }
                for x in sections
            ],
            hide_index=True,
            use_container_width=True,
        )
    current = sum(x.get("target_words", 0) for x in data.get("sections", []))
    if data.get("word_limit"):
        status = (
            "over" if current > data["word_limit"] else "under" if current < data["word_limit"] else "exact"
        )
        st.caption(
            t(
                f"sw5.current_sum.{status}",
                total=str(current),
                limit=str(data["word_limit"]),
            )
        )
    st.button(t("sw5.apply"), key="sw5-apply-budget", on_click=_budget_apply, args=(project, budget))


def _editor_tab(project, cfg, types):
    data = _data(project)
    sources = project.stage_work.get("literature_review", {}).get("sources", [])
    matrix = {x["id"]: x for x in sources}
    type_sections = section_lookup(types, data.get("paper_type"))
    for index, section in enumerate(data.get("sections", [])):
        sid = section["id"]
        typsec = type_sections.get(section.get("type_section_id"), {})
        vi = st.session_state.get("ui_language") == "vi"
        expander_title = markdown_escape(section.get("heading") or t("sw5.untitled"))
        with st.expander(expander_title, expanded=(index == 0)):
            if typsec:
                st.caption(
                    (typsec["purpose_vi"] if vi else typsec["purpose"])
                    + " · "
                    + "; ".join(x["text_vi"] if vi else x["text"] for x in typsec["moves"])
                )
            for field, label in (("heading", "sw5.heading"), ("target_words", "sw5.target_words")):
                key = f"sw-sec-{sid}-{field}"
                st.session_state.setdefault(key, section.get(field, 0 if field == "target_words" else ""))
                if field == "heading":
                    st.text_input(
                        t(label),
                        key=key,
                        max_chars=cfg.stages.slot_chars,
                        on_change=_save_section,
                        args=(project, sid, field, key),
                    )
                else:
                    st.number_input(
                        t(label),
                        0,
                        cfg.stages.max_word_limit,
                        key=key,
                        on_change=_save_section,
                        args=(project, sid, field, key),
                    )
            for claim in section.get("claims", []):
                cid = claim["id"]
                key = f"sw-claim-{sid}-{cid}-text"
                st.session_state.setdefault(key, claim.get("text", ""))
                st.text_area(
                    t("sw5.claim"),
                    key=key,
                    max_chars=cfg.stages.claim_chars,
                    on_change=_save_claim,
                    args=(project, sid, cid, "text", key),
                    height=70,
                )
                ckey = f"sw-claim-{sid}-{cid}-sources"
                available = [x["id"] for x in sources]
                st.session_state.setdefault(ckey, [x for x in claim.get("sources", []) if x in matrix])

                def _source_label(source_id):
                    source = matrix[source_id]
                    authors = source.get("authors", "")
                    year = source.get("year", "")
                    title = source.get("title", "")
                    return markdown_escape(f"{authors} ({year}) — {title}")

                st.multiselect(
                    t("sw5.sources"),
                    available,
                    format_func=_source_label,
                    key=ckey,
                    on_change=_save_claim,
                    args=(project, sid, cid, "sources", ckey),
                )
                st.button(
                    t("sw3.remove"),
                    key=f"sw5-remove-claim-{cid}",
                    on_click=_remove_claim,
                    args=(project, sid, cid),
                )
            st.button(
                t("sw5.add_claim"), key=f"sw5-add-claim-{sid}", on_click=_add_claim, args=(project, sid, cfg)
            )
            for figure in section.get("figures", []):
                fid = figure["id"]
                key = f"sw-fig-{sid}-{fid}-kind"
                st.session_state.setdefault(key, figure.get("kind", "figure"))
                st.selectbox(
                    t("sw5.kind"),
                    ["figure", "table"],
                    format_func=lambda kind: t(f"sw5.kind.{kind}"),
                    key=key,
                    on_change=_save_figure,
                    args=(project, sid, fid, "kind", key),
                )
                key = f"sw-fig-{sid}-{fid}-caption"
                st.session_state.setdefault(key, figure.get("caption", ""))
                st.text_input(
                    t("sw5.caption"),
                    key=key,
                    max_chars=cfg.stages.slot_chars,
                    on_change=_save_figure,
                    args=(project, sid, fid, "caption", key),
                )
                st.button(
                    t("sw3.remove"),
                    key=f"sw5-remove-figure-{fid}",
                    on_click=_remove_figure,
                    args=(project, sid, fid),
                )
            st.button(
                t("sw5.add_figure"),
                key=f"sw5-add-figure-{sid}",
                on_click=_add_figure,
                args=(project, sid, cfg),
            )
            a, b, c = st.columns(3)
            a.button(
                "↑", key=f"sw5-up-{sid}", disabled=index == 0, on_click=_move_section, args=(project, sid, -1)
            )
            b.button(
                "↓",
                key=f"sw5-down-{sid}",
                disabled=index == len(data.get("sections", [])) - 1,
                on_click=_move_section,
                args=(project, sid, 1),
            )
            c.button(
                t("sw3.remove"),
                key=f"sw5-remove-section-{sid}",
                on_click=_remove_section,
                args=(project, sid),
            )
    st.button(t("sw5.add_section"), key="sw5-add-section", on_click=_add_section, args=(project, cfg))
    for issue in outline_issues(
        data.get("sections", []), types, {x["id"] for x in sources}, data.get("word_limit", 0)
    ):
        st.warning(t(_ISSUE_LABELS[issue["id"]]))


def render_outline(project, cfg):
    """Render the four local outline tools."""
    from mentor.ui.stage_work.workspace import _tab_state

    types = load_paper_types()
    labels = [t("sw5.tab_type"), t("sw5.tab_budget"), t("sw5.tab_editor"), t("sw5.tab_export")]
    _tab_state("sw-outline-tab", labels)
    tabs = st.tabs(labels, key="sw-outline-tab", on_change="rerun")
    with tabs[0]:
        _type_tab(project, cfg, types)
    with tabs[1]:
        _word_budget_tab(project, cfg, types)
    with tabs[2]:
        _editor_tab(project, cfg, types)
    with tabs[3]:
        st.download_button(
            t("sw5.export"), outline_markdown(project), file_name="outline.md", key="sw5-export"
        )
    if st.session_state.pop("sw5-cap", False):
        st.error(t("sw3.cap_error"))
