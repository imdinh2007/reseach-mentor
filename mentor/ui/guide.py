"""Static, local-only Guide page with safe text rendering."""
# ruff: noqa: E501

from __future__ import annotations

import html
import re
from collections.abc import Callable

import streamlit as st

from mentor.config import api_key_env_for, load_config
from mentor.guide.content import Guide, Section, load_guide, resolve_topic
from mentor.i18n import LANGUAGES, current_language, stage_title, t
from mentor.stages import stage_by_id
from mentor.textsafe import markdown_escape
from mentor.ui.brand import brand_logo_img

# ---------------------------------------------------------------------------
# Small HTML helpers. Every visible string comes from i18n (or a fixed number)
# and is escaped here, so the mocks are inert pictures of the real interface.
# ---------------------------------------------------------------------------


def _esc(text: str) -> str:
    # Guide copy is plain text; escaping keeps markup in the JSON harmless.
    return html.escape(text).replace("\n", "<br>")


_QUOTED = re.compile(r"“([^“”<>]{1,90})”")


def _rich(text: str) -> str:
    """Escape guide text, then show quoted interface labels as small label chips."""
    return _QUOTED.sub(r'<span class="mentor-guide-ui">\1</span>', _esc(text))


def _x(key: str, **fmt: str) -> str:
    return _esc(t(key, **fmt))


def _m(name: str, **fmt: str) -> str:
    return _x(f"guide.mock.{name}", **fmt)


def _plain(key: str, **fmt: str) -> str:
    """Translate a string that carries inline <code> tags and keep only its text."""
    return _esc(re.sub(r"</?code>", "", t(key, **fmt)))


def _ico(name: str, cls: str = "") -> str:
    return f'<span class="mg-ico {cls}" aria-hidden="true">{html.escape(name)}</span>'


def _btn(label: str, kind: str = "secondary", icon: str = "") -> str:
    return f'<span class="mg-btn {kind}">{_ico(icon) if icon else ""}{label}</span>'


def _chip(label: str, tone: str = "accent") -> str:
    return f'<span class="mg-chip {tone}">{label}</span>'


def _select(text: str, cls: str = "") -> str:
    return f'<span class="mg-select {cls}"><span>{text}</span>{_ico("expand_more")}</span>'


def _field(label: str, body: str) -> str:
    return f'<div class="mg-field"><div class="mg-label">{label}</div>{body}</div>'


def _tabs(labels: list[str], active: int) -> str:
    items = "".join(
        f'<span class="{"on" if index == active else ""}">{label}</span>' for index, label in enumerate(labels)
    )
    return f'<div class="mg-tabs">{items}</div>'


def _seg(labels: list[str], active: int) -> str:
    items = "".join(
        f'<span class="{"on" if index == active else ""}">{label}</span>' for index, label in enumerate(labels)
    )
    return f'<div class="mg-seg">{items}</div>'


def _bar(percent: int, tone: str = "") -> str:
    return f'<span class="mg-bar {tone}"><span style="width:{max(0, min(100, int(percent)))}%"></span></span>'


def _card(body: str, cls: str = "") -> str:
    return f'<div class="mg-card {cls}">{body}</div>'


def _head(icon: str, title: str, pill: str = "") -> str:
    pill_html = f'<span class="mg-pill">{pill}</span>' if pill else ""
    return f'<div class="mg-head"><span class="mg-tile">{_ico(icon)}</span><b>{title}</b>{pill_html}</div>'


def _cost(kind: str) -> str:
    icon = {"free": "computer", "call": "bolt", "chat": "forum"}[kind]
    return f'<span class="mentor-guide-cost {kind}">{_ico(icon)}{_x(COST_KEYS[kind])}</span>'


def _num(n: int) -> str:
    return f'<span class="mg-num">{n}</span>'


COST_KEYS = {
    "free": "guide.cost.free",
    "call": "guide.cost.call",
    "chat": "guide.cost.chat",
}

# ---------------------------------------------------------------------------
# Mock renderers: one small, faithful miniature per mock id.
# ---------------------------------------------------------------------------


def _mock_sidebar_setup() -> str:
    deepseek = t("sidebar.deepseek")
    language = LANGUAGES[current_language()]
    return _card(
        f'<div class="mg-brand">{brand_logo_img(22)}{_x("brand.name")}</div>'
        f'<div class="mg-caption">{_x("sidebar.model")} {_num(2)}</div>'
        f"{_select(_x('sidebar.no_key', model=deepseek))}"
        f'<div class="mg-label">{_x("sidebar.key_label", model=deepseek)} {_num(3)}</div>'
        f'<span class="mg-input"><span class="mg-muted">{_x("sidebar.key_placeholder")}</span>{_ico("visibility")}</span>'
        f'<div class="mg-row">{_btn(_x("sidebar.save_key"))}</div>'
        f'<div class="mg-small">{_x("sidebar.key_help")}</div>'
        f'<div class="mg-label">{_x("language.label")} {_num(1)}</div>'
        f"{_select(html.escape(language), 'focus')}",
        "mg-sidebar",
    )


