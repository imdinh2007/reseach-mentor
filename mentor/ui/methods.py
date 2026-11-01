"""Streamlit presentation for the local Methods Lab tools."""

from __future__ import annotations

import hashlib
import html
import json
import math
from collections import OrderedDict
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from mentor.config import AppConfig, has_api_key
from mentor.i18n import t
from mentor.llm.client import LLMError
from mentor.methods.analysis import (
    AnalysisError,
    check_group_assumptions,
    check_group_levene,
    format_p,
    infer_column_type,
    load_csv,
    load_xlsx,
    missing_report,
)
from mentor.methods.chooser import recommend_approach, recommend_test
from mentor.methods.content import load_designs, load_scales, load_tests
from mentor.methods.modes import METHOD_MODES
from mentor.methods.power import (
    EFFECT_CONVENTIONS,
    PowerError,
    correlation,
    independent_means,
    one_way_anova,
    paired_means,
    survey_proportion,
    two_proportions,
)
from mentor.methods.review import ReviewError, review_items
from mentor.methods.stats_tests import result_markdown, run_test
from mentor.methods.survey import cronbach_alpha, export_csv, export_markdown, lint_item, reverse_code

MODES = METHOD_MODES
MODE_KEYS = {
    "chooser": "methods.chooser",
    "tests": "methods.tests",
    "power": "methods.power",
    "analysis": "methods.analysis",
    "survey": "methods.survey",
}
APPROACH_LABELS = {key: f"methods.approach.{key}" for key in ("quantitative", "qualitative", "mixed")}


def _save_plan(
    project,
    *,
    approach: str | None = None,
    answers: dict[str, str] | None = None,
    design: str | None = None,
    test: str | None = None,
    power: dict | None = None,
    result: dict | None = None,
) -> None:
    plan = project.methods
    if approach is not None:
        plan.approach = approach
    if answers is not None:
        plan.chooser_answers = answers
    if design is not None:
        plan.design_id = design
    if test is not None:
        plan.test_id = test
    if power is not None:
        plan.power = [*plan.power, power][-10:]
    if result is not None:
        # Keep only the test identifier and numeric summary; never store raw data or column labels.
        plan.results = [*plan.results, result][-20:]


def go_to_mode(mode: str) -> None:
    """Set both navigation widgets from a click callback, before they are instantiated."""
    area = (
        "plan"
        if mode in {"chooser", "mixed", "planner"}
        else "qual"
        if mode in {"approaches", "interview", "transcripts", "coding", "agreement", "trust"}
        else "quant"
    )
    st.session_state["methods-area"] = area
    st.session_state[f"methods-mode-{area}"] = mode


def _mode_picker() -> tuple[str, str]:
    area = (
        st.segmented_control(
            t("methods.area"),
            ["plan", "quant", "qual"],
            format_func=lambda value: t(f"methods.area.{value}"),
            key="methods-area",
            default="plan",
        )
        or "plan"
    )
    modes = {
        "plan": ["chooser", "mixed", "planner"],
        "quant": ["tests", "power", "analysis", "survey"],
        "qual": ["approaches", "interview", "transcripts", "coding", "agreement", "trust"],
    }[area]
    mode = st.segmented_control(
        t("methods.mode"),
        modes,
        format_func=lambda key: t(f"methods.{key}"),
        key=f"methods-mode-{area}",
        default=modes[0],
    )
    return area, mode if mode in modes else modes[0]


def _test_title(test_id: str) -> str:
    """Show a content-bank title in the selected interface language."""
    test = next(item for item in load_tests() if item.id == test_id)
    title = test.title_vi if st.session_state.ui_language == "vi" else test.title
    if test_id == "chi_square_goodness":
        title = f"{title} · {t('methods.expected_equal_proportions')}"
    return f"{t('methods.test')} · {title}"


