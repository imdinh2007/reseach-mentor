"""Student-facing stage 2 question builder and local review tools."""

from __future__ import annotations

from collections import OrderedDict
from uuid import uuid4

import streamlit as st

from mentor.config import has_api_key
from mentor.i18n import level_label, t
from mentor.llm.client import LLMError
from mentor.stages_work.content import load_rq_examples
from mentor.stages_work.questions import (
    build_candidates,
    build_hypotheses,
    check_question,
    question_check_slots,
)
from mentor.stages_work.suggest import SuggestError, suggest_questions
from mentor.ui.llm_session import get_session_client

TYPES = ("descriptive", "comparative", "relational", "causal_effect", "experience", "process", "evaluation")
FINER = ("feasible", "interesting", "novel", "ethical", "relevant")


def _data(project):
    return project.stage_work.setdefault("research_questions", {})


def _save(project, field, key):
    _data(project)[field] = st.session_state.get(key, "")


def _save_slot(project, field, key):
    _data(project).setdefault("slots", {})[field] = st.session_state.get(key, "")


def _save_finder_type(project):
    data = _data(project)
    kind = st.session_state["sw-rq-type"]
    data["question_type"] = kind
    available = {
        "descriptive": {"peo", "pico", "pcc"},
        "comparative": {"pico", "peo"},
        "relational": {"peo", "pico"},
        "causal_effect": {"pico"},
        "experience": {"spider", "peo"},
        "process": {"spider", "pcc"},
        "evaluation": {"pico", "peo"},
    }[kind]
    if data.get("framework") not in available:
        default = {
            "descriptive": "peo",
            "comparative": "pico",
            "relational": "peo",
            "causal_effect": "pico",
            "experience": "spider",
            "process": "spider",
            "evaluation": "pico",
        }[kind]
        data["framework"] = default
        st.session_state["sw-rq-framework"] = default


def _save_finder_framework(project):
    _data(project)["framework"] = st.session_state["sw-rq-framework"]


def _save_main_type(project):
    _data(project)["main_rq_type"] = st.session_state["sw-rq-main-type"]


def _choose_main(project, question, kind, cfg, action):
    data = _data(project)
    if len(question) > cfg.stages.question_chars:
        st.session_state[f"sw-{action}-main-too-long"] = True
        return
    data["main_rq"], data["main_rq_type"] = question, kind
    st.session_state["sw-research_questions-main_rq"] = question
    st.session_state["sw-rq-main-type"] = kind


def _add_sub(project, cfg, question, action):
    subs = _data(project).setdefault("sub_rqs", [])
    if len(question) > cfg.stages.question_chars:
        st.session_state[f"sw-{action}-sub-too-long"] = True
        return
    if len(subs) < cfg.stages.max_sub_questions:
        subs.append({"id": uuid4().hex, "text": question})


def _add_empty_sub(project):
    _data(project).setdefault("sub_rqs", []).append({"id": uuid4().hex, "text": ""})


def _save_sub(project, ident, key):
    sub = next((row for row in _data(project).get("sub_rqs", []) if row.get("id") == ident), None)
    if sub is not None:
        sub["text"] = st.session_state.get(key, "")


def _remove_sub(project, ident):
    data = _data(project)
    data["sub_rqs"] = [row for row in data.get("sub_rqs", []) if row.get("id") != ident]


def _build_hypotheses(project, cfg, kind):
    data = _data(project)
    inputs = data.setdefault("hypothesis_inputs", {})
    h1, h0 = build_hypotheses(
        kind,
        *(inputs.get(name, "") for name in ("group", "comparison", "outcome", "population", "direction")),
    )
    if max(len(h1), len(h0)) > cfg.stages.question_chars * 2:
        st.session_state["sw-hyp-too-long"] = True
        return
    data["hypotheses"] = {"h1": h1, "h0": h0}
    st.session_state["sw-hyp-h1"], st.session_state["sw-hyp-h0"] = h1, h0


def _input(project, field, label, cfg, *, area=False):
    key = f"sw-research_questions-{field}"
    st.session_state.setdefault(key, _data(project).get(field, ""))
    (st.text_area if area else st.text_input)(
        label, key=key, max_chars=cfg.stages.question_chars, on_change=_save, args=(project, field, key)
    )