def _mock_chat_bubbles() -> str:
    return _card(
        _head("forum", _x("card.chat.title"), _x("chat.counter", current="1", limit="15"))
        + f'<div class="mg-bubble me">{_m("student")}<div class="mg-time">{_m("time_1")}</div></div>'
        f'<div class="mg-bubble">{_m("mentor")}<div class="mg-time">{_m("time_2")}</div></div>'
        f'<span class="mg-input wide"><span class="mg-muted">{_x("chat.input")}</span>{_ico("send")}</span>'
    )


def _mock_routine() -> str:
    steps = (
        ("forum", _x("nav.mentor"), _m("routine_chat")),
        ("spellcheck", _x("card.assistant.title"), _x("assistant.check")),
        ("edit_note", _x("nav.gym"), _m("routine_gym")),
    )
    cells = '<span class="mg-arrow">' + _ico("arrow_forward") + "</span>"
    body = cells.join(
        f'<div class="mg-step"><span class="mg-tile">{_ico(icon)}</span><b>{title}</b><span>{text}</span></div>'
        for icon, title, text in steps
    )
    return f'<div class="mg-flow">{body}</div>'


def _mock_workspace_card() -> str:
    stage = stage_by_id("topic_gap")
    return _card(
        _head(stage.icon, _x("workspace.heading", number="1", title=stage_title(stage)))
        + f'<p class="mg-text">{_m("goal")}</p>'
        f'<div class="mg-strong">{_x("workspace.produce")}</div>'
        f'<div class="mg-check done">✓ {_m("produce_auto_done")} <span class="mg-muted">· {_x("workspace.auto_suffix")}</span></div>'
        f'<div class="mg-check">○ {_m("produce_auto_todo")} <span class="mg-muted">· {_x("workspace.auto_suffix")}</span></div>'
        f'<div class="mg-check"><span class="mg-box"></span>{_m("produce_manual")}</div>'
        f'<div class="mg-small">{_x("workspace.done_count", done="1", total="5")}</div>'
        f'<div class="mg-strong">{_x("workspace.starters")}</div>'
        f'<div class="mg-row">{_btn(_m("starter"))}</div>'
        f'<div class="mg-row">{_btn(_x("workspace.mark_done"), "primary")}</div>'
    )


def _mock_workspace_tabs() -> str:
    labels = [_x(f"workspace.topic_tab.{name}") for name in ("topic", "keywords", "finder", "statement", "significance")]
    return _card(
        _tabs(labels, 2)
        + f'<div class="mg-small">{_x("workspace.gap_source")}</div>'
        f'<div class="mg-row">{_btn(_x("workspace.search_papers"), "primary")}'
        f'{_btn(_x("workspace.suggest_angles"))}</div>'
    )


def _mock_source_matrix() -> str:
    head = "".join(f"<th>{label}</th>" for label in (_x("sw3.source"), _m("matrix_method"), _m("matrix_finding"), "✓"))
    rows = "".join(
        f"<tr><td>{_m(f'matrix_source_{i}')}</td><td>{_m(f'matrix_method_{i}')}</td><td>{_m(f'matrix_finding_{i}')}</td>"
        f'<td>{"✓" if i == 1 else "—"}</td></tr>'
        for i in (1, 2)
    )
    return _card(
        _tabs([_x(f"sw3.tab_{name}") for name in ("search", "matrix", "theme", "structure", "prisma")], 1)
        + f'<div class="mg-table-wrap"><table class="mg-table"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
        f'<div class="mg-row">{_btn(_x("sw3.export_csv"))}{_btn(_x("sw3.export_ris"))}</div>'
    )


def _mock_lab_modes() -> str:
    aims = [_x(f"methods.aim.{aim}") for aim in ("describe", "compare", "relate")]
    return _card(
        _tabs([_x("sw4.tab_overview"), _x("sw4.tab_lab")], 1)
        + _field(_x("methods.area"), _seg([_x(f"methods.area.{a}") for a in ("plan", "quant", "qual")], 0))
        + _field(_x("methods.mode"), _seg([_x(f"methods.{m}") for m in ("chooser", "mixed", "planner")], 0))
        + _field(_x("methods.aim"), _seg(aims, 1))
        + f'<div class="mg-row">{_btn(_x("methods.recommend"), "primary")}</div>'
        f'<div class="mg-alert ok">{_x("methods.recommendation", approach=t("methods.approach.quantitative"))}</div>'
    )


