"""User-triggered open-access reference search and structure template card."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date
from html import escape

import httpx
import streamlit as st

from mentor.config import scholar_keys
from mentor.i18n import t
from mentor.models import Project, ReferenceTemplate
from mentor.scholar.base import usable_url
from mentor.scholar.search import search_all, search_cache_key
from mentor.scholar.structure import structure_for, summarise
from mentor.ui.cards import render_heading


def run_reference_search(query: str, cfg, *, active_key: str = "reference_active_search") -> None:
    """Run or reuse the shared scholarly search and select its cached result."""
    query = query.strip()
    if not query:
        return
    keys = scholar_keys(cfg)
    from_year = date.today().year - cfg.scholar.recent_years
    cache_key = search_cache_key(query, from_year, keys)
    cache = st.session_state.setdefault("reference_search_cache", OrderedDict())
    if cache_key in cache:
        cache.move_to_end(cache_key)
        result = cache[cache_key]
    else:
        result = search_all(query, cfg, keys=keys, today=date.today())
        if not any(status.error for status in result.statuses.values()):
            cache[cache_key] = result
    active_results = st.session_state.setdefault("reference_active_results", {})
    active_results[active_key] = result
    while len(cache) > cfg.scholar.cache_entries:
        cache.popitem(last=False)
    st.session_state[active_key] = cache_key


def active_reference_result(active_key: str = "reference_active_search"):
    """Return the latest result for this surface, including transient failures."""
    return st.session_state.get("reference_active_results", {}).get(active_key) or st.session_state.get(
        "reference_search_cache", {}
    ).get(st.session_state.get(active_key))


def _search_callback(cfg) -> None:
    run_reference_search(st.session_state.get("reference-query", ""), cfg)


def _html_text(value: str) -> str:
    """Escape remote text for HTML and collapse whitespace into one line."""
    return escape(" ".join(str(value).split()))


def _source_env(source, cfg):
    return {
        "CORE": cfg.scholar.core_key_env,
        "OpenAlex": cfg.scholar.openalex_key_env,
        "Semantic Scholar": cfg.scholar.semantic_scholar_key_env,
    }.get(source, "")


def _structure(paper, cfg, client):
    cache = st.session_state.setdefault("reference_structures", {})
    if paper.key in cache:
        return cache[paper.key]
    result = structure_for(paper, cfg, client)
    cache[paper.key] = result
    return result


def _render_status(result, cfg):
    bits = []
    for name, status in result.statuses.items():
        if not status.error:
            bits.append(t("references.status.count", name=name, count=str(status.count)))
        else:
            key = "references.status." + status.error
            fmt = {"name": name}
            if status.error == "needs_key":
                fmt["env_name"] = _source_env(name, cfg)
            bits.append(t(key, **fmt))
    st.html(
        f'<div class="reference-status"><span class="reference-status-heading">'
        f"{_html_text(t('references.status'))}</span><span>{_html_text(' · '.join(bits))}</span></div>"
    )


def _remove_template(project, index):
    project.references.pop(index)


def _translated_moves(value):
    """Translate our move labels while keeping the paragraph numbers unchanged."""
    translated = []
    for move in value.split(" → "):
        label, separator, paragraph = move.partition(" (")
        label = _move_label(label)
        translated.append(label + (separator + paragraph if separator else ""))
    return " → ".join(translated)


def _move_label(label):
    labels = {
        "context": t("references.move.context"),
        "prior work": t("references.move.prior work"),
        "gap": t("references.move.gap"),
        "aim": t("references.move.aim"),
        "contribution": t("references.move.contribution"),
    }
    return labels.get(label, label)


def _role_label(role):
    labels = {
        "introduction": t("references.role.introduction"),
        "background": t("references.role.background"),
        "literature review": t("references.role.literature review"),
        "methods": t("references.role.methods"),
        "results": t("references.role.results"),
        "discussion": t("references.role.discussion"),
        "conclusion": t("references.role.conclusion"),
        "other": t("references.role.other"),
    }
    return labels.get(role, role)


def _translated_methods(value):
    if value.startswith("one section, ≈") and value.endswith(" words"):
        count = value.removeprefix("one section, ≈").removesuffix(" words")
        return t("references.methods.one", count=count)
    return value or "—"


def _translated_contribution(value):
    if value == "not found":
        return t("references.contribution.not_found")
    form = "list" if value.endswith("as a list") else "prose" if value.endswith("in prose") else ""
    location = next(
        (name for name in ("introduction", "discussion", "conclusion") if value.startswith(f"end of {name}")),
        "",
    )
    return t(f"references.contribution.{location}.{form}") if location and form else value


def _render_references_card_body(project: Project, cfg) -> None:
    """Render search, locally analysed structures, and up to three saved templates."""
    with st.container(key="card-references"):
        render_heading("menu_book", t("card.references.title"))
        st.caption(t("references.caption"))
        if project.references:
            st.markdown(f"**{t('references.templates', n=str(len(project.references)))}**")
            for index, reference in enumerate(list(project.references)):
                left, right = st.columns([5, 1])
                with left:
                    title = _html_text(reference.title)
                    title = (
                        f'<a href="{escape(reference.url, quote=True)}" target="_blank" '
                        f'rel="noopener noreferrer">{title}</a>'
                        if usable_url(reference.url)
                        else title
                    )
                    license_stated = reference.license not in {
                        "",
                        t("references.license_unknown"),
                    }
                    license_class = "stated" if license_stated else "unknown"
                    st.html(
                        f'<div class="reference-row reference-saved"><div class="reference-title">'
                        f'{title}</div><span class="reference-license {license_class}">'
                        f"{_html_text(reference.license)}</span></div>"
                    )
                with right:
                    if st.button(
                        t("references.remove"),
                        key=f"reference-template-remove-{index}",
                        use_container_width=True,
                    ):
                        _remove_template(project, index)
                        st.rerun()
        query_default = " ".join(x for x in (project.details.topic, project.details.field) if x.strip())
        st.session_state.setdefault("reference-query", query_default)
        query = st.text_input(t("references.query"), key="reference-query")
        st.button(
            t("references.search"),
            key="reference-search",
            type="primary",
            disabled=not query.strip(),
            on_click=_search_callback,
            args=(cfg,),
        )
        result = active_reference_result()
        if not result:
            return
        _render_status(result, cfg)
        if not result.papers:
            st.info(t("references.no_results"))
            return
        for index, paper in enumerate(result.papers):
            title = _html_text(paper.title)
            title = (
                f'<a href="{escape(paper.link, quote=True)}" target="_blank" '
                f'rel="noopener noreferrer">{title}</a>'
                if usable_url(paper.link)
                else title
            )
            meta = [
                x
                for x in (
                    paper.venue,
                    str(paper.year or ""),
                    t("references.citations", count=str(paper.citations))
                    if paper.citations is not None
                    else "",
                    ", ".join(paper.sources),
                )
                if x
            ]
            license_text = paper.license or t("references.license_unknown")
            pills = [
                f'<span class="reference-license {"stated" if paper.license else "unknown"}">'
                f"{_html_text(license_text)}</span>"
            ]
            if paper.is_preprint:
                pills.append(
                    f'<span class="reference-preprint">{_html_text(t("references.preprint"))}</span>'
                )
            st.html(
                f'<div class="reference-row"><div class="reference-title">{title}</div>'
                f'<div class="reference-meta">{_html_text(" · ".join(meta))}</div>'
                f'<div class="reference-pills">{"".join(pills)}</div></div>'
            )
            col1, col2 = st.columns([1, 1])
            with col1:
                show = st.button(t("references.structure"), key=f"reference-structure-{index}")
            existing = any(
                (ref.doi and ref.doi == paper.doi) or ref.url == paper.link for ref in project.references
            )
            with col2:
                add = st.button(
                    t("references.remove") if existing else t("references.use"),
                    key=f"reference-use-{index}",
                    disabled=(len(project.references) >= 3 and not existing),
                )
            if len(project.references) >= 3 and not existing:
                st.caption(t("references.limit"))
            if show or add:
                with st.spinner(t("references.searching")):
                    with httpx.Client(timeout=cfg.scholar.timeout_seconds, follow_redirects=False) as client:
                        structure = _structure(paper, cfg, client)
                summary = summarise(structure, cfg.context.reference_summary_max_chars)
                if add:
                    if existing:
                        project.references = [
                            r
                            for r in project.references
                            if not ((r.doi and r.doi == paper.doi) or r.url == paper.link)
                        ]
                    elif len(project.references) < 3:
                        project.references.append(
                            ReferenceTemplate(
                                paper.title,
                                paper.link,
                                paper.license or t("references.license_unknown"),
                                ", ".join(paper.sources),
                                summary,
                                paper.doi,
                                paper.year,
                                paper.venue,
                            )
                        )
                    st.rerun()
                if show:
                    sections = "".join(
                        f"<li>{_html_text(str(section['title']))} · "
                        f"{_html_text(t('references.word_count', count=str(section['words'])))} · "
                        f"{_html_text(_role_label(str(section['role'])))}</li>"
                        for section in structure.sections
                    )
                    abstract_note = (
                        f'<p class="reference-breakdown-note">{_html_text(t("references.abstract_only"))}</p>'
                        if structure.level == "abstract"
                        else ""
                    )
                    intro_text = _translated_moves(structure.intro_moves) if structure.intro_moves else "—"
                    st.html(
                        f'<div class="reference-breakdown"><h4>{_html_text(t("references.sections"))}</h4>'
                        f"{abstract_note}<ul>{sections}</ul>"
                        f"<p><strong>{_html_text(t('references.intro'))}:</strong> "
                        f"{_html_text(intro_text)}</p>"
                        f"<p><strong>{_html_text(t('references.methods'))}:</strong> "
                        f"{_html_text(_translated_methods(structure.methods))}</p>"
                        f"<p><strong>{_html_text(t('references.contribution'))}:</strong> "
                        f"{_html_text(_translated_contribution(structure.contribution))}</p></div>"
                    )


@st.fragment
def render_references_card(project: Project, cfg) -> None:
    from mentor.ui.persistence import run_persisted_fragment

    run_persisted_fragment(_render_references_card_body, project, cfg)
