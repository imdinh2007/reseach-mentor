import math
from io import BytesIO

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook
from scipy import stats
from scipy.stats import studentized_range

from mentor.methods.analysis import AnalysisError, format_p, infer_column_type, load_csv, load_xlsx
from mentor.methods.stats_tests import result_markdown, run_test


def test_csv_delimiters_encodings_and_types():
    frame = load_csv(b"id;score;group\n1;2;A\n2;3;A\n3;4;B\n")
    assert list(frame.columns) == ["id", "score", "group"]
    assert infer_column_type(frame.id, "id") == "id"
    assert infer_column_type(frame.score) == "likert"
    assert infer_column_type(frame.group) == "categorical"
    assert load_csv("name,city\nAndré,Montréal\n".encode("cp1252")).iloc[0, 0] == "André"
    assert load_csv("\ufeffname,city\nA,B\n".encode("utf-8")).columns.tolist() == ["name", "city"]


def test_generic_csv_keeps_literal_formula_prefixes_unchanged():
    frame = load_csv(b"a,b,c\n'-123,'=actual,=safe\n")
    assert frame.iloc[0].tolist() == ["'-123", "'=actual", "=safe"]


def test_xlsx_cached_formula_missing_and_duplicate_headers():
    book = Workbook()
    sheet = book.active
    sheet.append(["score", "score"])
    sheet.append([4, "=1+1"])
    output = BytesIO()
    book.save(output)
    frame = load_xlsx(output.getvalue())
    assert list(frame.columns) == ["score", "score_2"]
    assert pd.isna(frame.iloc[0, 1])


def test_p_format_and_demo_run():
    assert format_p(0.0009) == "< .001"
    assert format_p(0.032) == ".032"
    from pathlib import Path

    demo = load_csv(Path("data/methods/demo.csv").read_bytes())
    result = run_test("independent_t", demo, "post_score", "group")
    assert result.n > 100
    assert result.effect_label == "Cohen's d"
    assert "| Test | n | Statistic | df | p | Effect size |" in result_markdown(result)


def test_significant_omnibus_tests_include_their_follow_up_comparisons():
    frame = pd.DataFrame(
        {
            "score": [1.0, 1.1, 1.2, 5.0, 5.1, 5.2, 9.0, 9.1, 9.2],
            "group": ["A"] * 3 + ["B"] * 3 + ["C"] * 3,
        }
    )
    tukey = run_test("one_way_anova", frame, "score", "group")
    games_howell = run_test("welch_anova", frame, "score", "group")
    dunn = run_test("kruskal_wallis", frame, "score", "group")
    assert len(tukey.posthoc) == len(games_howell.posthoc) == len(dunn.posthoc) == 3
    assert {row["method"] for row in tukey.posthoc} == {"Tukey HSD"}
    assert {row["method"] for row in games_howell.posthoc} == {"Games–Howell"}
    assert {row["method"] for row in dunn.posthoc} == {"Dunn with Holm"}
    scipy_tukey = stats.tukey_hsd(*[frame.loc[frame.group == level, "score"] for level in "ABC"])
    assert tukey.posthoc[0]["difference"] == pytest.approx(scipy_tukey.statistic[0, 1])
    assert tukey.posthoc[0]["p_adjusted"] == pytest.approx(scipy_tukey.pvalue[0, 1])