def _mock_word_budget() -> str:
    parts = (("introduction", 15), ("methods", 25), ("results", 25), ("discussion", 30), ("conclusion", 5))
    rows = "".join(
        f'<div class="mg-budget"><span>{_x(f"references.role.{role}")}</span>{_bar(share * 3)}'
        f"<b>{share * 60}</b></div>"
        for role, share in parts
    )
    return _card(
        _tabs([_x(f"sw5.tab_{name}") for name in ("type", "budget", "editor", "export")], 1)
        + f'<div class="mg-kv"><span>{_x("sw5.limit")}</span><b>6000</b></div>{rows}'
        f'<div class="mg-row">{_btn(_x("sw5.apply"), "primary")}</div>'
    )


def _mock_section_tracker() -> str:
    rows = (
        (_x("references.role.introduction"), 620, 900, ""),
        (_x("references.role.methods"), 1610, 1500, "over"),
        (_x("references.role.results"), 0, 1500, ""),
    )
    body = "".join(
        f'<div class="mg-track"><b>{name}</b>{_bar(min(100, round(current * 100 / target)), tone)}'
        f'<span>{_x("drafting.progress", current=str(current), target=str(target), percent=str(round(current * 100 / target)))}</span>'
        f'{_chip(_x("drafting.over_budget"), "amber") if tone else ""}</div>'
        for name, current, target, tone in rows
    )
    return _card(_tabs([_x(f"drafting.tab.{name}") for name in ("tracker", "moves", "log")], 0) + body)


def _mock_draft_checks() -> str:
    tiles = (
        ("words", "4210"),
        ("sentences", "186"),
        ("average", "22.6"),
        ("passive", "18.3%"),
        ("long_sentences", "9"),
    )
    body = "".join(
        f'<div class="mg-tile-stat"><span>{_x(f"revision.metric.{key}")}</span><b>{value}</b></div>' for key, value in tiles
    )
    labels = [_x(f"revision.tab.{key}") for key in ("checks", "citations", "reviewer", "log", "responses")]
    return _card(
        _tabs(labels, 0) + f'<div class="mg-stats">{body}</div><div class="mg-small">{_x("revision.heuristic")}</div>'
    )


def _mock_journal_finder() -> str:
    return _card(
        _tabs([_x(f"submission.tab.{key}") for key in ("finder", "fit", "abstract", "title")], 0)
        + f'<div class="mg-ref"><b>{_m("journal")}</b><span class="mg-muted">{_m("journal_meta")}</span>'
        f'<div class="mg-row">{_chip(_x("submission.sjr"), "grey")}{_btn(_x("submission.use_journal"))}</div></div>'
        f'<div class="mg-small">{_x("submission.ranking_note")}</div>'
    )


def _mock_question_compare() -> str:
    return (
        '<div class="mg-compare">'
        f'<div class="mg-q weak"><div class="mg-q-head">{_ico("close")}{_m("weak_label")}</div><p>{_m("weak_q")}</p></div>'
        f'<div class="mg-q strong"><div class="mg-q-head">{_ico("check")}{_m("strong_label")}</div><p>{_m("strong_q")}</p></div>'
        "</div>"
    )


def _mock_memory_notice() -> str:
    return _card(
        _head("forum", _x("card.chat.title"), _x("chat.counter", current="0", limit="15"))
        + f'<div class="mg-toggle"><span class="mg-switch"></span>{_x("chat.show_all")}</div>'
        f'<div class="mg-bubble me">{_m("memory_q")}</div>'
        f'<div class="mg-notice">{_x("notice.context_refreshed")}</div>'
    )


def _mock_retry_banner() -> str:
    return _card(
        f'<div class="mg-bubble me">{_m("student")}</div>'
        f'<div class="mg-alert error">{_ico("error")}{_x("error.rate_limit")}</div>'
        f'<div class="mg-row">{_btn(_x("chat.retry"))}</div>'
        f'<span class="mg-input wide"><span class="mg-muted">{_x("chat.input")}</span>{_ico("send")}</span>'
    )


def _mock_live_underline() -> str:
    return _card(
        _head("edit_note", _x("card.assistant.title"))
        + f'<div class="mg-toggle on"><span class="mg-switch"></span>{_x("live.toggle")}</div>'
        f'<div class="mg-editor">{_m("live_lead")}<span class="mg-sp">{_m("live_spelling")}</span>'
        f'{_m("live_middle")}<span class="mg-gr">{_m("live_grammar")}</span>{_m("live_tail")}</div>'
        f'<div class="mg-small">{_x("live.status.counts", spelling="1", grammar="1")}</div>'
        f'<div class="mg-small">{_x("live.caption", seconds="20")}</div>'
    )