def _finder(project, cfg):
    data = _data(project)
    st.session_state.setdefault("sw-rq-type", data.get("question_type", TYPES[0]))
    kind = st.selectbox(
        t("workspace.question_type"),
        TYPES,
        format_func=lambda x: t(f"workspace.rq_type.{x}"),
        key="sw-rq-type",
        on_change=_save_finder_type,
        args=(project,),
    )
    frameworks = {
        "descriptive": ["peo", "pico", "pcc"],
        "comparative": ["pico", "peo"],
        "relational": ["peo", "pico"],
        "causal_effect": ["pico"],
        "experience": ["spider", "peo"],
        "process": ["spider", "pcc"],
        "evaluation": ["pico", "peo"],
    }[kind]
    default = {
        "descriptive": "peo",
        "comparative": "pico",
        "relational": "peo",
        "causal_effect": "pico",
        "experience": "spider",
        "process": "spider",
        "evaluation": "pico",
    }[kind]
    saved_framework = data.get("framework", default)
    st.session_state.setdefault("sw-rq-framework", saved_framework)
    current_framework = st.session_state.get("sw-rq-framework", saved_framework)
    if current_framework not in frameworks:
        st.session_state["sw-rq-framework"] = default
        data["framework"] = default
    framework = st.selectbox(
        t("workspace.framework"),
        frameworks,
        format_func=lambda x: x.upper(),
        key="sw-rq-framework",
        on_change=_save_finder_framework,
        args=(project,),
    )
    slots = {}
    use_names = {
        "pico": ("population", "intervention", "comparison", "outcome", "time"),
        "peo": ("population", "exposure", "outcome"),
        "spider": ("sample", "phenomenon", "design", "evaluation", "research_type"),
        "pcc": ("population", "concept", "context"),
    }[framework]
    for field in use_names:
        key = f"sw-rq-slot-{field}"
        st.session_state.setdefault(key, data.get("slots", {}).get(field, ""))
        slots[field] = st.text_input(
            t(f"workspace.slot.{field}"),
            key=key,
            max_chars=cfg.stages.slot_chars,
            on_change=_save_slot,
            args=(project, field, key),
        )
    candidates = build_candidates(kind, framework, slots)
    for index, question in enumerate(candidates):
        st.text(question)
        issues = check_question(question, question_check_slots(framework, slots))
        if issues:
            st.caption(" · ".join(f"{t(issue.message_key)} — {t(issue.hint_key)}" for issue in issues))
        left, right = st.columns(2)
        left.button(
            t("workspace.use_main"),
            key=f"sw-candidate-main-{index}",
            on_click=_choose_main,
            args=(project, question, kind, cfg, "finder"),
        )
        right.button(
            t("workspace.add_sub"),
            key=f"sw-candidate-sub-{index}",
            on_click=_add_sub,
            args=(project, cfg, question, "finder"),
            disabled=len(data.get("sub_rqs", [])) >= cfg.stages.max_sub_questions,
        )
    if st.session_state.pop("sw-finder-main-too-long", False):
        st.error(t("workspace.generated_too_long"))
    if st.session_state.pop("sw-finder-sub-too-long", False):
        st.error(t("workspace.generated_too_long"))


def _examples():
    examples = load_rq_examples()
    kinds = ["all", *TYPES]
    kind = st.selectbox(
        t("workspace.filter_type"),
        kinds,
        format_func=lambda x: t(f"workspace.rq_type.{x}") if x != "all" else t("workspace.all_types"),
        key="sw-example-type",
    )
    fields = ["all", *dict.fromkeys(item["field"] for item in examples)]
    field = st.selectbox(
        t("workspace.filter_field"),
        fields,
        format_func=lambda x: t(f"workspace.field.{x}") if x != "all" else t("workspace.all_fields"),
        key="sw-example-field",
    )
    for item in examples:
        if kind != "all" and item["type"] != kind or field != "all" and item["field"] != field:
            continue
        with st.expander(item["question"]):
            if st.session_state.get("ui_language") == "vi":
                st.caption(item["question_vi"])
            st.caption(t(f"workspace.rq_type.{item['type']}") + " · " + t(f"workspace.field.{item['field']}"))
            st.write(item["why_vi"] if st.session_state.get("ui_language") == "vi" else item["why"])


def _checker(project, cfg):
    data = _data(project)
    _input(project, "main_rq", t("workspace.main_rq"), cfg, area=True)
    st.session_state.setdefault("sw-rq-main-type", data.get("main_rq_type", TYPES[0]))
    kind = st.selectbox(
        t("workspace.question_type"),
        TYPES,
        format_func=lambda x: t(f"workspace.rq_type.{x}"),
        key="sw-rq-main-type",
        on_change=_save_main_type,
        args=(project,),
    )
    aim = {
        "descriptive": "describe",
        "comparative": "compare",
        "relational": "relate",
        "causal_effect": "compare",
        "experience": "experiences",
        "process": "process_case",
        "evaluation": "compare",
    }[kind]
    if data.get("main_rq") and "aim" not in project.methods.chooser_answers:
        project.methods.chooser_answers["aim"] = aim
        st.session_state["method-aim"] = aim
    if data.get("main_rq") and kind == "causal_effect" and "intervene" not in project.methods.chooser_answers:
        project.methods.chooser_answers["intervene"] = "yes"
        st.session_state["method-intervene"] = "yes"
    if data.get("main_rq", "").strip():
        slots = question_check_slots(data.get("framework"), data.get("slots", {}))
        for issue in check_question(data.get("main_rq", ""), slots):
            st.warning(f"{t(issue.message_key)} — {t(issue.hint_key)}")
    for key in FINER:
        widget_key = f"sw-finer-{key}"
        st.session_state.setdefault(widget_key, bool(data.setdefault("finer", {}).get(key, False)))
        st.checkbox(
            t(f"workspace.finer.{key}"),
            key=widget_key,
            on_change=_save_finer,
            args=(project, key, widget_key),
        )


