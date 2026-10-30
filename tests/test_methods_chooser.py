from itertools import product

from mentor.methods.chooser import recommend_approach, recommend_test
from mentor.methods.content import load_tests


def test_method_recommendations_follow_the_main_rules():
    assert recommend_approach({"aim": "experiences", "data": "words"}).approach == "qualitative"
    assert recommend_approach({"aim": "compare", "intervene": "yes"}).design_ids[0] == "randomised_experiment"
    mixed = recommend_approach({"aim": "describe", "data": "both"})
    assert mixed.approach == "mixed"
    assert "longitudinal_panel" not in recommend_approach({"time": "weeks"}).design_ids


def test_test_chooser_covers_the_full_input_product():
    ids = {item.id for item in load_tests()}
    for outcome, groups, paired, predictors, normal in product(
        ("continuous", "ordinal", "binary", "categorical", "count"),
        ("none", "one", "two", "three_plus"),
        (False, True),
        ("0", "1", "2_plus"),
        ("yes", "no", "unsure"),
    ):
        choice = recommend_test(outcome, groups, paired, predictors, normal)
        assert choice.test_id in ids
        assert choice.alternative_id in ids
        assert choice.posthoc_id is None or choice.posthoc_id in ids


def test_key_test_choice_cases():
    assert recommend_test("binary", "two", True, "0", "yes").test_id == "mcnemar"
    assert recommend_test("ordinal", "two", False, "0", "yes").test_id == "mann_whitney"
    assert recommend_test("binary", "two", False, "1", "yes").test_id == "binary_logistic_regression"


def test_explicit_test_choice_expectations():
    # Representative rows from the chooser decision table, covering distinct branches.
    cases = [
        ("continuous", "one", False, "0", "yes", "one_sample_t"),
        ("continuous", "two", False, "0", "yes", "independent_t"),
        ("continuous", "two", False, "0", "no", "mann_whitney"),
        ("continuous", "two", True, "0", "yes", "paired_t"),
        ("continuous", "two", True, "0", "no", "wilcoxon"),
        ("continuous", "three_plus", False, "0", "yes", "one_way_anova"),
        ("continuous", "three_plus", False, "0", "unsure", "welch_anova"),
        ("continuous", "three_plus", False, "0", "no", "kruskal_wallis"),
        ("continuous", "three_plus", True, "0", "yes", "one_way_anova"),
        ("continuous", "none", False, "0", "yes", "pearson"),
        ("continuous", "none", False, "0", "no", "spearman"),
        ("continuous", "none", False, "1", "yes", "pearson"),
        ("continuous", "none", False, "1", "no", "spearman"),
        ("continuous", "none", False, "2_plus", "yes", "multiple_linear_regression"),
        ("ordinal", "none", False, "0", "yes", "spearman"),
        ("ordinal", "two", False, "0", "yes", "mann_whitney"),
        ("ordinal", "two", True, "0", "yes", "wilcoxon"),
        ("ordinal", "three_plus", False, "0", "yes", "kruskal_wallis"),
        ("ordinal", "three_plus", True, "0", "yes", "kruskal_wallis"),
        ("binary", "two", True, "0", "yes", "mcnemar"),
        ("binary", "two", False, "0", "yes", "chi_square_independence"),
        ("binary", "none", False, "1", "yes", "binary_logistic_regression"),
        ("categorical", "one", False, "0", "yes", "chi_square_goodness"),
        ("count", "none", False, "0", "yes", "simple_linear_regression"),
        ("count", "two", False, "0", "yes", "mann_whitney"),
        ("count", "three_plus", False, "0", "yes", "kruskal_wallis"),
    ]
    for outcome, groups, paired, predictors, normal, expected in cases:
        assert recommend_test(outcome, groups, paired, predictors, normal).test_id == expected


def test_repeated_measures_and_count_models_are_flagged():
    assert (
        "repeated_measures_beyond_tool" in recommend_test("continuous", "three_plus", True, "0", "yes").notes
    )
    assert "count_models_beyond_tool" in recommend_test("count", "none", False, "0", "yes").notes
    assert "check_assumptions_in_analysis" in recommend_test("continuous", "two", False, "0", "unsure").notes


def test_method_designs_respect_intervention_existing_data_and_approach():
    without_intervention = recommend_approach({"aim": "compare", "data": "numbers", "intervene": "no"})
    assert "randomised_experiment" not in without_intervention.design_ids
    assert "quasi_experimental" not in without_intervention.design_ids
    assert all(
        item not in {"randomised_experiment", "quasi_experimental"}
        for item in without_intervention.design_ids
    )
    existing = recommend_approach({"aim": "experiences", "data": "words", "access": "existing_data"})
    assert existing.approach == "qualitative"
    assert all(
        item in {"interview_study", "phenomenology", "case_study", "grounded_theory", "ethnography"}
        for item in existing.design_ids
    )
    mixed = recommend_approach({"aim": "describe", "data": "both"})
    assert all(
        item in {"convergent_mixed", "explanatory_sequential", "exploratory_sequential"}
        for item in mixed.design_ids
    )