def _mock_live_popover() -> str:
    grammar = (
        f'<div class="mg-pop">{_chip(_x("live.kind.grammar"), "blue")}'
        f'<div><del>{_m("live_grammar")}</del> <b>→ {_m("live_grammar_fix")}</b></div>'
        f'<div class="mg-small">{_m("live_reason")}</div>'
        f'<div class="mg-row">{_btn(_x("live.accept"))}{_btn(_x("live.ignore"))}</div></div>'
    )
    spelling = (
        f'<div class="mg-pop">{_chip(_x("live.kind.spelling"), "red")}'
        f'<div><del>{_m("live_spelling")}</del> <b>→ {_m("live_spelling_fix")}</b></div>'
        f'<div class="mg-row">{_btn(_m("live_spelling_fix"))}{_btn(_x("live.ignore"))}{_btn(_x("live.add_word"))}</div></div>'
    )
    return f'<div class="mg-pops">{grammar}{spelling}</div>'


def _mock_suggestion_card() -> str:
    kinds = "".join(
        _chip(_x(f"assistant.kind.{kind}"), "accent sel") for kind in ("grammar", "tone", "clarity")
    )
    return _card(
        f'<div class="mg-row">{kinds}</div><div class="mg-row">{_btn(_x("assistant.check"), "primary")}</div>'
        f'<div class="mg-sugg">{_chip(_x("assistant.kind.tone"), "accent")}'
        f'<div><del>{_m("sugg_original")}</del> → <b>{_m("sugg_fix")}</b></div>'
        f'<div class="mg-small">{_m("sugg_reason")}</div>'
        f'<div class="mg-row">{_btn(_x("assistant.apply"))}{_btn(_x("assistant.dismiss"))}</div></div>'
        f'<div class="mg-small">{_x("assistant.char_count", n="642", limit="3000")}</div>'
    )


def _mock_draft_parts() -> str:
    return _card(
        _head("upload_file", _x("draft.title"))
        + f'<div class="mg-drop">{_ico("cloud_upload")}{_x("draft.upload")}</div>'
        f'<div class="mg-small">{_x("draft.summary", name="draft.docx", words="5240", parts="3")}</div>'
        f"{_select(_x('draft.part', part='2', total='3', first='14', last='27'))}"
        '<div class="mg-lines"><span></span><span></span><span class="short"></span></div>'
        f'<div class="mg-row">{_btn(_x("draft.feedback"), "primary")}</div>'
        f'<div class="mg-small">{_x("draft.feedback_caption", chars="1,240", every="15")}</div>'
        f'<div class="mg-row">{_btn(_x("draft.to_assistant"))}</div>'
    )


def _mock_strict_review() -> str:
    labels = [_x(f"revision.tab.{key}") for key in ("checks", "citations", "reviewer", "log", "responses")]
    criteria = "".join(_chip(_m(f"criterion_{i}"), "accent") for i in (1, 2, 3))
    return _card(
        _tabs(labels, 2)
        + _field(_x("revision.criteria"), f'<div class="mg-row">{criteria}</div>')
        + f'<div class="mg-row">{_btn(_x("revision.strict_review"), "primary")}</div>'
    )


def _mock_reference_row() -> str:
    return _card(
        _head("menu_book", _x("card.references.title"))
        + f'<div class="mg-ref"><b>{_m("article")}</b>'
        f'<span class="mg-muted">{_m("article_meta")} · {_x("references.citations", count="52")} · OpenAlex, Europe PMC</span>'
        f'<div class="mg-row">{_chip("CC BY", "green")}</div>'
        f'<div class="mg-row">{_btn(_x("references.structure"))}{_btn(_x("references.use"))}</div></div>'
    )


def _mock_structure_view() -> str:
    rows = (("introduction", 820), ("methods", 1450), ("results", 1300), ("discussion", 1600))
    items = "".join(
        f"<li>{_x(f'references.role.{role}')} · {_x('references.word_count', count=str(words))}</li>" for role, words in rows
    )
    moves = " → ".join(_x(f"references.move.{move}") for move in ("context", "prior work", "gap", "aim"))
    return _card(
        f'<div class="mg-strong">{_x("references.sections")}</div><ul class="mg-list">{items}</ul>'
        f'<div class="mg-text"><b>{_x("references.intro")}:</b> {moves}</div>'
    )


def _mock_template_list() -> str:
    rows = (
        (_m("article"), _chip("CC BY", "green")),
        (_m("article_2"), _chip(_x("references.license_unknown"), "grey")),
    )
    body = "".join(
        f'<div class="mg-tpl"><span>{title}</span>{pill}{_btn(_x("references.remove"))}</div>' for title, pill in rows
    )
    return _card(f'<div class="mg-strong">{_x("references.templates", n="2")}</div>{body}')


def _mock_power_result() -> str:
    return _card(
        _field(_x("methods.power_type"), _select(_x("methods.power.independent")))
        + '<div class="mg-grid3">'
        f'{_field(_x("methods.alpha"), "<span class=mg-input>0.05</span>")}'
        f'{_field(_x("methods.power_value"), "<span class=mg-input>0.80</span>")}'
        f'{_field(_x("methods.effect_size"), "<span class=mg-input>0.5</span>")}</div>'
        f'<div class="mg-row">{_btn(_x("methods.calculate"), "primary")}</div>'
        f'<div class="mg-result">{_x("methods.estimated_sample")}: 64 {_x("methods.per_group")} (128 {_x("methods.total")})</div>'
    )