def _hypothesis_form(project, cfg):
    data = _data(project)
    kind = data.get("main_rq_type", "descriptive")
    if kind not in {"comparative", "relational", "causal_effect"}:
        st.caption(t("workspace.hypotheses_not_needed"))
        return
    inputs = data.setdefault("hypothesis_inputs", {})
    for field, label in (
        ("group", "workspace.hyp_group_causal" if kind == "causal_effect" else "workspace.hyp_group"),
        ("comparison", "workspace.hyp_comparison"),
        ("outcome", "workspace.hyp_outcome"),
        ("population", "workspace.hyp_population"),
    ):
        key = f"sw-hyp-{field}"
        fallback = inputs.get(field) or data.get("slots", {}).get(
            "intervention" if field == "group" else field, ""
        )
        if field == "group" and kind == "relational":
            fallback = inputs.get(field) or data.get("slots", {}).get("exposure", "")
        st.session_state.setdefault(key, fallback)
        if not inputs.get(field):
            visible_value = st.session_state.get(key, "")
            if visible_value or fallback:
                inputs[field] = visible_value or fallback
                st.session_state[key] = visible_value or fallback
        st.text_input(
            t(label),
            key=key,
            max_chars=cfg.stages.slot_chars,
            on_change=_save_hyp_input,
            args=(project, field, key),
        )
    group, comparison, outcome, population = (
        inputs.get(name, "") for name in ("group", "comparison", "outcome", "population")
    )
    directions = (
        ["positive", "negative", "non_directional"]
        if kind == "relational"
        else ["higher", "lower", "non_directional"]
    )
    st.session_state.setdefault("sw-hyp-direction", inputs.get("direction", directions[0]))
    if st.session_state["sw-hyp-direction"] not in directions:
        st.session_state["sw-hyp-direction"] = directions[0]
    direction = st.selectbox(
        t("workspace.direction"),
        directions,
        format_func=lambda value: t(f"workspace.direction.{value}"),
        key="sw-hyp-direction",
        on_change=_save_hyp_direction,
        args=(project,),
    )
    inputs["direction"] = direction
    st.button(
        t("workspace.build_hypotheses"),
        key="sw-build-hypotheses-tab",
        on_click=_build_hypotheses,
        args=(project, cfg, kind),
    )
    if st.session_state.pop("sw-hyp-too-long", False):
        st.error(t("workspace.generated_too_long"))
    hypotheses = data.setdefault("hypotheses", {})
    for field in ("h1", "h0"):
        key = f"sw-hyp-{field}"
        st.session_state.setdefault(key, hypotheses.get(field, ""))
        st.text_area(
            t(f"workspace.{field}"),
            key=key,
            max_chars=cfg.stages.question_chars * 2,
            on_change=_save_hypothesis,
            args=(project, field, key),
        )


def _save_hyp_input(project, field, key):
    _data(project).setdefault("hypothesis_inputs", {})[field] = st.session_state.get(key, "")


def _save_finer(project, field, key):
    _data(project).setdefault("finer", {})[field] = bool(st.session_state.get(key, False))


def _save_hyp_direction(project):
    _data(project).setdefault("hypothesis_inputs", {})["direction"] = st.session_state["sw-hyp-direction"]


def _save_hypothesis(project, field, key):
    _data(project).setdefault("hypotheses", {})[field] = st.session_state.get(key, "")