def test_runnable_tests_match_scipy_small_fixtures():
    frame = pd.DataFrame({"a": [2, 3, 5, 7, 9], "b": [1, 4, 4, 6, 8], "group": ["A", "A", "B", "B", "B"]})
    paired = run_test("paired_t", frame, "a", second="b")
    expected = stats.ttest_rel(frame.a, frame.b)
    assert paired.statistic == pytest.approx(expected.statistic)
    independent = run_test("independent_t", frame, "a", "group")
    groups = [frame.loc[frame.group == name, "a"].to_numpy() for name in ("A", "B")]
    expected = stats.ttest_ind(*groups, equal_var=False)
    assert independent.statistic == pytest.approx(expected.statistic)
    assert independent.df == pytest.approx(expected.df)
    corr = run_test("pearson", frame, "a", second="b")
    assert corr.effect == pytest.approx(stats.pearsonr(frame.a, frame.b).statistic)
    rank = run_test("mann_whitney", frame, "a", "group")
    expected_rank = stats.mannwhitneyu(groups[0], groups[1], alternative="two-sided")
    assert rank.statistic == pytest.approx(expected_rank.statistic)
    paired_rank = run_test("wilcoxon", frame, "a", second="b")
    assert paired_rank.statistic == pytest.approx(stats.wilcoxon(frame.a, frame.b).statistic)
    one_sample = run_test("one_sample_t", frame, "a", test_value=3)
    assert one_sample.statistic == pytest.approx(stats.ttest_1samp(frame.a, 3).statistic)


def test_welch_df_epsilon_and_apa_output():
    frame = pd.DataFrame({"y": [1, 2, 3, 5, 8, 9, 12, 14], "g": ["A"] * 3 + ["B"] * 2 + ["C"] * 3})
    result = run_test("welch_anova", frame, "y", "g")
    groups = [frame.loc[frame.g == name, "y"].to_numpy() for name in ("A", "B", "C")]
    weights = np.array([len(x) / np.var(x, ddof=1) for x in groups])
    correction = sum(
        (1 - weight / weights.sum()) ** 2 / (len(x) - 1) for weight, x in zip(weights, groups, strict=True)
    )
    assert result.df[1] == pytest.approx((len(groups) ** 2 - 1) / (3 * correction))
    ranked = run_test("kruskal_wallis", frame, "y", "g")
    assert ranked.effect == pytest.approx(ranked.statistic / (len(frame) - 1))
    assert "F(" in result.template and "p =" in result.template
    assert (
        "[outcome]"
        in run_test(
            "independent_t", pd.DataFrame({"y": [1, 2, 4, 8], "g": ["a", "a", "b", "b"]}), "y", "g"
        ).template
    )


def test_regression_categorical_reference_complete_cases_and_limits():
    frame = pd.DataFrame(
        {
            "score": [2, 2, 2, 8, 8, 8, 4],
            "arm": ["Control"] * 3 + ["Treatment"] * 3 + ["Control"],
            "x": [1, 2, 3, 4, 5, 6, "bad"],
            "id": list(range(7)),
        }
    )
    result = run_test(
        "multiple_linear_regression", frame, "score", predictors=["arm"], column_types={"arm": "categorical"}
    )
    assert result.effect > 0.9
    assert "Control" in str(result.coefficients)
    numeric = run_test(
        "simple_linear_regression", frame, "score", predictors=["x"], column_types={"x": "numeric"}
    )
    assert numeric.n == 6
    with pytest.raises(AnalysisError):
        run_test("simple_linear_regression", frame, "score", predictors=["id"], column_types={"id": "id"})
    many = pd.DataFrame({"y": np.arange(60), "cat": [f"level-{i}" for i in range(60)]})
    with pytest.raises(AnalysisError):
        run_test(
            "simple_linear_regression", many, "y", predictors=["cat"], column_types={"cat": "categorical"}
        )


def test_zero_pairs_chi_square_shape_and_mcnemar_levels_are_safe():
    identical = pd.DataFrame({"a": [1, 2, 3], "b": [1, 2, 3]})
    with pytest.raises(AnalysisError):
        run_test("wilcoxon", identical, "a", second="b")
    no_change = pd.DataFrame({"before": ["no", "yes", "no"], "after": ["no", "yes", "no"]})
    with pytest.raises(AnalysisError):
        run_test("mcnemar", no_change, "before", second="after")
    mismatched = pd.DataFrame(
        {"before": ["no", "yes", "no", "yes"], "after": ["no", "yes", "maybe", "maybe"]}
    )
    with pytest.raises(AnalysisError):
        run_test("mcnemar", mismatched, "before", second="after")
    with pytest.raises(AnalysisError):
        run_test("chi_square_independence", pd.DataFrame({"a": ["x", "x"], "b": ["m", "n"]}), "a", second="b")