def _mock_data_local() -> str:
    types = (("score_pre", "numeric"), ("group", "categorical"), ("q1_confidence", "likert"))
    rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{_x(f'methods.column_type.{kind}')}</td></tr>" for name, kind in types
    )
    return _card(
        f'<div class="mg-drop">{_ico("table_view")}{_x("methods.upload")}</div>'
        f'<div class="mg-row">{_btn(_x("methods.demo"))}</div>'
        f'<div class="mg-small">{_x("methods.demo_note")}</div>'
        f'<div class="mg-strong">{_x("methods.column_types")}</div>'
        f'<div class="mg-table-wrap"><table class="mg-table"><thead><tr><th>{_x("methods.column_name")}</th>'
        f'<th>{_x("methods.column_type")}</th></tr></thead><tbody>{rows}</tbody></table></div>'
        f'<div class="mg-row">{_btn(_x("methods.run"), "primary")}</div>'
    )


def _mock_survey_lint() -> str:
    return _card(
        _field(
            _x("methods.items"),
            f'<div class="mg-editor small">{_m("survey_item_1")}<br>{_m("survey_item_2")}</div>',
        )
        + f'<div class="mg-alert warn">{_chip(_x("methods.review_kind.double_barrelled"), "amber")} {_x("methods.lint.double_barrelled")}</div>'
    )


def _mock_coding_segment() -> str:
    return _card(
        f'<div class="mg-row">{_chip(_m("transcript_name"), "grey")}{_chip(_x("methods.transcript_status.checked"), "green")}</div>'
        f'<div class="mg-quote">{_m("transcript_lead")}<mark>{_m("transcript_coded")}</mark>{_m("transcript_tail")}</div>'
        f'<div class="mg-row">{_chip(_m("code_1"), "accent")}{_chip(_m("code_2"), "blue")}</div>'
        f'<div class="mg-alert local">{_ico("lock")}{_x("methods.transcript_privacy")}</div>'
    )


def _mock_planner_list() -> str:
    items = (("done", "planner_item_1"), ("done", "planner_item_2"), ("", "planner_item_3"))
    body = "".join(
        f'<div class="mg-check {state}">{"✓" if state else "○"} {_m(key)}</div>' for state, key in items
    )
    return _card(
        f'<div class="mg-kv"><span>{_x("methods.planner_progress", done="3", total="8")}</span></div>{_bar(38)}{body}'
        f'<div class="mg-row">{_btn(_x("methods.open_tool"))}{_btn(_x("methods.outline_download"))}</div>'
    )


def _mock_gym_card() -> str:
    return _card(
        _seg([_x("gym.drill"), _x("gym.cards"), _x("gym.gapfill")], 0)
        + f'<div class="mg-prompt">{_m("drill_sentence")}</div>'
        f'<div class="mg-label">{_x("gym.paraphrase")}</div>'
        f'<div class="mg-editor small">{_m("drill_answer")}</div>'
        f'<div class="mg-row">{_btn(_x("gym.submit"), "primary")}{_btn(_x("gym.new_sentence"))}'
        f'{_chip(_x("gym.score", score="84", band=t("gym.band.good")), "green")}</div>'
    )


def _mock_word_card() -> str:
    ratings = "".join(_btn(_x(f"gym.{rating}")) for rating in ("again", "hard", "good", "easy"))
    return _card(
        _head("style", _x("gym.cards"), _x("gym.upgrades"))
        + f'<div class="mg-word">{_m("card_word")}</div>'
        f'<div class="mg-strong">{_m("card_answer")}</div>'
        f'<div class="mg-small">{_m("card_example")}</div><div class="mg-row">{ratings}</div>'
    )


def _mock_gap_quiz() -> str:
    options = "".join(
        f'<div class="mg-radio {"on" if i == 1 else ""}"><span></span>{_m(f"gap_option_{i}")}</div>' for i in (1, 2, 3)
    )
    return _card(
        f'<div class="mg-label">{_x("gym.gapfill")}</div><p class="mg-text">{_m("gap_sentence")}</p>{options}'
        f'<div class="mg-row">{_btn(_x("gym.submit"), "primary")}</div>'
    )


def _mock_weak_words() -> str:
    rows = "".join(
        f'<div class="mg-weak"><span><b>{_m(f"weak_word_{i}")}</b> → {_m(f"weak_fix_{i}")}</span>'
        f'<div class="mg-row">{_btn(_x("gym.know"))}{_btn(_x("gym.learning"))}{_btn(_x("gym.remove"))}</div></div>'
        for i in (1, 2)
    )
    return _card(_head("lightbulb", _x("gym.weak")) + rows)