def _display_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize object columns on a copy before handing data to Streamlit/Arrow."""
    display = frame.copy()
    for column, dtype in display.dtypes.items():
        if pd.api.types.is_object_dtype(dtype):
            display[column] = display[column].where(display[column].notna(), "").astype(str)
    return display


def _template_block(body: str) -> None:
    """Render a safe, wrapping report template with the language-specific label."""
    label = html.escape(t("methods.template"))
    escaped_body = html.escape(body.removeprefix("Template — "))
    st.html(
        "<div>"
        f"<strong>{label}</strong>"
        f"<div style='white-space:normal;overflow-wrap:anywhere;color:#6B7085;margin-top:6px'>"
        f"{escaped_body}</div></div>"
    )


def _apply_survey_fix(item_number: int, fixed_text: str) -> None:
    """Replace one survey item in the widget before the next page render."""
    current = st.session_state.get("methods-items", "")
    lines = current.splitlines()
    chosen_indexes = [index for index, line in enumerate(lines) if line.strip()]
    if item_number <= len(chosen_indexes):
        lines[chosen_indexes[item_number - 1]] = fixed_text
        st.session_state["methods-items"] = "\n".join(lines)
    st.session_state.methods_review_findings = []


def _chooser(project) -> None:
    st.subheader(t("methods.chooser"))
    options = {
        "aim": (
            t("methods.aim"),
            ["describe", "compare", "relate", "predict", "experiences", "process_case"],
        ),
        "data": (t("methods.data"), ["numbers", "words", "both"]),
        "time": (t("methods.time"), ["weeks", "months", "year_plus"]),
        "access": (t("methods.access"), ["small", "large", "existing_data"]),
        "intervene": (t("methods.intervene"), ["yes", "no"]),
    }
    labels = {
        "describe": "methods.aim.describe",
        "compare": "methods.aim.compare",
        "relate": "methods.aim.relate",
        "predict": "methods.aim.predict",
        "experiences": "methods.aim.experiences",
        "process_case": "methods.aim.process_case",
        "numbers": "methods.data.numbers",
        "words": "methods.data.words",
        "both": "methods.data.both",
        "weeks": "methods.time.weeks",
        "months": "methods.time.months",
        "year_plus": "methods.time.year_plus",
        "small": "methods.access.small",
        "large": "methods.access.large",
        "existing_data": "methods.access.existing_data",
        "yes": "methods.yes",
        "no": "methods.no",
    }
    answers = {}
    for key, (label, values) in options.items():
        default = project.methods.chooser_answers.get(key, values[0])
        st.session_state.setdefault(f"method-{key}", default if default in values else values[0])
        answers[key] = st.selectbox(
            label, values, format_func=lambda value: t(labels[value]), key=f"method-{key}"
        )
    if st.button(t("methods.recommend"), key="methods-recommend", type="primary"):
        recommendation = recommend_approach(answers)
        _save_plan(project, approach=recommendation.approach, answers=answers)
        st.session_state.methods_recommendation = {
            "approach": recommendation.approach,
            "design_ids": recommendation.design_ids,
            "answers": answers,
        }
    recommendation = st.session_state.get("methods_recommendation")
    if recommendation:
        approach = recommendation["approach"]
        st.success(t("methods.recommendation", approach=t(APPROACH_LABELS[approach])))
        designs = {design.id: design for design in load_designs()}
        for design_id in recommendation["design_ids"]:
            design = designs[design_id]
            with st.container(border=True):
                title = design.title_vi if st.session_state.ui_language == "vi" else design.title
                st.markdown(f"**{html.escape(title)}**")
                description = (
                    design.fits_when_vi if st.session_state.ui_language == "vi" else design.fits_when
                )
                st.write(description)
                watch = design.watch_out_vi if st.session_state.ui_language == "vi" else design.watch_out
                typical = (
                    design.typical_analysis_vi
                    if st.session_state.ui_language == "vi"
                    else design.typical_analysis
                )
                sample_guide = (
                    design.sample_guide_vi if st.session_state.ui_language == "vi" else design.sample_guide
                )
                st.caption(f"{t('methods.design_watch')}: {watch}")
                st.caption(f"{t('methods.design_analysis')}: {typical}")
                st.caption(f"{t('methods.design_sample')}: {sample_guide}")
                if st.button(t("methods.save_plan"), key=f"save-design-{design_id}"):
                    _save_plan(
                        project,
                        approach=approach,
                        answers=recommendation["answers"],
                        design=design_id,
                    )
                    st.toast(t("methods.saved_confirmation"))
        if approach == "qualitative" and st.button(
            t("methods.open_approaches"),
            key="methods-open-approaches",
            on_click=go_to_mode,
            args=("approaches",),
        ):
            pass
        if approach == "mixed" and st.button(
            t("methods.open_mixed"), key="methods-open-mixed", on_click=go_to_mode, args=("mixed",)
        ):
            pass


def _test_chooser(project) -> None:
    outcomes = ["continuous", "ordinal", "binary", "categorical", "count"]
    group_options = ["none", "one", "two", "three_plus"]
    outcome = st.selectbox(
        t("methods.outcome"),
        outcomes,
        format_func=lambda value: t(f"methods.outcome_type.{value}"),
        key="methods-outcome",
    )
    groups = st.selectbox(
        t("methods.groups"),
        group_options,
        format_func=lambda value: t(f"methods.group_count_option.{value}"),
        key="methods-groups",
    )
    paired = st.checkbox(t("methods.paired"), key="methods-paired")
    predictors = st.selectbox(
        t("methods.predictors"),
        ["0", "1", "2_plus"],
        format_func=lambda value: t(f"methods.predictor_count.{value}"),
        key="methods-predictors",
    )
    normal = st.selectbox(
        t("methods.normal"),
        ["yes", "no", "unsure"],
        format_func=lambda value: t(f"methods.normality.{value}"),
        key="methods-normal",
    )
    choice = recommend_test(outcome, groups, paired, predictors, normal)
    infos = {item.id: item for item in load_tests()}
    selected = infos[choice.test_id]
    title = selected.title_vi if st.session_state.ui_language == "vi" else selected.title
    st.info(t("methods.test_result", test=title))
    st.caption(selected.why_vi if st.session_state.ui_language == "vi" else selected.why)
    if choice.alternative_id != choice.test_id:
        alternative = infos[choice.alternative_id]
        alternative_title = (
            alternative.title_vi if st.session_state.ui_language == "vi" else alternative.title
        )
        st.caption(t("methods.alternative", test=alternative_title))
    for note in choice.notes:
        if note in {
            "repeated_measures_beyond_tool",
            "count_models_beyond_tool",
            "simple_regression_predictive_form",
            "correlation_association_form",
            "test_value_required",
        }:
            st.caption(t(f"methods.{note}"))
        else:
            st.caption(t(f"methods.note.{note}"))
    if choice.posthoc_id:
        posthoc = infos[choice.posthoc_id]
        posthoc_title = posthoc.title_vi if st.session_state.ui_language == "vi" else posthoc.title
        st.caption(t("methods.posthoc_suggestion", test=posthoc_title))
    assumptions = selected.assumptions_vi if st.session_state.ui_language == "vi" else selected.assumptions
    for assumption in assumptions:
        st.caption(f"• {assumption}")
    effect_description = (
        selected.effect_size_vi
        if st.session_state.ui_language == "vi"
        else selected.effect_size
    )
    st.caption(f"{t('methods.effect_size')}: {effect_description}")
    _template_block(selected.report_template)
    if st.button(
        t("methods.analyse_data"), key="methods-analyse-data", on_click=go_to_mode, args=("analysis",)
    ):
        pass
    if st.button(t("methods.save_plan"), key="save-test-plan"):
        _save_plan(project, test=choice.test_id)
        st.session_state.methods_selected_test = choice.test_id
        st.toast(t("methods.saved_confirmation"))


def _power(project, cfg: AppConfig) -> None:
    st.subheader(t("methods.power"))
    kinds = ["independent", "paired", "proportions", "correlation", "anova", "survey"]
    kind = st.selectbox(
        t("methods.power_type"),
        kinds,
        format_func=lambda item: t(f"methods.power.{item}"),
        key="methods-power-type",
    )
    alpha = st.number_input(
        t("methods.alpha"), min_value=0.001, max_value=0.49, value=cfg.methods.alpha, step=0.01
    )
    power = st.number_input(t("methods.power_value"), min_value=0.01, max_value=0.99, value=0.8, step=0.05)
    params: dict[str, float | int] = {}
    st.caption(t("methods.effect_conventions"))
    st.dataframe(
        _display_frame(pd.DataFrame(
            [
                {
                    "__measure": measure,
                    "__small": values[0][0],
                    "__medium": values[1][0],
                    "__large": values[2][0],
                }
                for measure, values in EFFECT_CONVENTIONS.items()
            ]
        )),
        column_config={
            "__measure": t("methods.effect_measure"), "__small": t("methods.effect_small"),
            "__medium": t("methods.effect_medium"), "__large": t("methods.effect_large"),
        },
        width="stretch",
        hide_index=True,
    )
    if kind == "independent":
        params["d"] = st.number_input(t("methods.d"), min_value=0.01, value=0.5, step=0.05)
        params["ratio"] = st.number_input(t("methods.allocation"), min_value=0.1, value=1.0, step=0.1)
        params["tails"] = st.selectbox(
            t("methods.tails"),
            [2, 1],
            format_func=lambda value: t("methods.two_sided" if value == 2 else "methods.one_sided"),
            key="methods-tail-choice",
        )
        with st.expander(t("methods.prior_means")):
            prior_fields = (
                ("methods.prior_mean1", 65.0, None, None, 0.1),
                ("methods.prior_sd1", 10.0, 0.0001, None, 0.1),
                ("methods.prior_n1", 30, 2, None, 1),
                ("methods.prior_mean2", 70.0, None, None, 0.1),
                ("methods.prior_sd2", 10.0, 0.0001, None, 0.1),
                ("methods.prior_n2", 30, 2, None, 1),
            )
            prior = [
                st.number_input(
                    t(label),
                    value=value,
                    min_value=minimum,
                    max_value=maximum,
                    step=step,
                    key=f"prior-{label}",
                )
                for label, value, minimum, maximum, step in prior_fields
            ]
            from mentor.methods.power import pooled_cohens_d

            try:
                prior_d = pooled_cohens_d(
                    prior[0], prior[1], int(prior[2]), prior[3], prior[4], int(prior[5])
                )
                st.caption(f"d = {prior_d:.2f}")
            except PowerError:
                st.caption(t("methods.power_invalid"))
    elif kind == "paired":
        params["d_z"] = st.number_input(t("methods.dz"), min_value=0.01, value=0.5, step=0.05)
        params["tails"] = st.selectbox(
            t("methods.tails"),
            [2, 1],
            format_func=lambda value: t("methods.two_sided" if value == 2 else "methods.one_sided"),
            key="methods-paired-tail-choice",
        )
    elif kind == "proportions":
        params["p1"] = st.number_input(t("methods.p1"), min_value=0.01, max_value=0.99, value=0.5)
        params["p2"] = st.number_input(t("methods.p2"), min_value=0.01, max_value=0.99, value=0.6)
    elif kind == "correlation":
        params["r"] = st.number_input(t("methods.correlation_r"), min_value=-0.99, max_value=0.99, value=0.3)
    elif kind == "anova":
        params["f"] = st.number_input(t("methods.effect_f"), min_value=0.01, value=0.25)
        params["groups"] = st.number_input(t("methods.group_count"), min_value=2, value=3)
    else:
        params["confidence"] = st.number_input(
            t("methods.confidence"), min_value=0.51, max_value=0.99, value=0.95
        )
        params["margin"] = st.number_input(t("methods.margin"), min_value=0.001, max_value=0.99, value=0.05)
        params["proportion"] = st.number_input(t("methods.p1"), min_value=0.01, max_value=0.99, value=0.5)
        params["population"] = st.number_input(t("methods.population"), min_value=0, value=0)
        params["response_rate"] = st.number_input(
            t("methods.response_rate"), min_value=0.01, max_value=1.0, value=1.0
        )
    signature = (kind, alpha, power, tuple(params.items()))
    if st.button(t("methods.calculate"), key="methods-calculate", type="primary"):
        try:
            if kind == "independent":
                result = independent_means(
                    params["d"], alpha, power, tails=int(params["tails"]), ratio=params["ratio"]
                )
            elif kind == "paired":
                result = paired_means(params["d_z"], alpha, power, tails=int(params["tails"]))
            elif kind == "proportions":
                result = two_proportions(params["p1"], params["p2"], alpha, power)
            elif kind == "correlation":
                result = correlation(params["r"], alpha, power)
            elif kind == "anova":
                result = one_way_anova(params["f"], int(params["groups"]), alpha, power)
            else:
                result = survey_proportion(
                    params["confidence"],
                    params["margin"],
                    params["proportion"],
                    int(params["population"]) or None,
                    params["response_rate"],
                )
        except PowerError:
            st.session_state.methods_power_result = None
            st.error(t("methods.power_invalid"))
        else:
            st.session_state.methods_power_result = {
                "signature": signature,
                "result": result,
                "params": dict(params),
                "kind": kind,
            }
    stored = st.session_state.get("methods_power_result")
    if stored and stored["signature"] == signature:
        result = stored["result"]
        if kind == "survey":
            sample = (
                f"{result.n_complete} {t('methods.complete_responses')} · "
                f"{result.n_total} {t('methods.invitations')}"
            )
        elif kind == "anova":
            sample = f"{result.n_per_group} {t('methods.per_group')}; {result.n_total} {t('methods.total')}"
        elif result.n_per_group is not None and result.n_total is not None and params.get("ratio", 1) == 1:
            sample = f"{result.n_per_group} {t('methods.per_group')} ({result.n_total} {t('methods.total')})"
        elif result.n_per_group is not None and result.n_total is not None:
            sample = (
                f"{result.n_per_group} {t('methods.and')} {result.n_total - result.n_per_group} "
                f"({result.n_total} {t('methods.total')})"
            )
        elif kind == "paired":
            sample = f"{result.n_total} {t('methods.pairs')}"
        else:
            sample = f"{result.n_total} {t('methods.participants')}"
        st.text(f"{t('methods.estimated_sample')}: {sample}")
        _template_block(result.template)
        if kind != "survey":
            st.caption(t("methods.effect_note"))
        for assumption in (
            f"methods.assumption_power_{kind}",
            "methods.assumption_power_alpha",
            "methods.assumption_power_effect",
        ):
            st.caption("• " + t(assumption))
        if st.button(t("methods.save_plan"), key="save-power-plan"):
            saved_power = {
                "kind": result.kind,
                **stored["params"],
            }
            if result.n_per_group is not None:
                saved_power["n_per_group"] = result.n_per_group
            saved_power["n_total"] = result.n_complete if kind == "survey" else result.n_total
            if kind == "survey":
                saved_power["n_complete"] = result.n_complete
                saved_power["invitations"] = result.n_total
            _save_plan(
                project,
                power=saved_power,
            )
            st.toast(t("methods.saved_confirmation"))


def _reset_dataset(bump_upload: bool = False) -> None:
    for key in (
        "methods_dataset",
        "methods_dataset_hash",
        "methods_column_types",
        "methods_last_result",
        "methods_result_signature",
    ):
        st.session_state.pop(key, None)
    st.session_state.methods_is_demo = False
    st.session_state.methods_upload_active = False
    if bump_upload:
        st.session_state.methods_upload_gen = st.session_state.get("methods_upload_gen", 0) + 1


def _uploader_changed(key: str) -> None:
    """Treat an empty uploader as removal only when its own callback fires."""
    if st.session_state.get(key) is None:
        _reset_dataset()


def _set_dataset(frame: pd.DataFrame, digest: str, demo: bool = False) -> None:
    st.session_state.methods_dataset = frame
    st.session_state.methods_dataset_hash = digest
    st.session_state.methods_column_types = {
        column: infer_column_type(frame[column], column) for column in frame.columns
    }
    st.session_state.methods_last_result = None
    st.session_state.methods_is_demo = demo


def _analysis(project, cfg: AppConfig) -> None:
    st.subheader(t("methods.analysis"))
    generation = st.session_state.setdefault("methods_upload_gen", 0)
    upload_col, demo_col, clear_col = st.columns([2, 1, 1])
    with upload_col:
        upload = st.file_uploader(
            t("methods.upload"),
            type=["csv", "xlsx"],
            key=f"methods-upload-{generation}",
            on_change=_uploader_changed,
            args=(f"methods-upload-{generation}",),
        )
    if upload is not None:
        data = upload.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        st.session_state.methods_upload_active = True
        if st.session_state.get("methods_dataset_hash") != digest:
            try:
                if upload.name.lower().endswith(".xlsx"):
                    frame = load_xlsx(
                        data,
                        cfg.methods.max_upload_bytes,
                        cfg.methods.max_xlsx_unzipped_bytes,
                        cfg.methods.max_rows,
                        cfg.methods.max_columns,
                    )
                else:
                    frame = load_csv(
                        data, cfg.methods.max_upload_bytes, cfg.methods.max_rows, cfg.methods.max_columns
                    )
                _set_dataset(frame, digest)
            except AnalysisError as error:
                st.error(t(error.message_key))
                _reset_dataset(bump_upload=True)
    with demo_col:
        use_demo = st.button(t("methods.demo"), key="methods-demo")
    with clear_col:
        clear_data = st.button(t("methods.clear_data"), key="methods-clear-data")
    if use_demo:
        _reset_dataset(bump_upload=True)
        data = (Path(__file__).resolve().parents[2] / "data/methods/demo.csv").read_bytes()
        _set_dataset(
            load_csv(data, cfg.methods.max_upload_bytes, cfg.methods.max_rows, cfg.methods.max_columns),
            hashlib.sha256(data).hexdigest(),
            demo=True,
        )
    if clear_data:
        _reset_dataset(bump_upload=True)
    frame = st.session_state.get("methods_dataset")
    if frame is None:
        return
    if st.session_state.get("methods_is_demo"):
        st.caption(t("methods.demo_note"))
    with st.expander(t("methods.dataset")):
        st.dataframe(_display_frame(frame.head(8)), width="stretch", hide_index=True)
    columns = list(frame.columns)
    st.subheader(t("methods.column_types"))
    type_ids = ["numeric", "likert", "categorical", "id"]
    type_labels = {kind: t(f"methods.column_type.{kind}") for kind in type_ids}
    type_ids_by_label = {label: kind for kind, label in type_labels.items()}
    type_frame = pd.DataFrame(
        {
            "column": columns,
            "type": [type_labels[st.session_state.methods_column_types[c]] for c in columns],
        }
    )
    type_frame = st.data_editor(
        _display_frame(type_frame),
        hide_index=True,
        disabled=["column"],
        width="stretch",
        column_config={
            "column": st.column_config.TextColumn(t("methods.column_name")),
            "type": st.column_config.SelectboxColumn(
                t("methods.column_type"), options=list(type_labels.values()), required=True
            ),
        },
        key="methods-type-editor",
    )
    st.session_state.methods_column_types = dict(
        zip(
            type_frame["column"],
            [type_ids_by_label[label] for label in type_frame["type"]],
            strict=True,
        )
    )
    missing = missing_report(frame)
    missing.columns = [t("methods.column_name"), t("methods.missing_count"), t("methods.missing_percent")]
    st.dataframe(_display_frame(missing), width="stretch", hide_index=True)
    st.subheader(t("methods.descriptives"))
    numeric_rows = []
    categorical_rows = []
    for column in columns:
        kind = st.session_state.methods_column_types.get(column)
        if kind in {"numeric", "likert"}:
            values = pd.to_numeric(frame[column], errors="coerce").dropna()
            if len(values) and values.nunique() > 1:
                numeric_rows.append(
                    {
                        "__column": column,
                        "__n": len(values),
                        "__mean": values.mean(),
                        "__sd": values.std(ddof=1) if len(values) > 1 else float("nan"),
                        "__median": values.median(),
                        "__iqr": values.quantile(0.75) - values.quantile(0.25),
                        "__minimum": values.min(),
                        "__maximum": values.max(),
                    }
                )
        elif kind == "categorical":
            counts = frame[column].value_counts(dropna=False)
            for value, count in counts.items():
                categorical_rows.append(
                    {
                        "__column": column,
                        "__category": str(value),
                        "__count": int(count),
                        "__percent": 100 * count / counts.sum(),
                    }
                )
    if numeric_rows:
        numeric_summary = pd.DataFrame(numeric_rows)
        numeric_columns = {
            "__column": "methods.column_name", "__n": "methods.n", "__mean": "methods.mean",
            "__sd": "methods.sd", "__median": "methods.median", "__iqr": "methods.iqr",
            "__minimum": "methods.minimum", "__maximum": "methods.maximum",
        }
        st.dataframe(
            _display_frame(numeric_summary), width="stretch", hide_index=True,
            column_config={column: t(label) for column, label in numeric_columns.items()},
        )
    if categorical_rows:
        categorical_summary = pd.DataFrame(categorical_rows)
        st.dataframe(
            _display_frame(categorical_summary), width="stretch", hide_index=True,
            column_config={
                "__column": t("methods.column_name"), "__category": t("methods.category"),
                "__count": t("methods.count_axis"), "__percent": t("methods.percent"),
            },
        )
    numeric = [
        column for column in columns if st.session_state.methods_column_types[column] in {"numeric", "likert"}
    ]
    categorical = [
        column for column in columns if st.session_state.methods_column_types[column] == "categorical"
    ]
    chart_numeric = [
        column for column in columns if st.session_state.methods_column_types[column] in {"numeric", "likert"}
    ]
    if chart_numeric:
        chart_column = st.selectbox(
            t("methods.histogram_variable"), chart_numeric, key="methods-chart-column"
        )
        chart_frame = _display_frame(frame[[chart_column]].rename(columns={chart_column: "value"}))
        histogram = (
            alt.Chart(chart_frame)
            .mark_bar(color="#6D5DF6", cornerRadiusEnd=4, binSpacing=1)
            .encode(
                x=alt.X("value:Q", bin=True, title=chart_column),
                x2=alt.X2("value:Q"),
                y=alt.Y("count():Q", title=t("methods.count_axis")),
                tooltip=[alt.Tooltip("value:Q", bin=True, title=chart_column), alt.Tooltip("count():Q")],
            )
            .configure_axis(labelColor="#6B7085", titleColor="#6B7085", gridColor="#ECEEF4", gridWidth=1)
        )
        st.altair_chart(histogram, width="stretch")
        with st.expander(t("methods.show_table")):
            histogram_data = (
                frame[chart_column].value_counts().sort_index().rename_axis("__value")
                .rename("__count").reset_index()
            )
            st.dataframe(
                _display_frame(histogram_data), width="stretch", hide_index=True,
                column_config={"__value": chart_column, "__count": t("methods.count_axis")},
            )
    if categorical:
        chart_category = st.selectbox(
            t("methods.category_variable"), categorical, key="methods-category-chart"
        )
        bar_data = (
            frame[chart_category]
            .value_counts(dropna=False)
            .rename_axis("__value")
            .rename("__count")
            .reset_index()
        )
        bar_data["__percent"] = 100 * bar_data["__count"] / bar_data["__count"].sum()
        safe_bar_data = bar_data.rename(
            columns={"__value": "category", "__count": "count", "__percent": "percent"}
        )
        bar_chart = (
            alt.Chart(_display_frame(safe_bar_data))
            .mark_bar(color="#6D5DF6", cornerRadiusEnd=4)
            .encode(
                x=alt.X("count:Q", title=t("methods.count_axis")),
                y=alt.Y("category:N", sort="-x", title=chart_category),
                tooltip=["category", "count", "percent"],
            )
            .configure_axis(labelColor="#6B7085", titleColor="#6B7085", gridColor="#ECEEF4", gridWidth=1)
        )
        st.altair_chart(bar_chart, width="stretch")
        with st.expander(t("methods.show_table")):
            st.dataframe(
                _display_frame(bar_data), width="stretch", hide_index=True,
                column_config={
                    "__value": chart_category, "__count": t("methods.count_axis"),
                    "__percent": t("methods.percent"),
                },
            )
    runnable_ids = [item.id for item in load_tests() if item.runnable]
    preferred = st.session_state.get("methods_selected_test", "independent_t")
    selected_index = runnable_ids.index(preferred) if preferred in runnable_ids else 0
    labels_by_id = {test_id: _test_title(test_id) for test_id in runnable_ids}
    id_by_label = {label: test_id for test_id, label in labels_by_id.items()}
    selected_label = st.selectbox(
        t("methods.test"),
        [labels_by_id[test_id] for test_id in runnable_ids],
        index=selected_index,
        key="methods-run-test",
    )
    test_id = id_by_label[selected_label]
    if (
        st.session_state.get("methods_last_result")
        and st.session_state.methods_last_result.test_id != test_id
    ):
        st.session_state.methods_last_result = None
    categorical_tests = {"chi_square_independence", "chi_square_goodness", "fisher_exact", "mcnemar"}
    pair_tests = {"paired_t", "wilcoxon", "pearson", "spearman", "fisher_exact", "mcnemar"}
    outcome_options = (
        [column for column in categorical if st.session_state.methods_column_types.get(column) != "id"]
        if test_id in categorical_tests
        else numeric
    )
    result_signature = None
    if outcome_options:
        outcome = st.selectbox(t("methods.outcome_column"), outcome_options, key="methods-run-outcome")
        group = None
        second = None
        predictors = None
        if test_id in {
            "independent_t",
            "mann_whitney",
            "one_way_anova",
            "welch_anova",
            "kruskal_wallis",
            "chi_square_independence",
        }:
            group_options = [column for column in categorical if column != outcome]
            if group_options:
                group = st.selectbox(t("methods.group_column"), group_options, key="methods-run-group")
        elif test_id in pair_tests:
            second_options = [
                column
                for column in (columns if test_id in categorical_tests else numeric)
                if column != outcome
            ]
            if test_id == "wilcoxon":
                second_options = [None, *second_options]
            if second_options:
                second = st.selectbox(
                    t("methods.second_column"),
                    second_options,
                    format_func=lambda value: (
                        t("methods.reading.second_measurement") if value is None else value
                    ),
                    key="methods-run-second",
                )
        elif test_id in {"simple_linear_regression", "multiple_linear_regression"}:
            predictor_options = [
                column
                for column in columns
                if column != outcome and st.session_state.methods_column_types.get(column) != "id"
            ]
            predictors = st.multiselect(
                t("methods.predictors"),
                predictor_options,
                default=predictor_options[:1] if test_id == "simple_linear_regression" else [],
                key="methods-run-predictors",
            )
        test_value = 0.0
        if test_id == "one_sample_t" or (test_id == "wilcoxon" and second is None):
            test_value = st.number_input(
                t("methods.test_value"), value=0.0, key="methods-one-sample-reference"
            )
        result_signature = (
            st.session_state.get("methods_dataset_hash"),
            test_id,
            outcome,
            group,
            second,
            tuple(predictors or ()),
            test_value,
            tuple(sorted(st.session_state.methods_column_types.items())),
        )
        if group and outcome in numeric:
            st.write(t("methods.assumption_header"))
            checks = check_group_assumptions(frame, outcome, group, cfg.methods.shapiro_max_n)
            for check in checks:
                level = html.escape(str(check["group"]))
                p_value = check["shapiro_p"]
                if p_value is None:
                    st.text(f"{level}: {t('methods.assumption_unavailable')} (n = {check['n']})")
                else:
                    st.text(
                        f"{level}: {t('methods.assumption_shapiro', p=format_p(p_value))} "
                        f"(n = {check['n']})"
                    )
            levene_p = check_group_levene(frame, outcome, group)
            if levene_p is not None:
                st.text(t("methods.assumption_levene", p=format_p(levene_p)))
            box_frame = _display_frame(
                frame[[group, outcome]].rename(columns={group: "group", outcome: "value"})
            )
            box_chart = (
                alt.Chart(box_frame)
                .mark_boxplot(color="#6D5DF6", size=24)
                .encode(
                    x=alt.X("group:N", title=group),
                    y=alt.Y("value:Q", title=outcome),
                    tooltip=["group", "value"],
                )
                .configure_axis(labelColor="#6B7085", titleColor="#6B7085", gridColor="#ECEEF4", gridWidth=1)
            )
            st.altair_chart(box_chart, width="stretch")
            with st.expander(t("methods.show_table")):
                st.dataframe(_display_frame(frame[[group, outcome]]), width="stretch", hide_index=True)
        if st.button(t("methods.run"), key="methods-run", type="primary"):
            try:
                result = run_test(
                    test_id,
                    frame,
                    outcome,
                    group,
                    cfg.methods.alpha,
                    second=second or (group if test_id == "chi_square_independence" else None),
                    predictors=predictors,
                    test_value=test_value,
                    column_types=st.session_state.methods_column_types,
                )
                st.session_state.methods_last_result = result
                st.session_state.methods_selected_test = test_id
                st.session_state.methods_result_signature = result_signature
            except AnalysisError as error:
                st.session_state.methods_last_result = None
                st.session_state.methods_result_signature = None
                st.error(t(error.message_key))
    result = st.session_state.get("methods_last_result")
    if st.session_state.get("methods_result_signature") != result_signature:
        result = None
    if result:
        st.metric(t("methods.p_value"), format_p(result.p))
        st.write(
            t(
                "methods.stat_summary",
                n=result.n,
                statistic="∞ (zero cell)" if result.statistic is None else f"{result.statistic:.2f}",
                effect=result.effect_label,
                value=(
                    "∞ (zero cell)"
                    if result.effect_note == "infinite"
                    else f"{result.effect:.2f}"
                ),
                dropped=result.n_dropped,
            )
        )
        if result.estimate is not None and result.confidence_interval is not None:
            estimate_key = {
                "mean difference": "methods.estimate.mean_difference",
                "coefficient": "methods.estimate.coefficient",
                "r": "methods.estimate.correlation",
            }.get(result.estimate_label)
            st.caption(
                t(
                    "methods.estimate_ci",
                    estimate=t(estimate_key) if estimate_key else result.estimate_label,
                    value=f"{result.estimate:.2f}",
                    low=f"{result.confidence_interval[0]:.2f}",
                    high=f"{result.confidence_interval[1]:.2f}",
                )
            )
        reading_params = dict(result.reading_params)
        reading_params["significance"] = t(
            "methods.reading.sig_state" if result.p < cfg.methods.alpha else "methods.reading.ns_state"
        )
        reading_params["association"] = t(
            "methods.reading.assoc_yes" if result.p < cfg.methods.alpha else "methods.reading.assoc_no"
        )
        reading_params["goodness_state"] = t(
            "methods.reading.goodness_yes"
            if result.p < cfg.methods.alpha
            else "methods.reading.goodness_no"
        )
        for field in ("comparison", "sign", "change_state"):
            if field in reading_params:
                direction = str(reading_params[field])
                key = (
                    direction
                    if direction.startswith("methods.reading.")
                    else f"methods.direction.{direction}"
                )
                reading_params[field] = t(key)
        if reading_params.get("size"):
            reading_params["size"] = t(f"methods.reading.size.{reading_params['size']}")
        reading_params["size_benchmark"] = t("methods.reading.size_benchmark")
        for field in ("group_a", "group_b", "higher_group"):
            if field in reading_params:
                value = str(reading_params[field])
                if value.startswith("methods.reading."):
                    value = t(value)
                reading_params[field] = html.escape(value)
        reading_params.update(
            alpha=f"{cfg.methods.alpha:.2f}",
            effect=result.effect_label,
            value="∞ (zero cell)" if result.effect_note == "infinite" else f"{result.effect:.2f}",
        )
        st.text(t(result.reading_key, **reading_params))
        if result.secondary_effect:
            effect_name, effect_value = result.secondary_effect
            st.caption(
                t(
                    "methods.secondary_effect",
                    effect=effect_name,
                    value=f"{effect_value:.2f}",
                )
            )
        _template_block(result.template)
        st.code(result_markdown(result), language=None)
        if result.coefficients:
            st.subheader(t("methods.coefficient_table"))
            coefficient_data = pd.DataFrame(result.coefficients)
            coefficient_data.columns = [
                t("methods.coefficient_name"),
                t("methods.coefficient_value"),
                t("methods.coefficient_se"),
                t("methods.coefficient_t"),
                t("methods.coefficient_p"),
                t("methods.coefficient_low"),
                t("methods.coefficient_high"),
            ]
            st.dataframe(_display_frame(coefficient_data), width="stretch", hide_index=True)
        if result.model_f:
            f_stat, f_p, df1, df2 = result.model_f
            st.caption(
                t(
                    "methods.model_f_summary",
                    df1=df1,
                    df2=df2,
                    f=f"{f_stat:.2f}",
                    p=format_p(f_p),
                )
            )
        for warning in result.warnings:
            st.caption(t(f"methods.result_warning.{warning}"))
        if result.posthoc:
            st.subheader(t("methods.posthoc"))
            posthoc_labels = {
                "group_1": t("methods.posthoc.group_one"),
                "group_2": t("methods.posthoc.group_two"),
                "difference": t("methods.posthoc.difference"),
                "p_adjusted": t("methods.posthoc.adjusted_p"),
                "ci_low": t("methods.posthoc.ci_low"),
                "ci_high": t("methods.posthoc.ci_high"),
                "method": t("methods.posthoc.method"),
                "rank_difference": t("methods.posthoc.rank_difference"),
                "z": "z",
                "p_raw": t("methods.posthoc.raw_p"),
            }
            posthoc_frame = pd.DataFrame(result.posthoc).rename(columns=posthoc_labels)
            for column in (
                t("methods.posthoc.group_one"),
                t("methods.posthoc.group_two"),
                t("methods.posthoc.method"),
            ):
                if column in posthoc_frame:
                    posthoc_frame[column] = posthoc_frame[column].map(lambda value: html.escape(str(value)))
            st.dataframe(_display_frame(posthoc_frame), width="stretch", hide_index=True)
        if st.button(t("methods.save_plan"), key="save-analysis-result"):
            saved_effect = result.effect if math.isfinite(result.effect) else None
            _save_plan(
                project,
                result={
                    "test_id": result.test_id,
                    "n": result.n,
                    "statistic": result.statistic,
                    "df": str(result.df) if result.df is not None else "",
                    "p": result.p,
                    "effect": saved_effect,
                    **({"effect_note": "infinite"} if saved_effect is None else {}),
                },
            )
            st.toast(t("methods.saved_confirmation"))


def _survey(project, cfg: AppConfig) -> None:
    st.subheader(t("methods.survey"))
    scales = load_scales()
    dataset = st.session_state.get("methods_dataset")
    if dataset is not None:
        available = [
            column
            for column in dataset.columns
            if st.session_state.get("methods_column_types", {}).get(column) in {"numeric", "likert"}
        ]
        chosen_columns = st.multiselect(
            t("methods.reliability_columns"), available, key="methods-reliability-columns"
        )
        reversed_columns = st.multiselect(
            t("methods.reverse_items"), chosen_columns, key="methods-reversed-columns"
        )
        if chosen_columns:
            response_data = dataset[chosen_columns].copy()
            for column in reversed_columns:
                response_data[column] = reverse_code(response_data[column])
            if reversed_columns:
                st.text(t("methods.reverse_done", columns=", ".join(reversed_columns)))
            try:
                reliability = cronbach_alpha(response_data)
                project.methods.survey["alpha"] = float(reliability.alpha)
                st.metric(
                    t(
                        "methods.alpha_value",
                        value=f"{reliability.alpha:.3f}",
                        n=reliability.complete_n,
                    ),
                    f"{reliability.alpha:.3f}",
                )
                for warning in reliability.warnings:
                    st.caption(t(f"methods.alpha_warning.{warning}"))
                st.dataframe(
                    _display_frame(pd.DataFrame(
                        {
                            "__item": list(reliability.item_total),
                            "__item_total": list(reliability.item_total.values()),
                            "__alpha_deleted": list(reliability.alpha_if_deleted.values()),
                        }
                    )),
                    column_config={
                        "__item": t("methods.item_column"),
                        "__item_total": t("methods.item_total_column"),
                        "__alpha_deleted": t("methods.alpha_deleted_column"),
                    },
                    width="stretch",
                    hide_index=True,
                )
            except ValueError:
                st.caption(t("methods.alpha_error"))
    saved_survey = project.methods.survey
    saved_scale = saved_survey.get("scale_id")
    scale_ids = list(scales)
    scale_index = scale_ids.index(saved_scale) if saved_scale in scales else 0
    scale_titles = [
        scales[key]["title_vi" if st.session_state.ui_language == "vi" else "title"] for key in scale_ids
    ]
    selected_scale_title = st.selectbox(
        t("methods.scale"),
        scale_titles,
        index=scale_index,
        key="methods-scale",
    )
    scale_id = scale_ids[scale_titles.index(selected_scale_title)]
    points = st.selectbox(
        t("methods.points"),
        [5, 7],
        index=0 if saved_survey.get("points", 5) == 5 else 1,
        key="methods-points",
    )
    include_na = st.checkbox(
        t("methods.na_option"), value=saved_survey.get("na", True), key="methods-na-option"
    )
    if "methods-items" not in st.session_state:
        st.session_state["methods-items"] = "\n".join(
            item.get("text", "") for item in saved_survey.get("items", []) if isinstance(item, dict)
        )
    raw_items = st.text_area(t("methods.items"), key="methods-items", height=160)
    items_hash = hashlib.sha256(raw_items.encode("utf-8")).hexdigest()
    prior_hash = st.session_state.get("methods_review_items_hash")
    if prior_hash is not None and prior_hash != items_hash:
        st.session_state.methods_review_findings = []
        st.session_state.pop("methods_review_items_hash", None)
    items = raw_items.splitlines()[: cfg.methods.max_survey_items]
    chosen = [item.strip() for item in items if item.strip()]
    survey_items = []
    for index, item in enumerate(chosen, 1):
        issues = lint_item(item, {"na": include_na})
        st.code(f"{index}. {item}")
        occurrence = chosen[: index - 1].count(item)
        serialized_key = json.dumps([item, occurrence]).encode()
        item_key = hashlib.sha256(serialized_key).hexdigest()[:12]
        checkbox_key = f"methods-survey-reverse-{item_key}"
        matching_saved = [
            saved
            for saved in saved_survey.get("items", [])
            if isinstance(saved, dict) and saved.get("text") == item
        ]
        saved_reverse = (
            matching_saved[occurrence].get("reverse", False)
            if occurrence < len(matching_saved)
            else False
        )
        if checkbox_key not in st.session_state:
            st.session_state[checkbox_key] = saved_reverse
        reverse = st.checkbox(t("methods.reverse_flag", n=index), key=checkbox_key)
        survey_items.append({"text": item, "reverse": reverse})
        if issues:
            for issue in issues:
                st.caption(t(f"methods.lint.{issue.kind}"))
        else:
            st.caption(t("methods.none"))
    scale = scales[scale_id]["points"][str(points)]
    anchor_key = "labels_vi" if st.session_state.ui_language == "vi" else "labels"
    anchors = list(scale[anchor_key])
    anchors_en = list(scale["labels"])
    anchors_vi = list(scale["labels_vi"])
    if include_na:
        na_key = "na_vi" if st.session_state.ui_language == "vi" else "na"
        anchors.append(scales[scale_id][na_key])
        anchors_en.append(scales[scale_id]["na"])
        anchors_vi.append(scales[scale_id]["na_vi"])
    st.write(" · ".join(anchors))
    current_provider = st.session_state.get("llm_provider", cfg.llm.provider)
    review_disabled = (
        not chosen
        or len(chosen) > cfg.methods.review_max_items
        or any(len(item) > cfg.methods.review_item_chars for item in chosen)
        or not has_api_key(cfg, current_provider)
    )
    if not has_api_key(cfg, current_provider):
        st.caption(t("methods.no_key"))
    elif not chosen:
        st.caption(t("methods.review_empty"))
    elif len(chosen) > cfg.methods.review_max_items:
        st.caption(t("methods.review_count_limit", max=cfg.methods.review_max_items))
    elif any(len(item) > cfg.methods.review_item_chars for item in chosen):
        st.caption(t("methods.review_char_limit", chars=cfg.methods.review_item_chars))
    if st.button(t("methods.review"), key="methods-review", disabled=review_disabled):
        try:
            from mentor.ui.llm_session import get_session_client

            cache = st.session_state.setdefault("methods_review_cache", OrderedDict())
            findings = review_items(get_session_client(cfg), chosen, st.session_state.ui_language, cfg, cache)
            st.session_state.methods_review_findings = findings
            st.session_state.methods_review_items_hash = items_hash
        except ReviewError as error:
            st.error(
                t(error.message_key, max=cfg.methods.review_max_items, chars=cfg.methods.review_item_chars)
            )
        except LLMError as error:
            st.error(t(error.message_key, **error.params))
    for finding in st.session_state.get("methods_review_findings", []):
        if st.session_state.get("methods_review_items_hash") != items_hash:
            continue
        kind_label = t(f"methods.review_kind.{finding['kind']}")
        st.code(f"{finding['n']}. {kind_label}: {finding['reason']}\n{finding['fix']}")
        if finding["fix"]:
            st.button(
                t("methods.use_wording"),
                key=f"methods-use-fix-{finding['n']}",
                on_click=_apply_survey_fix,
                args=(finding["n"], finding["fix"]),
            )
    exported_vi = anchors_vi if st.session_state.ui_language == "vi" else None
    st.download_button(
        t("methods.export_md"),
        export_markdown(survey_items, anchors_en, exported_vi),
        file_name="questionnaire.md",
        key="methods-export-md",
    )
    st.download_button(
        t("methods.export_csv"),
        export_csv(survey_items, scale_id, points),
        file_name="questionnaire.csv",
        key="methods-export-csv",
    )
    if st.button(t("methods.save_plan"), key="save-survey-plan"):
        if any(len(item["text"]) > 500 for item in survey_items):
            st.error(t("methods.survey_item_too_long"))
            return
        project.methods.survey = {
            "scale_id": scale_id,
            "points": points,
            "na": include_na,
            "items": survey_items,
            **(
                {"alpha": project.methods.survey["alpha"]}
                if isinstance(project.methods.survey.get("alpha"), (int, float))
                else {}
            ),
        }
        st.toast(t("methods.saved_confirmation"))


def render_methods_page(cfg: AppConfig, *, embedded: bool = False) -> None:
    """Render the page without creating a client or making calls on page load."""
    (st.subheader if embedded else st.title)(t("methods.title"))
    st.caption(t("methods.subtitle"))
    area, mode = _mode_picker()
    project = st.session_state.project
    with st.container(key=f"card-methods-{mode}"):
        if mode == "chooser":
            _chooser(project)
        elif mode == "tests":
            _test_chooser(project)
        elif mode == "power":
            _power(project, cfg)
        elif mode == "analysis":
            _analysis(project, cfg)
        elif mode == "survey":
            _survey(project, cfg)
        elif area == "plan":
            from mentor.ui.methods_plan import render_plan_mode

            render_plan_mode(project.methods, mode, cfg)
        else:
            from mentor.ui.methods_qual import render_qual_mode

            render_qual_mode(project.methods, cfg, mode)