def test_xlsx_dimension_and_csv_row_column_caps_fail_before_materializing():
    book = Workbook()
    sheet = book.active
    sheet.append(["a"])
    sheet.append([1])
    sheet.append([2])
    output = BytesIO()
    book.save(output)
    with pytest.raises(AnalysisError):
        load_xlsx(output.getvalue(), max_rows=1)
    with pytest.raises(AnalysisError):
        load_csv(b"a,b\n1,2\n", max_columns=1)
    with pytest.raises(AnalysisError):
        load_csv(b"a\n1\n2\n", max_rows=1)
    assert load_csv(b"a\tb\n1\t2\n").shape == (1, 2)


def test_rank_categorical_and_mcnemar_tests_match_scipy():
    frame = pd.DataFrame({"x": [1, 2, 3, 4, 5, 6], "y": [1, 2, 2, 5, 4, 7]})
    spearman = run_test("spearman", frame, "x", second="y")
    assert spearman.statistic == pytest.approx(stats.spearmanr(frame.x, frame.y).statistic)
    categorical = pd.DataFrame({"a": ["x", "x", "y", "y", "y", "x"], "b": ["m", "n", "m", "n", "m", "m"]})
    result = run_test("chi_square_independence", categorical, "a", second="b")
    expected = stats.chi2_contingency(pd.crosstab(categorical.a, categorical.b), correction=False)
    assert result.statistic == pytest.approx(expected.statistic)
    fisher_frame = pd.DataFrame({"a": ["x"] * 4 + ["y"] * 4, "b": ["m", "m", "m", "n", "m", "n", "n", "n"]})
    fisher = run_test("fisher_exact", fisher_frame, "a", second="b")
    assert fisher.p == pytest.approx(stats.fisher_exact(pd.crosstab(fisher_frame.a, fisher_frame.b)).pvalue)
    paired_binary = pd.DataFrame(
        {"before": ["no", "no", "yes", "yes", "no"], "after": ["yes", "no", "no", "yes", "no"]}
    )
    mcnemar = run_test("mcnemar", paired_binary, "before", second="after")
    assert mcnemar.p == pytest.approx(stats.binomtest(1, 2, 0.5).pvalue)


def test_regression_coefficients_match_numpy_and_posthoc_values_match_scipy():
    frame = pd.DataFrame({"x": [1, 2, 3, 4, 5, 6], "y": [1.1, 2.4, 2.8, 4.5, 4.2, 6.4]})
    result = run_test("simple_linear_regression", frame, "y", predictors=["x"], column_types={"x": "numeric"})
    expected, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(frame)), frame.x]), frame.y, rcond=None)
    assert [row["coefficient"] for row in result.coefficients][1] == pytest.approx(expected[1])
    groups = [np.array([1.0, 1.1, 1.2]), np.array([3.0, 4.0, 5.0]), np.array([8.0, 9.0, 10.0])]
    data = pd.DataFrame({"y": np.concatenate(groups), "g": ["A"] * 3 + ["B"] * 3 + ["C"] * 3})
    games = run_test("welch_anova", data, "y", "g")
    first, second = groups[0], groups[1]
    se = np.sqrt((np.var(first, ddof=1) / len(first) + np.var(second, ddof=1) / len(second)) / 2)
    df = ((np.var(first, ddof=1) / len(first) + np.var(second, ddof=1) / len(second)) ** 2) / (
        (np.var(first, ddof=1) / len(first)) ** 2 / (len(first) - 1)
        + (np.var(second, ddof=1) / len(second)) ** 2 / (len(second) - 1)
    )
    q = abs(np.mean(first) - np.mean(second)) / se
    expected_p = studentized_range.sf(q, 3, df)
    assert games.posthoc[0]["p_adjusted"] == pytest.approx(expected_p)