def _mock_daily_mix() -> str:
    plan = (("cards", "done"), ("cards", "done"), ("weak", "done"), ("gapfill", "done"), ("phrases", ""),
            ("gapfill", ""), ("phrases", ""), ("gapfill", ""), ("phrases", ""), ("drill", ""))
    dots = "".join(f'<span class="mg-dot {state}" title="">{_x("gym." + mode)}</span>' for mode, state in plan)
    return _card(
        f'<div class="mg-small">{_x("gym.streak", unit=t("progress.days", days="3"))}</div>'
        f'<div class="mg-kv"><span>{_x("gym.daily_progress", done="4", total="10")}</span></div>{_bar(40)}'
        f'<div class="mg-dots">{dots}</div>'
    )


def _mock_progress_tiles() -> str:
    tiles = (
        ("progress.attempts", "24"),
        ("progress.average", "78"),
        ("progress.streak", t("progress.days", days="3")),
        ("progress.time", "41"),
        ("progress.mastered", "6"),
    )
    body = "".join(
        f'<div class="mg-tile-stat"><span>{_x(label)}</span><b>{html.escape(value)}</b></div>' for label, value in tiles
    )
    return f'<div class="mg-stats">{body}</div>'


def _mock_focus_chips() -> str:
    chips = "".join(_btn(_x(f"gym.skill.{skill}")) for skill in ("hedging", "overclaiming", "nominalisation"))
    return _card(
        _head("center_focus_strong", _x("progress.focus"))
        + f'<div class="mg-row">{chips}</div><div class="mg-row">{_btn(_x("progress.download"), icon="download")}</div>'
    )


def _mock_cost_badges() -> str:
    rows = (
        ("free", _x("methods.calculate")),
        ("call", _x("assistant.check")),
        ("chat", _x("chat.input")),
    )
    body = "".join(f'<div class="mg-costrow">{_cost(kind)}<span class="mg-muted">{example}</span></div>' for kind, example in rows)
    return f'<div class="mg-costs">{body}</div>'


def _mock_cache_hit() -> str:
    return _card(
        f'<div class="mg-costrow"><span>{_btn(_x("assistant.check"), "primary")}</span>{_cost("call")}</div>'
        f'<div class="mg-costrow"><span class="mg-muted">{_m("cache_again")}</span>{_chip(_m("cache_reused"), "green")}</div>'
    )


def _mock_privacy_split() -> str:
    sent = "".join(f"<li>{_m(f'sent_{i}')}</li>" for i in (1, 2, 3))
    local = "".join(f"<li>{_m(f'local_{i}')}</li>" for i in (1, 2, 3))
    return (
        '<div class="mg-split">'
        f'<div class="mg-side sent"><div class="mg-q-head">{_ico("cloud_upload")}{_m("sent")}</div><ul>{sent}</ul></div>'
        f'<div class="mg-side local"><div class="mg-q-head">{_ico("lock")}{_m("local")}</div><ul>{local}</ul></div>'
        "</div>"
    )


def _mock_session_storage() -> str:
    session = "".join(f"<li>{_m(f'session_{i}')}</li>" for i in (1, 2, 3))
    disk = "".join(f"<li>{_m(f'disk_{i}')}</li>" for i in (1, 2))
    return (
        '<div class="mg-split">'
        f'<div class="mg-side"><div class="mg-q-head">{_ico("tab")}{_m("session")}</div><ul>{session}</ul></div>'
        f'<div class="mg-side"><div class="mg-q-head">{_ico("hard_drive")}{_m("disk")}</div><ul>{disk}</ul></div>'
        "</div>"
    )


def _mock_projects_menu() -> str:
    return _card(
        f'<div class="mg-q-head">{_ico("folder_open")}{_x("projects.menu")}</div>'
        f'<div class="mg-row"><b>{_x("projects.yours")}</b><span>{_x("projects.open_now")}</span></div>'
        f'<div class="mg-row"><b>{_x("projects.new")}</b><span>{_btn(_x("projects.create"), "primary")}</span></div>'
        f'<div class="mg-row"><span>{_x("projects.download_md")}</span><span>{_x("projects.download_json")}</span></div>'
        f'<div class="mg-row"><span>{_x("projects.import")}</span><span>{_x("projects.delete")}</span></div>'
    )


def _mock_integrity() -> str:
    return _card(
        f'<div class="mg-notice left">{_x("chat.empty")}</div>'
        f'<div class="mg-check"><span class="mg-box"></span>{_x("sw3.checked")}</div>'
        f'<div class="mg-kv"><span>{_m("ai_disclosure")}</span>{_select(_x("submission.status.todo"))}</div>'
    )


def _mentor_key_env() -> str:
    """Name the default model's key variable from the config, as the real chat card does."""
    cfg = st.session_state.get("_app_config") or load_config()
    return api_key_env_for(cfg, cfg.llm.provider)


