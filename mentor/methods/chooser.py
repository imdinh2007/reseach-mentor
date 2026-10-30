"""Small, explicit rule tables for method and statistical-test suggestions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Recommendation:
    approach: str
    design_ids: list[str]
    why_keys: list[str]


@dataclass(frozen=True)
class TestChoice:
    test_id: str
    alternative_id: str
    posthoc_id: str | None
    notes: tuple[str, ...] = ()


def recommend_approach(answers: dict[str, str]) -> Recommendation:
    """Return a documented heuristic recommendation; students still choose their design."""
    aim = answers.get("aim", "describe")
    data = answers.get("data", "numbers")
    time = answers.get("time", "weeks")
    access = answers.get("access", "small")
    intervene = answers.get("intervene", "no")
    why: list[str] = []
    if aim in {"experiences", "process_case"} and data == "words":
        approach = "qualitative"
        ids = (
            ["interview_study", "phenomenology", "case_study"]
            if aim == "experiences"
            else ["case_study", "grounded_theory", "ethnography"]
        )
        why.append("aim_experiences")
    elif (
        data == "both"
        or (aim in {"experiences", "process_case"} and data == "numbers")
        or (aim in {"describe", "compare", "relate", "predict"} and data == "words")
    ):
        approach, ids = "mixed", ["convergent_mixed", "explanatory_sequential", "exploratory_sequential"]
        why.append("combine_data_types")
    elif aim == "compare" and intervene == "yes":
        approach = "quantitative"
        ids = ["randomised_experiment", "quasi_experimental", "single_group_pre_post"]
        why.append("intervention_comparison")
    elif access == "existing_data":
        approach, ids = "quantitative", ["secondary_data", "correlational", "longitudinal_panel"]
        why.append("existing_data")
    elif aim in {"relate", "predict"}:
        approach, ids = "quantitative", ["correlational", "cross_sectional", "secondary_data"]
        why.append("relationships_or_prediction")
    elif aim == "compare":
        approach, ids = "quantitative", ["quasi_experimental", "cross_sectional", "randomised_experiment"]
        why.append("group_comparison")
    else:
        approach, ids = "quantitative", ["descriptive_survey", "cross_sectional", "secondary_data"]
        why.append("describe_pattern")
    if time == "weeks":
        ids = [item for item in ids if item not in {"longitudinal_panel"}]
        why.append("short_timeline")
    if intervene != "yes":
        ids = [item for item in ids if item not in {"randomised_experiment", "quasi_experimental"}]
    if access == "existing_data" and approach == "quantitative" and "secondary_data" not in ids:
        ids[-1:] = ["secondary_data"]
    designs_by_approach = {
        "quantitative": [
            "descriptive_survey",
            "cross_sectional",
            "correlational",
            "secondary_data",
            "single_group_pre_post",
            "longitudinal_panel",
            "randomised_experiment",
            "quasi_experimental",
        ],
        "qualitative": ["interview_study", "phenomenology", "case_study", "grounded_theory", "ethnography"],
        "mixed": ["convergent_mixed", "explanatory_sequential", "exploratory_sequential"],
    }
    ids = [item for item in ids if item in designs_by_approach[approach]]
    for item in designs_by_approach[approach]:
        if len(ids) >= 3:
            break
        if item in {"randomised_experiment", "quasi_experimental"} and intervene != "yes":
            continue
        if item not in ids:
            ids.append(item)
    return Recommendation(approach, ids[:3], why)


def recommend_test(outcome: str, groups: str, paired: bool, predictors: str, normal: str) -> TestChoice:
    """Use this ordered decision table to map every valid input combination.

    Each branch is one table row: outcome/design structure first, then distribution choice.
    """
    notes: list[str] = []
    if outcome == "count":  # Count models need Poisson/negative-binomial regression.
        notes.append("count_models_beyond_tool")
        if groups == "none":
            return TestChoice(
                "multiple_linear_regression" if predictors == "2_plus" else "simple_linear_regression",
                "multiple_linear_regression" if predictors == "2_plus" else "simple_linear_regression",
                None,
                tuple(notes),
            )
        if groups == "three_plus":
            return TestChoice("kruskal_wallis", "one_way_anova", "dunn_holm", tuple(notes))
        if groups == "two" and paired:
            return TestChoice("wilcoxon", "paired_t", None, tuple(notes))
        if groups == "two":
            return TestChoice("mann_whitney", "independent_t", None, tuple(notes))
        return TestChoice("one_sample_t", "wilcoxon", None, tuple(notes))
    if outcome == "continuous" and groups == "one":  # One sample against a user-entered test value.
        notes = (
            ("test_value_required", "check_assumptions_in_analysis")
            if normal == "unsure"
            else ("test_value_required",)
        )
        return TestChoice("one_sample_t", "wilcoxon", None, notes)
    if (
        outcome == "continuous" and groups == "none" and predictors == "0"
    ):  # Association between two measures.
        test_id = "spearman" if normal == "no" else "pearson"
        alternative = "pearson" if normal == "no" else "spearman"
        notes = ["simple_regression_predictive_form"]
        if normal == "unsure":
            notes.append("check_assumptions_in_analysis")
        return TestChoice(test_id, alternative, None, tuple(notes))
    if outcome == "continuous" and groups == "none" and predictors == "1":
        # A single measured predictor is a bivariate association; regression is its predictive form.
        correlation_test = "spearman" if normal == "no" else "pearson"
        return TestChoice(
            correlation_test,
            "pearson" if correlation_test == "spearman" else "spearman",
            None,
            ("simple_regression_predictive_form",),
        )
    if (
        outcome == "continuous" and groups == "none" and predictors == "2_plus"
    ):  # Multiple predictors require a model.
        return TestChoice("multiple_linear_regression", "multiple_linear_regression", None)
    if outcome == "continuous" and groups == "two" and paired:  # Two repeated measurements.
        notes = ("check_assumptions_in_analysis",) if normal == "unsure" else ()
        return TestChoice(
            "wilcoxon" if normal == "no" else "paired_t",
            "paired_t" if normal == "no" else "wilcoxon",
            None,
            notes,
        )
    if outcome == "continuous" and groups == "two":  # Two independent groups; Welch is default.
        notes = ("check_assumptions_in_analysis",) if normal == "unsure" else ()
        return TestChoice(
            "mann_whitney" if normal == "no" else "independent_t",
            "independent_t" if normal == "no" else "mann_whitney",
            None,
            notes,
        )
    if (
        outcome == "continuous" and groups == "three_plus" and paired
    ):  # Repeated-measures omnibus tests are outside this tool.
        notes = ["repeated_measures_beyond_tool"]
        if normal == "unsure":
            notes.append("check_assumptions_in_analysis")
        return TestChoice(
            "kruskal_wallis" if normal == "no" else "one_way_anova",
            "one_way_anova" if normal == "no" else "kruskal_wallis",
            None,
            tuple(notes),
        )
    if outcome == "continuous" and groups == "three_plus" and normal == "no":  # Independent rank comparison.
        return TestChoice("kruskal_wallis", "kruskal_wallis", "dunn_holm")
    if (
        outcome == "continuous" and groups == "three_plus"
    ):  # Independent parametric comparison; unsure defaults to Welch.
        return TestChoice(
            "welch_anova" if normal == "unsure" else "one_way_anova",
            "kruskal_wallis",
            "games_howell" if normal == "unsure" else "tukey_hsd",
            ("check_assumptions_in_analysis",) if normal == "unsure" else (),
        )
    if outcome == "ordinal" and groups == "none":  # Ordinal association uses Spearman.
        return TestChoice("spearman", "spearman", None)
    if outcome == "ordinal" and groups == "three_plus" and paired:  # Friedman is beyond this tool.
        return TestChoice("kruskal_wallis", "kruskal_wallis", "dunn_holm", ("repeated_measures_beyond_tool",))
    if outcome == "ordinal" and groups == "three_plus":  # Independent ordinal groups use ranks.
        return TestChoice("kruskal_wallis", "kruskal_wallis", "dunn_holm")
    if outcome == "ordinal" and paired:  # Two paired ordinal conditions.
        return TestChoice("wilcoxon", "wilcoxon", None)
    if outcome == "ordinal" and groups == "one":  # One ordinal group versus a reference value.
        return TestChoice("wilcoxon", "wilcoxon", None, ("test_value_required",))
    if outcome == "ordinal":  # Two independent ordinal groups.
        return TestChoice("mann_whitney", "mann_whitney", None)
    if outcome == "binary" and paired:  # Paired binary outcomes.
        return TestChoice("mcnemar", "mcnemar", None)
    if outcome == "binary" and predictors in {"1", "2_plus"}:  # Binary prediction is explained only.
        return TestChoice(
            "binary_logistic_regression", "binary_logistic_regression", None, ("logistic_not_runnable",)
        )
    if outcome in {"binary", "categorical"} and groups in {"two", "three_plus"}:  # Categorical association.
        return TestChoice("chi_square_independence", "fisher_exact", None, ("fisher_if_expected_small",))
    if outcome in {"binary", "categorical"}:  # One categorical variable against expected proportions.
        return TestChoice("chi_square_goodness", "chi_square_goodness", None)
    return TestChoice("spearman", "spearman", None)