def test_dunn_holm_matches_hand_rank_variance_and_apa_family_shapes():
    groups = [np.array([1, 2, 3]), np.array([5, 6, 7]), np.array([9, 10, 11])]
    frame = pd.DataFrame({"y": np.concatenate(groups), "g": ["A"] * 3 + ["B"] * 3 + ["C"] * 3})
    result = run_test("kruskal_wallis", frame, "y", "g")
    ranks = stats.rankdata(np.concatenate(groups))
    n = len(ranks)
    rank_variance = n * (n + 1) / 12
    mean_difference = ranks[:3].mean() - ranks[3:6].mean()
    z = mean_difference / np.sqrt(rank_variance * (1 / 3 + 1 / 3))
    raw_p = 2 * stats.norm.sf(abs(z))
    assert result.posthoc[0]["z"] == pytest.approx(z)
    assert result.posthoc[0]["p_adjusted"] == pytest.approx(min(1, 2 * raw_p))
    categorical = pd.DataFrame({"a": ["x", "x", "y", "y", "x", "y"], "b": ["m", "n", "m", "n", "m", "n"]})
    chi = run_test("chi_square_independence", categorical, "a", second="b")
    assert "χ²(" in chi.template and "p =" in chi.template
    correlation = run_test("pearson", pd.DataFrame({"x": [1, 2, 4, 5], "y": [5, 4, 2, 1]}), "x", second="y")
    assert "r(" in correlation.template and "95 % CI" in correlation.template
    assert "H(" in result.template


def test_constant_small_malformed_and_unzipped_caps_are_safe():
    with pytest.raises(AnalysisError):
        run_test("independent_t", pd.DataFrame({"y": [1, 1, 1, 2], "g": ["a", "a", "b", "b"]}), "y", "g")
    with pytest.raises(AnalysisError):
        run_test("pearson", pd.DataFrame({"x": [1, 2], "y": [2, 3]}), "x", second="y")
    with pytest.raises(AnalysisError):
        load_csv(b"not a valid delimiter table\n", max_columns=0)
    with pytest.raises(AnalysisError):
        load_csv(b"\x00\x01\x02")
    book = Workbook()
    book.active.append(["a"])
    output = BytesIO()
    book.save(output)
    with pytest.raises(AnalysisError):
        load_xlsx(output.getvalue(), max_unzipped_bytes=1)


def test_rank_effects_use_tie_corrected_normal_z_and_effective_n():
    groups = [np.array([1, 1, 2, 4]), np.array([2, 3, 3])]
    data = pd.DataFrame(
        {"score": np.concatenate(groups), "group": ["A"] * 4 + ["B"] * 3}
    )
    result = run_test("mann_whitney", data, "score", "group")
    pooled = np.concatenate(groups)
    _, counts = np.unique(pooled, return_counts=True)
    tie_term = sum(int(count**3 - count) for count in counts)
    n1, n2 = map(len, groups)
    variance = n1 * n2 / 12 * (n1 + n2 + 1 - tie_term / ((n1 + n2) * (n1 + n2 - 1)))
    z = (result.statistic - n1 * n2 / 2) / np.sqrt(variance)
    assert result.secondary_effect[1] == pytest.approx(z / np.sqrt(n1 + n2))

    pair = pd.DataFrame({"before": [4, 5, 3, 5, 2, 8], "after": [2, 5, 4, 3, 3, 7]})
    paired = run_test("wilcoxon", pair, "before", second="after")
    differences = pair.before.to_numpy() - pair.after.to_numpy()
    differences = differences[differences != 0]
    ranks = stats.rankdata(np.abs(differences))
    _, counts = np.unique(np.abs(differences), return_counts=True)
    tie_term = sum(int(count**3 - count) for count in counts)
    n = len(differences)
    variance = (n * (n + 1) * (2 * n + 1) - tie_term / 2) / 24
    z = (ranks[differences > 0].sum() - n * (n + 1) / 4) / np.sqrt(variance)
    assert paired.secondary_effect[1] == pytest.approx(z / np.sqrt(n))