def _mock_key_box() -> str:
    return _card(
        _field(_x("sidebar.model_label"), _select(_x("sidebar.no_key", model=t("sidebar.deepseek"))))
        + f'<div class="mg-notice left">{_plain("chat.key_missing", env_name=_mentor_key_env())}</div>'
        f'<span class="mg-input wide disabled"><span class="mg-muted">{_x("chat.input")}</span>{_ico("send")}</span>'
        f'<div class="mg-small">{_x("live.status.spelling_only")}</div>'
    )


def _mock_error_states() -> str:
    return _card(
        f'<div class="mg-alert error">{_ico("error")}{_x("assistant.error.parse")}</div>'
        f'<div class="mg-small">{_x("live.status.paused", error=t("error.timeout"))}</div>'
        f'<div class="mg-alert error">{_ico("error")}{_x("workspace.suggest_error")}</div>'
    )


def _mock_browser_support() -> str:
    chips = "".join(_chip(name, "grey") for name in ("Chrome 105+", "Safari 17.2+", "Firefox 140+"))
    return _card(
        f'<div class="mg-row">{chips}</div>'
        f'<div class="mg-editor small">{_m("live_lead")}{_m("live_spelling")}{_m("live_middle")}{_m("live_grammar")}{_m("live_tail")}</div>'
        f'<div class="mg-small">{_x("live.status.counts", spelling="1", grammar="1")}</div>'
    )


def _mock_upload_errors() -> str:
    return _card(
        f'<div class="mg-alert error">{_ico("error")}{_x("upload.error.no_text")}</div>'
        f'<div class="mg-alert error">{_ico("error")}{_x("upload.error.too_large", limit_mb="10")}</div>'
        f'<div class="mg-alert warn">{_ico("warning")}{_x("draft.page_limited", pages="80")}</div>'
    )


def _mock_source_status() -> str:
    bits = " · ".join(
        (
            _x("references.status.count", name="OpenAlex", count="10"),
            _x("references.status.needs_key", name="CORE", env_name="CORE_API_KEY"),
            _x("references.status.count", name="DOAJ", count="4"),
            _x("references.status.rate_limited", name="Semantic Scholar"),
            _x("references.status.count", name="arXiv", count="2"),
            _x("references.status.count", name="Europe PMC", count="7"),
        )
    )
    return _card(f'<div class="mg-text"><b>{_x("references.status")}</b> {bits}</div>')


_MOCKS: dict[str, Callable[[], str]] = {
    "sidebar-setup": _mock_sidebar_setup,
    "chat-bubbles": _mock_chat_bubbles,
    "routine": _mock_routine,
    "workspace-card": _mock_workspace_card,
    "workspace-tabs": _mock_workspace_tabs,
    "source-matrix": _mock_source_matrix,
    "lab-modes": _mock_lab_modes,
    "word-budget": _mock_word_budget,
    "section-tracker": _mock_section_tracker,
    "draft-checks": _mock_draft_checks,
    "journal-finder": _mock_journal_finder,
    "question-compare": _mock_question_compare,
    "memory-notice": _mock_memory_notice,
    "retry-banner": _mock_retry_banner,
    "live-underline": _mock_live_underline,
    "live-popover": _mock_live_popover,
    "suggestion-card": _mock_suggestion_card,
    "draft-parts": _mock_draft_parts,
    "strict-review": _mock_strict_review,
    "reference-row": _mock_reference_row,
    "structure-view": _mock_structure_view,
    "template-list": _mock_template_list,
    "power-result": _mock_power_result,
    "data-local": _mock_data_local,
    "survey-lint": _mock_survey_lint,
    "coding-segment": _mock_coding_segment,
    "planner-list": _mock_planner_list,
    "gym-card": _mock_gym_card,
    "word-card": _mock_word_card,
    "gap-quiz": _mock_gap_quiz,
    "weak-words": _mock_weak_words,
    "daily-mix": _mock_daily_mix,
    "progress-tiles": _mock_progress_tiles,
    "focus-chips": _mock_focus_chips,
    "cost-badges": _mock_cost_badges,
    "cache-hit": _mock_cache_hit,
    "privacy-split": _mock_privacy_split,
    "session-storage": _mock_session_storage,
    "projects-menu": _mock_projects_menu,
    "integrity": _mock_integrity,
    "key-box": _mock_key_box,
    "error-states": _mock_error_states,
    "browser-support": _mock_browser_support,
    "upload-errors": _mock_upload_errors,
    "source-status": _mock_source_status,
}


def _wrap(render: Callable[[], str]) -> Callable[[], str]:
    return lambda: f'<div class="mentor-guide-stage">{render()}</div>'


MOCK_RENDERERS: dict[str, Callable[[], str]] = {key: _wrap(render) for key, render in _MOCKS.items()}

# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------