def _my_questions(project, cfg):
    data = _data(project)
    topic = project.stage_work.get("topic_gap", {}).get("focused_topic", "")
    gap = project.stage_work.get("topic_gap", {}).get("gap_statement", "")
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    missing = "topic" if not topic else "gap" if not gap else ""
    if not has_api_key(cfg, provider):
        st.caption(t("workspace.suggest_needs_key"))
    elif missing:
        st.caption(t("workspace.suggest_needs_input", field=t(f"workspace.suggest_field.{missing}")))
    if st.button(
        t("workspace.suggest_questions"),
        key="sw-suggest-questions",
        disabled=not has_api_key(cfg, provider) or bool(missing),
    ):
        try:
            rows = suggest_questions(
                get_session_client(cfg),
                topic=topic,
                gap=gap,
                level=level_label(project.details.level) if project.details.level else "",
                language=st.session_state.get("ui_language", "en"),
                cfg=cfg,
                cache=st.session_state.setdefault("stage_suggest_cache", OrderedDict()),
            )
            st.session_state["sw-rq-suggestions"] = rows
        except LLMError as error:
            st.error(t(error.message_key, **error.params))
        except SuggestError:
            st.error(t("workspace.suggest_error"))
    for index, suggestion in enumerate(st.session_state.get("sw-rq-suggestions", [])):
        st.text(suggestion["question"])
        suggestion_slots = question_check_slots(data.get("framework"), data.get("slots", {}))
        issues = check_question(suggestion["question"], suggestion_slots)
        if issues:
            st.caption(
                t("workspace.suggestion_check_failed")
                + " · "
                + " · ".join(f"{t(issue.message_key)} — {t(issue.hint_key)}" for issue in issues)
            )
        left, right = st.columns(2)
        left.button(
            t("workspace.use_main"),
            key=f"sw-rq-suggest-main-{index}",
            on_click=_choose_main,
            args=(project, suggestion["question"], suggestion["type"], cfg, "mine"),
        )
        right.button(
            t("workspace.add_sub"),
            key=f"sw-rq-suggest-sub-{index}",
            on_click=_add_sub,
            args=(project, cfg, suggestion["question"], "mine"),
            disabled=len(data.get("sub_rqs", [])) >= cfg.stages.max_sub_questions,
        )
    if st.session_state.pop("sw-mine-main-too-long", False):
        st.error(t("workspace.generated_too_long"))
    if st.session_state.pop("sw-mine-sub-too-long", False):
        st.error(t("workspace.generated_too_long"))
    subs = data.setdefault("sub_rqs", [])
    for sub in subs:
        ident = sub["id"]
        key = f"sw-sub-{ident}"
        st.session_state.setdefault(key, sub.get("text", ""))
        st.text_input(
            t("workspace.sub_question"),
            key=key,
            max_chars=cfg.stages.question_chars,
            on_change=_save_sub,
            args=(project, ident, key),
        )
        if sub.get("text", "").strip():
            for issue in check_question(
                sub["text"], question_check_slots(data.get("framework"), data.get("slots", {}))
            ):
                st.warning(f"{t(issue.message_key)} — {t(issue.hint_key)}")
        st.button(
            t("workspace.remove_sub_question"),
            key=f"sw-remove-sub-{ident}",
            on_click=_remove_sub,
            args=(project, ident),
        )
    if len(subs) < cfg.stages.max_sub_questions:
        st.button(t("workspace.add_sub_question"), key="sw-add-sub", on_click=_add_empty_sub, args=(project,))
    st.markdown(f"**{t('workspace.alignment')}**")
    gap = project.stage_work.get("topic_gap", {}).get("gap_statement", "")
    st.text(gap or t("workspace.alignment_gap_empty"))
    st.text(data.get("main_rq", "") or t("workspace.alignment_rq_empty"))
    for sub in subs:
        st.text(sub.get("text", ""))
    plan = project.methods
    lang = st.session_state.get("ui_language", "en")
    method_names = []
    if plan.approach:
        method_names.append(t(f"methods.approach.{plan.approach}"))
    if plan.design_id:
        from mentor.methods.content import load_designs

        design = next((item for item in load_designs() if item.id == plan.design_id), None)
        if design:
            method_names.append(design.title_vi if lang == "vi" else design.title)
    if plan.qual_approach_id:
        from mentor.methods.content import load_approaches

        approach = next((item for item in load_approaches() if item["id"] == plan.qual_approach_id), None)
        if approach:
            method_names.append(approach["title_vi"] if lang == "vi" else approach["title"])
    if plan.mixed_design_id:
        from mentor.methods.content import load_mixed

        mixed = next((item for item in load_mixed() if item["id"] == plan.mixed_design_id), None)
        if mixed:
            method_names.append(mixed["title_vi"] if lang == "vi" else mixed["title"])
    method = " · ".join(method_names) or t("workspace.decide_stage4")
    st.text(method)
    if not plan.design_id and st.button(t("workspace.go_stage4"), key="sw-go-stage4"):
        project.current_stage_id = "methodology"
        st.rerun()


def render_research_questions(project, cfg) -> None:
    """Render stage 2's five local research-question tabs."""
    tabs = st.tabs(
        [t(f"workspace.rq_tab.{name}") for name in ("finder", "examples", "checker", "hypotheses", "mine")]
    )
    with tabs[0]:
        _finder(project, cfg)
    with tabs[1]:
        _examples()
    with tabs[2]:
        _checker(project, cfg)
    with tabs[3]:
        _hypothesis_form(project, cfg)
    with tabs[4]:
        _my_questions(project, cfg)