def test_methods_regression_and_comparison_edge_guards(monkeypatch):
    with pytest.raises(AnalysisError):
        run_test(
            "welch_anova",
            pd.DataFrame({"y": [1, 1, 1, 3, 4, 5], "g": ["a"] * 3 + ["b"] * 3}),
            "y",
            "g",
        )
    with pytest.raises(AnalysisError):
        run_test(
            "multiple_linear_regression",
            pd.DataFrame({"y": [3] * 5, "x": range(5)}),
            "y",
            predictors=["x"],
        )
    with pytest.raises(AnalysisError):
        run_test(
            "simple_linear_regression",
            pd.DataFrame({"y": range(5), "x": [1, 2, np.inf, 4, 5]}),
            "y",
            predictors=["x"],
        )
    with pytest.raises(AnalysisError):
        run_test("chi_square_independence", pd.DataFrame({"x": ["a", "b"], "y": ["a", "b"]}), "x", second="x")

    frame = pd.DataFrame(
        {
            "y": np.arange(60),
            **{f"category_{column}": [f"level-{i % 20}" for i in range(60)] for column in range(3)},
        }
    )
    import mentor.methods.stats_tests as tests_module

    def should_not_encode(*args, **kwargs):
        raise AssertionError("get_dummies must not run for an oversized design")

    monkeypatch.setattr(tests_module.pd, "get_dummies", should_not_encode)
    with pytest.raises(AnalysisError):
        run_test(
            "simple_linear_regression",
            frame,
            "y",
            predictors=["category_0", "category_1", "category_2"],
            column_types={f"category_{i}": "categorical" for i in range(3)},
        )


def test_single_column_csv_and_evidence_sensitive_templates_and_one_sample_wilcoxon():
    assert load_csv(b"score\n1\n2\n3\n").shape == (3, 1)
    equal = pd.DataFrame({"y": [1, 5, 2, 4, 3, 5], "g": ["a", "a", "b", "b", "c", "c"]})
    not_significant = run_test("one_way_anova", equal, "y", "g")
    significant_frame = pd.DataFrame(
        {
            "y": [1, 1.1, 1.2, 2, 2.1, 2.2, 9, 9.1, 9.2],
            "g": ["a"] * 3 + ["b"] * 3 + ["c"] * 3,
        }
    )
    significant = run_test("one_way_anova", significant_frame, "y", "g")
    assert "did not differ significantly" in not_significant.template
    assert "differed across" in significant.template
    one_sample = run_test("wilcoxon", pd.DataFrame({"y": [1, 2, 4, 5, 6]}), "y", test_value=3)
    assert one_sample.n == 5 and "reference value" in one_sample.template