def _select_topic(topic_id: str) -> None:
    st.query_params["topic"] = topic_id
    st.session_state["guide-topic-select"] = topic_id


def _try_target(target: dict) -> None:
    # Set the destination page's widget state before switching to it.
    if target["page"] == "mentor":
        if target.get("stage"):
            st.session_state.project.current_stage_id = target["stage"]
        if target.get("mode"):
            from mentor.ui.methods import go_to_mode

            go_to_mode(target["mode"])
            st.session_state["sw-methodology-tab"] = t("sw4.tab_lab")
        page = "mentor"
    elif target["page"] == "gym":
        if target.get("mode"):
            st.session_state["gym-mode"] = target["mode"]
        page = "gym"
    else:
        page = "progress"
    st.switch_page(f"mentor/pages/{page}.py")


def _steps_and_notes(section: Section, lang: str) -> str:
    lines = "".join(
        f'<li><span class="n">{i}</span><span class="l">{_rich(line)}</span></li>'
        for i, line in enumerate(section.steps[lang], 1)
    )
    notes = "".join(f"<li>{_rich(note)}</li>" for note in section.notes[lang])
    return (
        '<div class="mentor-guide-cols">'
        f'<div class="mentor-guide-panel steps"><div class="mentor-guide-panel-head">{_ico("format_list_numbered")}{_x("guide.steps")}</div>'
        f'<ol class="mentor-guide-code">{lines}</ol></div>'
        f'<div class="mentor-guide-panel notes"><div class="mentor-guide-panel-head">{_ico("sticky_note_2")}{_x("guide.notes")}</div>'
        f'<ul class="mentor-guide-notes">{notes}</ul><div class="mentor-guide-cost-row">{_cost(section.cost)}</div></div>'
        "</div>"
    )


def _section(section: Section, lang: str) -> None:
    # One keyed block per section: title (the anchor target) → example + Try it → steps / notes.
    with st.container(key=f"guide-section-{section.id}"):
        st.html(
            f'<div id="guide-{html.escape(section.id)}" class="mentor-guide-section-title">'
            f"{_esc(section.title[lang])}</div>"
            f'<div class="mentor-guide-label">{_ico("visibility")}{_x("guide.example")}</div>'
            f"{MOCK_RENDERERS[section.example]()}"
        )
        if section.try_target:
            st.button(
                t("guide.try"),
                key=f"guide-try-{section.id}",
                icon=":material/arrow_forward:",
                on_click=_try_target,
                args=(section.try_target,),
            )
        st.html(_steps_and_notes(section, lang))


def render_guide_page() -> None:
    guide: Guide = load_guide()
    st.session_state["guide_hint_hidden"] = True
    lang = st.session_state.get("ui_language", "en")
    requested = st.query_params.get("topic")
    topic_id = resolve_topic(requested, guide)
    if requested != topic_id:
        st.query_params["topic"] = topic_id
    # Keep the compact picker aligned with links, reloads and language changes.
    if st.session_state.get("guide-topic-select") != topic_id:
        st.session_state["guide-topic-select"] = topic_id
    topic = next(item for item in guide.topics if item.id == topic_id)
    st.html(
        f'<div class="mentor-page-header"><h1>{_x("nav.guide")}</h1><div class="mentor-subline">{_x("guide.subtitle")}</div></div>'
    )
    nav_col, content_col = st.columns([1, 3], gap="large")
    with nav_col:
        with st.container(key="card-guide-topics"):
            for item in guide.topics:
                st.button(
                    markdown_escape(item.title[lang]),
                    icon=f":material/{item.icon}:",
                    key=f"guide-topic-{item.id}",
                    type="primary" if item.id == topic_id else "secondary",
                    on_click=_select_topic,
                    args=(item.id,),
                    width="stretch",
                )
    with content_col:
        st.selectbox(
            t("guide.topic"),
            [item.id for item in guide.topics],
            format_func=lambda value: next(item.title[lang] for item in guide.topics if item.id == value),
            key="guide-topic-select",
            on_change=lambda: _select_topic(st.session_state["guide-topic-select"]),
            label_visibility="collapsed",
        )
        links = "".join(
            f'<a href="#guide-{html.escape(section.id)}">{_esc(section.title[lang])}</a>' for section in topic.sections
        )
        st.html(
            f'<div class="mentor-guide-topic"><div class="mentor-guide-topic-title">'
            f'<span class="mentor-guide-topic-icon">{_ico(topic.icon)}</span>{_esc(topic.title[lang])}</div>'
            f'<p class="mentor-guide-lead">{_esc(topic.lead[lang])}</p>'
            f'<nav class="mentor-guide-links" aria-label="{_x("guide.on_this_page")}">'
            f'<span class="mentor-guide-links-label">{_x("guide.on_this_page")}</span>{links}</nav></div>'
        )
        for section in topic.sections:
            _section(section, lang)