def test_runnable_tests_check_statistic_df_p_effect_and_standard_intervals():
    one = np.array([2.0, 3.0, 5.0, 7.0, 9.0])
    ref = np.array([1.0, 4.0, 4.0, 6.0, 8.0])
    paired_frame = pd.DataFrame({"x": one, "y": ref})
    result = run_test("one_sample_t", paired_frame, "x", test_value=3)
    expected = stats.ttest_1samp(one, 3)
    assert (result.statistic, result.df, result.p) == pytest.approx(
        (expected.statistic, len(one) - 1, expected.pvalue)
    )
    assert result.effect == pytest.approx((one.mean() - 3) / one.std(ddof=1))
    assert result.confidence_interval == pytest.approx(
        (expected.confidence_interval().low - 3, expected.confidence_interval().high - 3)
    )

    paired = run_test("paired_t", paired_frame, "x", second="y")
    paired_scipy = stats.ttest_rel(one, ref)
    differences = one - ref
    assert (paired.statistic, paired.df, paired.p) == pytest.approx(
        (paired_scipy.statistic, len(one) - 1, paired_scipy.pvalue)
    )
    assert paired.effect == pytest.approx(differences.mean() / differences.std(ddof=1))
    assert paired.confidence_interval == pytest.approx(
        (paired_scipy.confidence_interval().low, paired_scipy.confidence_interval().high)
    )

    group_frame = pd.DataFrame({"y": [1, 2, 4, 5, 8, 10, 12, 14], "g": ["a"] * 4 + ["b"] * 4})
    samples = [group_frame.loc[group_frame.g == name, "y"].to_numpy() for name in ("a", "b")]
    independent = run_test("independent_t", group_frame, "y", "g")
    independent_scipy = stats.ttest_ind(*samples, equal_var=False)
    pooled = np.sqrt(sum((len(x) - 1) * np.var(x, ddof=1) for x in samples) / (len(group_frame) - 2))
    assert (independent.statistic, independent.df, independent.p) == pytest.approx(
        (independent_scipy.statistic, independent_scipy.df, independent_scipy.pvalue)
    )
    assert independent.effect == pytest.approx((samples[0].mean() - samples[1].mean()) / pooled)
    assert independent.confidence_interval == pytest.approx(
        (independent_scipy.confidence_interval().low, independent_scipy.confidence_interval().high)
    )

    for test_id, expected_test, expected_effect in (
        ("mann_whitney", stats.mannwhitneyu(*samples, alternative="two-sided"),
         lambda test: 2 * test.statistic / (len(samples[0]) * len(samples[1])) - 1),
        ("one_way_anova", stats.f_oneway(*samples), lambda test: test.statistic / (test.statistic + 6)),
        ("welch_anova", stats.f_oneway(*samples, equal_var=False), lambda test: np.nan),
        ("kruskal_wallis", stats.kruskal(*samples), lambda test: test.statistic / 7),
    ):
        current = run_test(test_id, group_frame, "y", "g")
        assert current.statistic == pytest.approx(expected_test.statistic)
        assert current.p == pytest.approx(expected_test.pvalue)
        if test_id == "mann_whitney":
            assert current.df is None
            assert current.effect == pytest.approx(expected_effect(expected_test))
        elif test_id == "one_way_anova":
            assert current.df == (1, 6)
            assert current.effect == pytest.approx(expected_effect(expected_test))
        elif test_id == "welch_anova":
            assert current.df[0] == 1 and current.df[1] > 1
            assert 0 <= current.effect <= 1
        else:
            assert current.df == 1
            assert current.effect == pytest.approx(expected_effect(expected_test))

    correlation_frame = pd.DataFrame({"x": [1, 2, 3, 4, 5], "y": [2, 1, 4, 3, 7]})
    for test_id, expected_test in (
        ("pearson", stats.pearsonr(correlation_frame.x, correlation_frame.y)),
        ("spearman", stats.spearmanr(correlation_frame.x, correlation_frame.y)),
    ):
        current = run_test(test_id, correlation_frame, "x", second="y")
        assert (current.statistic, current.df, current.p, current.effect) == pytest.approx(
            (expected_test.statistic, 3, expected_test.pvalue, expected_test.statistic)
        )
        if test_id == "pearson":
            assert current.confidence_interval == pytest.approx(
                (expected_test.confidence_interval().low, expected_test.confidence_interval().high)
            )

    categorical = pd.DataFrame(
        {"a": ["x"] * 5 + ["y"] * 5, "b": ["m"] * 4 + ["n"] + ["m"] + ["n"] * 4}
    )
    observed = pd.crosstab(categorical.a, categorical.b).to_numpy()
    chi_expected = stats.chi2_contingency(observed, correction=False)
    chi = run_test("chi_square_independence", categorical, "a", second="b")
    assert (chi.statistic, chi.df, chi.p) == pytest.approx(
        (chi_expected.statistic, chi_expected.dof, chi_expected.pvalue)
    )
    assert chi.effect == pytest.approx(np.sqrt(chi.statistic / chi.n))

    fit = run_test("chi_square_goodness", pd.DataFrame({"category": ["a"] * 4 + ["b"] * 6}), "category")
    fit_expected = stats.chisquare([4, 6])
    assert (fit.statistic, fit.df, fit.p) == pytest.approx(
        (fit_expected.statistic, 1, fit_expected.pvalue)
    )
    assert fit.effect == pytest.approx(np.sqrt(fit.statistic / 10))

    binary = pd.DataFrame({"a": ["x"] * 5 + ["y"] * 5, "b": ["m"] * 5 + ["n"] * 5})
    fish = run_test("fisher_exact", binary, "a", second="b")
    fish_expected = stats.fisher_exact(pd.crosstab(binary.a, binary.b))
    assert fish.statistic is None
    assert fish.effect_note == "infinite"
    assert fish.p == pytest.approx(fish_expected.pvalue)
    assert fish.effect == pytest.approx(fish_expected.statistic)

    transition = pd.DataFrame(
        {
            "before": ["no", "no", "yes", "yes", "no"],
            "after": ["yes", "yes", "yes", "yes", "no"],
        }
    )
    mcnemar = run_test("mcnemar", transition, "before", second="after")
    exact = stats.binomtest(0, 2, 0.5)
    assert mcnemar.statistic == pytest.approx(0)
    assert mcnemar.df is None and mcnemar.p == pytest.approx(exact.pvalue)
    assert math.isinf(mcnemar.effect)

    regression_frame = pd.DataFrame(
        {"x": [1, 2, 3, 4, 5, 6], "y": [1.1, 2.4, 2.8, 4.5, 4.2, 6.4]}
    )
    regression = run_test(
        "simple_linear_regression",
        regression_frame,
        "y",
        predictors=["x"],
        column_types={"x": "numeric"},
    )
    simple = stats.linregress(regression_frame.x, regression_frame.y)
    expected_f = simple.rvalue**2 / (1 - simple.rvalue**2) * (len(regression_frame) - 2)
    assert regression.model_f[0] == pytest.approx(expected_f)
    assert regression.model_f[1] == pytest.approx(simple.pvalue)
    assert regression.model_f[2:] == (1, len(regression_frame) - 2)
    assert regression.effect == pytest.approx(simple.rvalue**2)
    slope_row = regression.coefficients[1]
    assert slope_row["coefficient"] == pytest.approx(simple.slope)
    assert slope_row["p"] == pytest.approx(simple.pvalue)
    margin = stats.t.ppf(0.975, len(regression_frame) - 2) * simple.stderr
    assert (slope_row["ci_low"], slope_row["ci_high"]) == pytest.approx(
        (simple.slope - margin, simple.slope + margin)
    )


def test_all_missing_single_observation_zero_cells_and_rank_ties_are_safe():
    with pytest.raises(AnalysisError):
        run_test("independent_t", pd.DataFrame({"y": [None, None], "g": ["A", "B"]}), "y", "g")
    with pytest.raises(AnalysisError):
        run_test("independent_t", pd.DataFrame({"y": [1, 2, 3], "g": ["A", "B", "B"]}), "y", "g")
    sparse = pd.DataFrame({"a": ["x"] * 10 + ["y"] * 10, "b": ["m"] * 10 + ["m"] * 5 + ["n"] * 5})
    chi = run_test("chi_square_independence", sparse, "a", second="b")
    assert "zero_cells_fisher" in chi.warnings
    ties = run_test("spearman", pd.DataFrame({"x": [1, 1, 2, 3], "y": [2, 3, 3, 4]}), "x", second="y")
    assert "ties_present" in ties.warnings


def test_collinear_and_expanded_regression_designs_are_rejected(monkeypatch):
    frame = pd.DataFrame({"y": [1, 2, 4, 3, 5, 7], "x": [1, 2, 3, 4, 5, 6], "twice": [2, 4, 6, 8, 10, 12]})
    with pytest.raises(AnalysisError):
        run_test(
            "multiple_linear_regression",
            frame,
            "y",
            predictors=["x", "twice"],
            column_types={"x": "numeric", "twice": "numeric"},
        )
    wide = pd.DataFrame({"y": np.arange(70)})
    types = {}
    for index in range(4):
        column = f"cat_{index}"
        wide[column] = pd.Categorical(
            [f"L{row % 14}" for row in range(70)],
            categories=[f"L{level}" for level in range(40)],
        )
        types[column] = "categorical"
    monkeypatch.setattr(pd, "get_dummies", lambda *args, **kwargs: pytest.fail("allocated before guard"))
    with pytest.raises(AnalysisError, match="design_too_large"):
        run_test("multiple_linear_regression", wide, "y", predictors=list(types), column_types=types)


def test_wilcoxon_tie_variance_uses_half_tie_term_and_all_equal_effect_is_one():
    frame = pd.DataFrame({"before": [2, 3, 4, 5, 6], "after": [1, 2, 3, 4, 5]})
    result = run_test("wilcoxon", frame, "before", second="after")
    n = 5
    tie_term = n**3 - n
    variance = (n * (n + 1) * (2 * n + 1) - tie_term / 2) / 24
    z = (n * (n + 1) / 2 - n * (n + 1) / 4) / np.sqrt(variance)
    assert result.secondary_effect[1] == pytest.approx(z / np.sqrt(n))
    assert result.secondary_effect[1] == pytest.approx(1.0)


def test_fisher_infinite_odds_ratio_uses_none_statistic_and_round_trips():
    from mentor.models import Project

    frame = pd.DataFrame({"a": ["x"] * 4 + ["y"] * 4, "b": ["m"] * 4 + ["n"] * 4})
    result = run_test("fisher_exact", frame, "a", second="b")
    assert result.statistic is None
    assert result.effect_note == "infinite"
    assert "∞ (zero cell)" in result.template
    project = Project.new("test")
    project.methods.results.append(
        {"test_id": result.test_id, "n": result.n, "statistic": None, "df": "", "p": result.p,
         "effect": None, "effect_note": "infinite"}
    )
    restored = Project.from_dict(project.to_dict())
    assert restored.methods.results[-1]["statistic"] is None
    assert restored.methods.results[-1]["effect"] is None
    assert restored.methods.results[-1]["effect_note"] == "infinite"


def test_assumption_results_keep_labels_after_missing_outcomes():
    from mentor.methods.analysis import check_group_assumptions

    frame = pd.DataFrame({"y": [None, None, 1, 2, 3], "group": ["empty", "empty", "seen", "seen", "seen"]})
    checks = check_group_assumptions(frame, "y", "group")
    assert checks == [
        {"group": "empty", "n": 0, "shapiro_p": None, "note": "unavailable"},
        {"group": "seen", "n": 3, "shapiro_p": pytest.approx(1.0), "note": ""},
    ]


def test_paired_t_template_reports_both_measurement_means_and_sd():
    result = run_test("paired_t", pd.DataFrame({"a": [1, 2, 4, 8], "b": [2, 4, 5, 6]}), "a", second="b")
    assert "time 1 (M = 3.75, SD = 3.10)" in result.template
    assert "time 2 (M = 4.25, SD = 1.71)" in result.template


def test_effect_size_words_are_measure_specific_and_never_applied_to_odds_ratios():
    from mentor.methods.stats_tests import _effect_size_word

    assert _effect_size_word(1.0, "odds ratio") == ""
    assert _effect_size_word(0.01, "R²") == "negligible"
    assert _effect_size_word(0.3, "r") == "medium"
    assert _effect_size_word(0.14, "ω²") == "large"


def test_mcnemar_uses_paired_proportion_change_reading_in_both_languages():
    from mentor.i18n import translate

    frame = pd.DataFrame({"before": ["n", "n", "y", "y"] * 8,
                          "after": ["y", "n", "y", "n"] * 8})
    result = run_test("mcnemar", frame, "before", second="after")
    assert result.reading_key == "methods.reading.mcnemar"
    english = translate(
        "en", result.reading_key, change_state="changed significantly", alpha=".05", value="1.00"
    )
    vietnamese = translate(
        "vi", result.reading_key, change_state="thay đổi", alpha=".05", value="1.00"
    )
    assert "association" not in english
    assert "paired measurements" in english
    assert "phép đo ghép cặp" in vietnamese
