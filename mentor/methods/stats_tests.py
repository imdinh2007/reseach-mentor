"""Safe local execution for common quantitative tests."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import rankdata, studentized_range

from mentor.methods.analysis import AnalysisError, format_p


@dataclass(frozen=True)
class TestResult:
    test_id: str
    statistic: float | None
    p: float
    df: float | tuple[float, float] | None
    n: int
    effect: float
    effect_label: str
    template: str
    warnings: tuple[str, ...] = ()
    secondary_effect: tuple[str, float] | None = None
    posthoc: list[dict[str, object]] = field(default_factory=list)
    estimate_label: str = ""
    estimate: float | None = None
    confidence_interval: tuple[float, float] | None = None
    coefficients: list[dict[str, object]] = field(default_factory=list)
    model_f: tuple[float, float, int, int] | None = None
    reading_key: str = "methods.reading.generic"
    reading_params: dict[str, object] = field(default_factory=dict)
    adjusted_r2: float | None = None
    n_dropped: int = 0
    effect_note: str = ""


def _posthoc(
    test_id: str, samples: list[np.ndarray], names: list[object], alpha: float
) -> list[dict[str, object]]:
    """Run the planned follow-up comparisons for a significant omnibus test."""
    if test_id == "one_way_anova":
        result = stats.tukey_hsd(*samples)
        intervals = result.confidence_interval(confidence_level=1 - alpha)
        return [
            {
                "group_1": str(names[i]),
                "group_2": str(names[j]),
                "difference": float(result.statistic[i, j]),
                "p_adjusted": float(result.pvalue[i, j]),
                "ci_low": float(intervals.low[i, j]),
                "ci_high": float(intervals.high[i, j]),
                "method": "Tukey HSD",
            }
            for i, j in combinations(range(len(samples)), 2)
        ]
    if test_id == "welch_anova":
        rows = []
        for i, j in combinations(range(len(samples)), 2):
            first, second = samples[i], samples[j]
            var_first, var_second = np.var(first, ddof=1), np.var(second, ddof=1)
            v1, v2 = var_first / len(first), var_second / len(second)
            denominator = v1**2 / (len(first) - 1) + v2**2 / (len(second) - 1)
            if denominator == 0 or v1 + v2 == 0:
                raise AnalysisError("methods.constant_or_small")
            df = (v1 + v2) ** 2 / denominator
            standard_error = math.sqrt((v1 + v2) / 2)
            difference = float(np.mean(first) - np.mean(second))
            q_value = abs(difference) / standard_error
            critical = studentized_range.ppf(1 - alpha, len(samples), df)
            margin = critical * standard_error
            rows.append(
                {
                    "group_1": str(names[i]),
                    "group_2": str(names[j]),
                    "difference": difference,
                    "p_adjusted": float(studentized_range.sf(q_value, len(samples), df)),
                    "ci_low": difference - margin,
                    "ci_high": difference + margin,
                    "method": "Games–Howell",
                }
            )
        return rows
    # Dunn's pairwise rank comparisons use the pooled rank variance and Holm correction.
    pooled = np.concatenate(samples)
    ranks = rankdata(pooled)
    counts = [len(sample) for sample in samples]
    rank_means = []
    offset = 0
    for count in counts:
        rank_means.append(float(np.mean(ranks[offset : offset + count])))
        offset += count
    _, tie_counts = np.unique(pooled, return_counts=True)
    n = len(pooled)
    tie_term = sum(int(count**3 - count) for count in tie_counts)
    rank_variance = n * (n + 1) / 12 - tie_term / (12 * (n - 1))
    comparisons = []
    for i, j in combinations(range(len(samples)), 2):
        se = math.sqrt(rank_variance * (1 / counts[i] + 1 / counts[j]))
        z_value = (rank_means[i] - rank_means[j]) / se
        comparisons.append(
            {
                "group_1": str(names[i]),
                "group_2": str(names[j]),
                "rank_difference": rank_means[i] - rank_means[j],
                "z": z_value,
                "p_raw": float(2 * stats.norm.sf(abs(z_value))),
                "method": "Dunn with Holm",
            }
        )
    ordered = sorted(range(len(comparisons)), key=lambda index: comparisons[index]["p_raw"])
    previous = 0.0
    for rank, index in enumerate(ordered):
        adjusted = min(1.0, (len(ordered) - rank) * comparisons[index]["p_raw"])
        comparisons[index]["p_adjusted"] = max(previous, adjusted)
        previous = comparisons[index]["p_adjusted"]
    return comparisons


def _numeric_pair(frame: pd.DataFrame, first: str, second: str) -> tuple[np.ndarray, np.ndarray]:
    if first not in frame or second not in frame:
        raise AnalysisError("methods.wrong_column")
    pair = frame[[first, second]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(pair) < 3:
        raise AnalysisError("methods.constant_or_small")
    a, b = pair[first].to_numpy(float), pair[second].to_numpy(float)
    if not np.isfinite(a).all() or not np.isfinite(b).all() or np.var(a) == 0 or np.var(b) == 0:
        raise AnalysisError("methods.constant_or_small")
    return a, b


def result_markdown(result: TestResult) -> str:
    """Return a compact, copyable Markdown summary without any raw dataset labels."""
    headers = ("Test", "n", "Statistic", "df", "p", "Effect size")
    values = (
        result.test_id,
        str(result.n),
        "∞ (zero cell)" if result.statistic is None else f"{result.statistic:.2f}",
        str(result.df) if result.df is not None else "—",
        format_p(result.p),
        f"{result.effect_label} = {result.effect:.2f}",
    )
    return (
        "| "
        + " | ".join(headers)
        + " |\n| "
        + " | ".join("---" for _ in headers)
        + " |\n| "
        + " | ".join(values)
        + " |"
    )


def _regression(
    frame: pd.DataFrame, outcome: str, predictors: list[str], column_types: dict[str, str] | None = None
):
    """Fit a bounded OLS model after coercion and complete-case selection."""
    if not predictors or any(column not in frame for column in [outcome, *predictors]):
        raise AnalysisError("methods.wrong_column")
    kinds = column_types or {}
    if any(kinds.get(column) == "id" for column in predictors):
        raise AnalysisError("methods.id_predictor")
    raw = frame[[outcome, *predictors]].copy()
    y = pd.to_numeric(raw[outcome], errors="coerce")
    predictors_frame = pd.DataFrame(index=raw.index)
    categorical = []
    references = {}
    for column in predictors:
        kind = kinds.get(column, "categorical")
        if kind in {"numeric", "likert"}:
            predictors_frame[column] = pd.to_numeric(raw[column], errors="coerce")
        elif kind == "id":
            raise AnalysisError("methods.id_predictor")
        else:
            predictors_frame[column] = raw[column].astype("category")
            categorical.append(column)
    complete = y.notna() & predictors_frame.notna().all(axis=1)
    y = y[complete].to_numpy(float)
    predictors_frame = predictors_frame.loc[complete]
    if len(y) < 3 or not np.isfinite(y).all() or np.var(y, ddof=1) <= 0:
        raise AnalysisError("methods.constant_or_small")
    expanded_width = 0
    for column in categorical:
        predictors_frame[column] = predictors_frame[column].cat.remove_unused_categories()
        levels = predictors_frame[column].nunique()
        if levels > 20:
            raise AnalysisError("methods.regression_levels")
        if levels < 2:
            raise AnalysisError("methods.regression_rank")
        references[column] = str(predictors_frame[column].cat.categories[0])
        expanded_width += levels - 1
    expanded_width += len(predictors) - len(categorical)
    if expanded_width > 50:
        raise AnalysisError("methods.regression_design_too_large")
    encoded = pd.get_dummies(predictors_frame, columns=categorical, drop_first=True, dtype=float).astype(
        float
    )
    design = np.column_stack([np.ones(len(encoded)), encoded.to_numpy(float)])
    if len(y) <= design.shape[1] or np.linalg.matrix_rank(design) < design.shape[1]:
        raise AnalysisError("methods.regression_rank")
    try:
        coefficients, _, _, _ = np.linalg.lstsq(design, y, rcond=None)
        covariance_base = np.linalg.inv(design.T @ design)
    except np.linalg.LinAlgError as exc:
        raise AnalysisError("methods.regression_rank") from exc
    residual = y - design @ coefficients
    df = len(y) - design.shape[1]
    variance = float(residual @ residual / df)
    if variance <= 0:
        raise AnalysisError("methods.regression_zero_residual")
    standard_errors = np.sqrt(np.diag(variance * covariance_base))
    t_values = coefficients / standard_errors
    p_values = 2 * stats.t.sf(np.abs(t_values), df)
    critical = float(stats.t.ppf(0.975, df))
    names = ["Intercept", *[str(name) for name in encoded.columns]]
    for column, reference in references.items():
        names = [name.replace(f"{column}_", f"{column} (vs {reference}) = ") for name in names]
    rows = []
    for index, name in enumerate(names):
        margin = critical * standard_errors[index]
        rows.append(
            {
                "predictor": name,
                "coefficient": float(coefficients[index]),
                "se": float(standard_errors[index]),
                "t": float(t_values[index]),
                "p": float(p_values[index]),
                "ci_low": float(coefficients[index] - margin),
                "ci_high": float(coefficients[index] + margin),
            }
        )
    total = float(np.sum((y - np.mean(y)) ** 2))
    residual_ss = float(residual @ residual)
    r_squared = 1 - residual_ss / total if total else 0.0
    adjusted = 1 - (1 - r_squared) * (len(y) - 1) / df
    model_df = design.shape[1] - 1
    f_stat = ((total - residual_ss) / model_df) / variance
    f_p = float(stats.f.sf(f_stat, model_df, df))
    first = next((i for i, name in enumerate(names) if name != "Intercept"), 1)
    return (
        float(coefficients[first]),
        float(t_values[first]),
        float(p_values[first]),
        r_squared,
        len(y),
        (
            float(coefficients[first] - critical * standard_errors[first]),
            float(coefficients[first] + critical * standard_errors[first]),
        ),
        rows,
        (float(f_stat), f_p, model_df, df),
        float(adjusted),
        residual,
    )


def _run_test(
    test_id: str,
    frame: pd.DataFrame,
    outcome: str,
    group: str | None = None,
    alpha: float = 0.05,
    second: str | None = None,
    predictors: list[str] | None = None,
    test_value: float = 0,
    column_types: dict[str, str] | None = None,
) -> TestResult:
    """Run a test on complete cases and return numbers plus a fill-in report line."""
    if not math.isfinite(float(alpha)) or not 0 < alpha < 1 or not math.isfinite(float(test_value)):
        raise AnalysisError("methods.constant_or_small")
    _validate_sample(frame, outcome, group, second, test_id)
    warnings: list[str] = []
    secondary_effect: tuple[str, float] | None = None
    posthoc_rows: list[dict[str, object]] = []
    estimate_label = ""
    estimate = None
    confidence_interval = None
    coefficient_rows: list[dict[str, object]] = []
    model_f = None
    adjusted_r2 = None
    reading_params: dict[str, object] = {}
    if test_id in {"paired_t", "wilcoxon", "pearson", "spearman"}:
        if second is None and test_id == "wilcoxon":
            raw = pd.to_numeric(frame[outcome], errors="coerce").dropna().to_numpy(float)
            if not np.isfinite(raw).all() or len(raw) < 3 or np.var(raw, ddof=1) == 0:
                raise AnalysisError("methods.constant_or_small")
            a, b = raw, np.full(len(raw), float(test_value))
        elif second is None:
            raise AnalysisError("methods.two_columns_required")
        else:
            a, b = _numeric_pair(frame, outcome, second)
        if test_id == "paired_t":
            result = stats.ttest_rel(a, b)
            difference = a - b
            if np.var(difference, ddof=1) == 0:
                raise AnalysisError("methods.constant_or_small")
            effect = float(np.mean(difference) / np.std(difference, ddof=1))
            stat, p, df, label = float(result.statistic), float(result.pvalue), len(a) - 1, "Cohen's d_z"
            estimate_label, estimate = "mean difference", float(np.mean(difference))
            reading_params.update(
                comparison="higher" if estimate > 0 else "lower" if estimate < 0 else "similar",
                difference=f"{abs(estimate):.2f}",
            )
            reading_params["higher_group"] = (
                "methods.reading.first_measurement"
                if estimate > 0
                else "methods.reading.second_measurement"
            )
            interval = result.confidence_interval()
            confidence_interval = (float(interval.low), float(interval.high))
        elif test_id == "wilcoxon":
            differences = a - b
            if not np.any(differences != 0):
                raise AnalysisError("methods.no_effective_pairs")
            result = stats.wilcoxon(a, b, alternative="two-sided")
            stat, p, df = float(result.statistic), float(result.pvalue), None
            nonzero = differences != 0
            difference_ranks = stats.rankdata(np.abs(differences[nonzero]))
            positive = float(difference_ranks[differences[nonzero] > 0].sum())
            negative = float(difference_ranks[differences[nonzero] < 0].sum())
            effect, label = (positive - negative) / (positive + negative), "rank-biserial r"
            median_difference = float(np.median(differences))
            estimate_label, estimate = "median difference", median_difference
            reading_params.update(
                comparison=(
                    "higher"
                    if median_difference > 0
                    else "lower" if median_difference < 0 else "similar"
                ),
                difference=f"{abs(median_difference):.2f}",
                higher_group=(
                    "methods.reading.first_measurement"
                    if median_difference > 0
                    else "methods.reading.second_measurement"
                ),
            )
            nonzero_differences = differences[nonzero]
            ranks = stats.rankdata(np.abs(nonzero_differences))
            rank_sum_positive = float(ranks[nonzero_differences > 0].sum())
            rank_n = len(ranks)
            _, tie_counts = np.unique(np.abs(nonzero_differences), return_counts=True)
            tie_term = sum(int(count**3 - count) for count in tie_counts)
            variance = (rank_n * (rank_n + 1) * (2 * rank_n + 1) - tie_term / 2) / 24
            if variance <= 0:
                raise AnalysisError("methods.no_effective_pairs")
            z_value = (rank_sum_positive - rank_n * (rank_n + 1) / 4) / math.sqrt(variance)
            secondary_effect = ("r = Z/√N", float(z_value / math.sqrt(rank_n)))
        elif test_id == "pearson":
            result = stats.pearsonr(a, b)
            stat, p, df, effect, label = (
                float(result.statistic),
                float(result.pvalue),
                len(a) - 2,
                float(result.statistic),
                "r",
            )
            estimate_label, estimate = "r", float(result.statistic)
            reading_params.update(
                    sign="positive" if stat > 0 else "negative",
                    size=_effect_size_word(abs(stat)),
            )
            interval = result.confidence_interval()
            confidence_interval = (float(interval.low), float(interval.high))
        else:
            result = stats.spearmanr(a, b)
            stat, p, df, effect, label = (
                float(result.statistic),
                float(result.pvalue),
                len(a) - 2,
                float(result.statistic),
                "ρ",
            )
            if len(np.unique(a)) < len(a) or len(np.unique(b)) < len(b):
                warnings.append("ties_present")
            reading_params.update(
                    sign="positive" if stat > 0 else "negative",
                    size=_effect_size_word(abs(stat)),
            )
        n = len(a)
    elif test_id in {"chi_square_independence", "chi_square_goodness", "fisher_exact", "mcnemar"}:
        if test_id == "chi_square_goodness":
            observed = frame[outcome].dropna().value_counts().to_numpy()
            if len(observed) < 2:
                raise AnalysisError("methods.constant_or_small")
            result = stats.chisquare(observed)
            stat, p, df = float(result.statistic), float(result.pvalue), len(observed) - 1
            effect, label = math.sqrt(stat / int(observed.sum())), "Cohen's w"
            n = int(observed.sum())
        else:
            if second is None or second not in frame:
                raise AnalysisError("methods.two_columns_required")
            data = frame[[outcome, second]].dropna()
            if outcome == second:
                raise AnalysisError("methods.same_columns")
            if data[outcome].nunique() < 2 or data[second].nunique() < 2:
                key = (
                    "methods.binary_cardinality"
                    if test_id in {"fisher_exact", "mcnemar"}
                    else "methods.chi_square_shape"
                )
                raise AnalysisError(key)
            if test_id in {"fisher_exact", "mcnemar"} and (
                data[outcome].nunique() != 2 or data[second].nunique() != 2
            ):
                raise AnalysisError("methods.binary_cardinality")
            if test_id == "chi_square_independence" and (
                data[outcome].nunique() > 20 or data[second].nunique() > 20
            ):
                raise AnalysisError("methods.too_many_levels")
            table = pd.crosstab(data[outcome], data[second]).to_numpy()
            n = int(table.sum())
            if test_id == "fisher_exact":
                if table.shape != (2, 2):
                    raise AnalysisError("methods.fisher_2x2")
                result = stats.fisher_exact(table)
                stat = float(result.statistic) if math.isfinite(float(result.statistic)) else None
                p, df = float(result.pvalue), None
                effect, label = float(result.statistic), "odds ratio"
            elif test_id == "mcnemar":
                if (
                    set(data[outcome].unique()) != set(data[second].unique())
                    or len(data[outcome].unique()) != 2
                ):
                    raise AnalysisError("methods.mcnemar_levels")
                if table.shape != (2, 2):
                    raise AnalysisError("methods.mcnemar_2x2")
                b, c = int(table[0, 1]), int(table[1, 0])
                if b + c == 0:
                    raise AnalysisError("methods.no_discordant_pairs")
                if b + c < 25:
                    result = stats.binomtest(min(b, c), b + c, 0.5)
                    stat, p, df = float(min(b, c)), float(result.pvalue), None
                else:
                    stat = (abs(b - c) - 1) ** 2 / (b + c)
                    p, df = float(stats.chi2.sf(stat, 1)), 1
                effect, label = (b / c if c else float("inf")), "matched odds ratio"
                if b == 0 or c == 0:
                    warnings.append("zero_discordant_cell")
            else:
                if min(table.shape, default=0) < 2:
                    raise AnalysisError("methods.chi_square_shape")
                result = stats.chi2_contingency(table, correction=False)
                stat, p, df = float(result.statistic), float(result.pvalue), float(result.dof)
                expected = result.expected_freq
                if np.any(expected < 1) or np.mean(expected < 5) > 0.2:
                    warnings.append("small_expected_counts")
                if table.shape == (2, 2) and np.any(table == 0):
                    warnings.append("zero_cells_fisher")
                if table.shape == (2, 2):
                    effect, label = math.sqrt(stat / n), "φ"
                else:
                    effect, label = (
                        math.sqrt(stat / (n * min(table.shape[0] - 1, table.shape[1] - 1))),
                        "Cramér's V",
                    )
    elif test_id in {"simple_linear_regression", "multiple_linear_regression"}:
        selected = predictors or ([second] if second else [])
        if test_id == "simple_linear_regression" and len(selected) != 1:
            raise AnalysisError("methods.two_columns_required")
        (
            coefficient,
            stat,
            p,
            effect,
            n,
            confidence_interval,
            coefficient_rows,
            model_f,
            adjusted_r2,
            residuals,
        ) = _regression(frame, outcome, selected, column_types)
        df, label = model_f[3], "R²"
        stat, p = model_f[0], model_f[1]
        estimate_label, estimate = "coefficient", coefficient
        warnings.append("regression_coefficient_and_model_fit")
        if n < 10 * len(selected):
            warnings.append("regression_small_sample")
        if 3 <= n <= 5000 and np.var(residuals) > 0:
            residual_p = float(stats.shapiro(residuals).pvalue)
            warnings.append("residuals_non_normal" if residual_p < alpha else "residuals_normal")
        reading_params.update(model_f=f"F({model_f[2]}, {model_f[3]}) = {model_f[0]:.2f}")
    else:
        if test_id not in {
            "one_sample_t",
            "independent_t",
            "mann_whitney",
            "one_way_anova",
            "welch_anova",
            "kruskal_wallis",
        }:
            raise AnalysisError("methods.test_unavailable")
        columns = [outcome]
        if test_id != "one_sample_t":
            if not group or group not in frame:
                raise AnalysisError("methods.wrong_column")
            columns.append(group)
        data = frame[columns].dropna()
        values = pd.to_numeric(data[outcome], errors="coerce")
        if values.notna().sum() != len(data) or len(data) < 3 or values.nunique() < 2:
            raise AnalysisError("methods.constant_or_small")
        x = values.to_numpy(dtype=float)
        if test_id == "one_sample_t":
            test = stats.ttest_1samp(x, test_value)
            stat, p, df = float(test.statistic), float(test.pvalue), len(x) - 1
            effect, label = float((np.mean(x) - test_value) / np.std(x, ddof=1)), "Cohen's d"
            estimate_label, estimate = "mean difference", float(np.mean(x) - test_value)
            reading_params.update(
                comparison="higher" if estimate > 0 else "lower" if estimate < 0 else "similar",
                difference=f"{abs(estimate):.2f}",
                higher_group=(
                    "methods.reading.sample_mean"
                    if estimate > 0
                    else "methods.reading.reference_value"
                ),
            )
            margin = float(stats.t.ppf(0.975, len(x) - 1) * stats.sem(x))
            confidence_interval = (estimate - margin, estimate + margin)
        else:
            levels = list(pd.unique(data[group]))
            if len(levels) > 20:
                raise AnalysisError("methods.too_many_levels")
            samples = [
                pd.to_numeric(data.loc[data[group] == level, outcome], errors="coerce").dropna().to_numpy()
                for level in levels
            ]
            if len(samples) < 2 or any(len(sample) < 2 for sample in samples):
                raise AnalysisError("methods.constant_or_small")
            if test_id == "independent_t" and len(samples) == 2:
                if any(np.var(sample, ddof=1) == 0 for sample in samples):
                    raise AnalysisError("methods.constant_or_small")
                test = stats.ttest_ind(samples[0], samples[1], equal_var=False)
                stat, p, df = float(test.statistic), float(test.pvalue), float(test.df)
                estimate_label = "mean difference"
                estimate = float(np.mean(samples[0]) - np.mean(samples[1]))
                reading_params.update(
                    group_a=str(levels[0]),
                    group_b=str(levels[1]),
                    comparison="higher" if estimate > 0 else "lower" if estimate < 0 else "similar",
                    difference=f"{abs(estimate):.2f}",
                )
                reading_params["higher_group"] = str(levels[0] if estimate > 0 else levels[1])
                interval = test.confidence_interval()
                confidence_interval = (float(interval.low), float(interval.high))
                pooled = math.sqrt(
                    (
                        (len(samples[0]) - 1) * np.var(samples[0], ddof=1)
                        + (len(samples[1]) - 1) * np.var(samples[1], ddof=1)
                    )
                    / (len(samples[0]) + len(samples[1]) - 2)
                )
                effect, label = float((np.mean(samples[0]) - np.mean(samples[1])) / pooled), "Cohen's d"
                corrected = effect * (1 - 3 / (4 * (len(x) - 2) - 1))
                secondary_effect = ("Hedges' g", corrected)
            elif test_id in {"independent_t", "mann_whitney"} and len(samples) != 2:
                raise AnalysisError("methods.wrong_group_count")
            elif test_id == "mann_whitney" and len(samples) == 2:
                test = stats.mannwhitneyu(samples[0], samples[1], alternative="two-sided")
                stat, p, df = float(test.statistic), float(test.pvalue), None
                effect, label = float(2 * stat / (len(samples[0]) * len(samples[1])) - 1), "rank-biserial r"
                medians = [float(np.median(sample)) for sample in samples]
                pooled_values = np.concatenate(samples)
                _, tie_counts = np.unique(pooled_values, return_counts=True)
                total_n = len(pooled_values)
                tie_term = sum(int(count**3 - count) for count in tie_counts)
                variance = (
                    len(samples[0]) * len(samples[1]) / 12
                    * (total_n + 1 - tie_term / (total_n * (total_n - 1)))
                )
                if variance <= 0:
                    raise AnalysisError("methods.constant_or_small")
                z_value = (stat - len(samples[0]) * len(samples[1]) / 2) / math.sqrt(variance)
                secondary_effect = ("r = Z/√N", float(z_value / math.sqrt(total_n)))
                reading_params.update(
                    group_a=str(levels[0]),
                    group_b=str(levels[1]),
                    comparison=(
                        "higher"
                        if medians[0] > medians[1]
                        else "lower" if medians[0] < medians[1] else "similar"
                    ),
                    difference=f"{abs(medians[0] - medians[1]):.2f}",
                    higher_group=str(levels[int(np.argmax(medians))]),
                )
            elif test_id in {"one_way_anova", "welch_anova"}:
                if any(np.var(sample, ddof=1) <= 0 for sample in samples):
                    raise AnalysisError("methods.constant_or_small")
                test = stats.f_oneway(*samples, equal_var=test_id == "one_way_anova")
                if test_id == "welch_anova":
                    weights = [len(sample) / np.var(sample, ddof=1) for sample in samples]
                    weight_sum = sum(weights)
                    correction = sum(
                        (1 - weight / weight_sum) ** 2 / (len(sample) - 1)
                        for weight, sample in zip(weights, samples, strict=True)
                    )
                    df2 = (len(samples) ** 2 - 1) / (3 * correction)
                    test_df = (len(samples) - 1, df2)
                else:
                    test_df = (len(samples) - 1, len(x) - len(samples))
                stat, p, df = (
                    float(test.statistic),
                    float(test.pvalue),
                    test_df,
                )
                grand = np.mean(x)
                ss_between = sum(len(s) * (np.mean(s) - grand) ** 2 for s in samples)
                ss_within = sum(float(np.sum((s - np.mean(s)) ** 2)) for s in samples)
                ss_total = ss_between + ss_within
                effect, label = float(ss_between / ss_total) if ss_total else 0.0, "η²"
                means = [float(np.mean(sample)) for sample in samples]
                high, low = int(np.argmax(means)), int(np.argmin(means))
                reading_params.update(
                    higher_group=str(levels[high]),
                    difference=f"{abs(means[high] - means[low]):.2f}",
                    comparison="higher",
                )
                ms_within = ss_within / (len(x) - len(samples))
                omega_squared = (ss_between - (len(samples) - 1) * ms_within) / (ss_total + ms_within)
                secondary_effect = ("ω²", float(omega_squared))
                if p < alpha and len(samples) > 2:
                    posthoc_rows = _posthoc(test_id, samples, levels, alpha)
            else:
                test = stats.kruskal(*samples)
                stat, p, df = float(test.statistic), float(test.pvalue), len(samples) - 1
                effect, label = float(stat / (len(x) - 1)), "ε²"
                medians = [float(np.median(sample)) for sample in samples]
                high, low = int(np.argmax(medians)), int(np.argmin(medians))
                reading_params.update(
                    higher_group=str(levels[high]),
                    difference=f"{abs(medians[high] - medians[low]):.2f}",
                    comparison="higher",
                )
                if p < alpha and len(samples) > 2:
                    posthoc_rows = _posthoc(test_id, samples, levels, alpha)
        n = len(x)
    effect_note = "infinite" if not math.isfinite(effect) else ""
    if effect_note:
        warnings.append("infinite_effect_due_to_zero_cell")
    reading_params.setdefault("alpha", alpha)
    reading_params.setdefault("effect", label)
    reading_params.setdefault("value", float(effect))
    reading_params.setdefault("higher_group", "methods.reading.higher_group_placeholder")
    reading_params.setdefault("difference", f"{abs(estimate or 0):.2f}")
    reading_params.setdefault("comparison", "similar")
    reading_params.setdefault("sign", "positive" if stat is not None and stat > 0 else "negative")
    reading_params.setdefault("size", _effect_size_word(abs(float(effect)), label))
    reading_params.setdefault("model_f", "F = [value]")
    reading_params.setdefault(
        "significance", "methods.reading.sig_state" if p < alpha else "methods.reading.ns_state"
    )
    reading_params.setdefault(
        "association", "methods.reading.assoc_yes" if p < alpha else "methods.reading.assoc_no"
    )
    reading_params["goodness_state"] = (
        "methods.reading.goodness_yes" if p < alpha else "methods.reading.goodness_no"
    )
    reading_key = "methods.reading.generic"
    if test_id in {
        "independent_t",
        "paired_t",
        "one_sample_t",
        "mann_whitney",
        "wilcoxon",
        "one_way_anova",
        "welch_anova",
        "kruskal_wallis",
    }:
        reading_key = "methods.reading.comparison"
    if test_id == "one_sample_t":
        reading_key = "methods.reading.one_sample"
    elif test_id in {"pearson", "spearman"}:
        reading_key = "methods.reading.correlation"
    elif test_id.startswith("chi_square"):
        reading_key = (
            "methods.reading.goodness"
            if test_id == "chi_square_goodness"
            else "methods.reading.association"
        )
    elif test_id == "fisher_exact":
        reading_key = "methods.reading.odds"
    elif test_id == "mcnemar":
        reading_key = "methods.reading.mcnemar"
        reading_params["change_state"] = (
            "methods.reading.change_yes" if p < alpha else "methods.reading.change_no"
        )
    elif "regression" in test_id:
        reading_key = "methods.reading.regression"
    template = (
        f"Template — Fisher's exact test, OR = ∞ (zero cell), p "
        f"{('< .001' if p < 0.001 else f'= {format_p(p)}')}."
        if test_id == "fisher_exact" and effect_note
        else apa_line(
        test_id,
        float(stat) if stat is not None else 0.0,
        p,
        df,
        label,
        float(effect),
        estimate,
        confidence_interval,
        model_f,
        adjusted_r2 if "regression" in test_id else None,
        sample_summaries=(
            [(float(np.mean(sample)), float(np.std(sample, ddof=1))) for sample in samples]
            if test_id == "independent_t"
            else ([(float(np.mean(a)), float(np.std(a, ddof=1))),
                   (float(np.mean(b)), float(np.std(b, ddof=1)))] if test_id == "paired_t" else None)
        ),
        significant=p < alpha,
        one_sample=test_id == "wilcoxon" and second is None,
    ))
    return TestResult(
        test_id,
        None if stat is None else float(stat),
        float(p),
        df,
        int(n),
        float(effect),
        label,
        template,
        tuple(warnings),
        secondary_effect,
        posthoc_rows,
        estimate_label,
        estimate,
        confidence_interval,
        coefficient_rows,
        model_f,
        reading_key,
        reading_params,
        adjusted_r2 if "regression" in test_id else None,
        max(0, len(frame) - int(n)),
        effect_note,
    )


def _validate_sample(
    frame: pd.DataFrame, outcome: str, group: str | None, second: str | None, test_id: str
) -> None:
    """Shared early validation before statistical work or large table allocation."""
    if outcome not in frame:
        raise AnalysisError("methods.wrong_column")
    if group is not None and group not in frame:
        raise AnalysisError("methods.wrong_column")
    if second is not None and second not in frame:
        raise AnalysisError("methods.wrong_column")
    if group == outcome or second == outcome:
        raise AnalysisError("methods.same_columns")
    numeric_tests = {
        "one_sample_t", "independent_t", "paired_t", "mann_whitney", "wilcoxon",
        "one_way_anova", "welch_anova", "kruskal_wallis", "pearson", "spearman",
        "simple_linear_regression", "multiple_linear_regression",
    }
    if test_id in numeric_tests:
        numeric = pd.to_numeric(frame[outcome], errors="coerce").dropna().to_numpy(float)
        if not np.isfinite(numeric).all():
            raise AnalysisError("methods.constant_or_small")
        if second and test_id in {"paired_t", "wilcoxon", "pearson", "spearman"}:
            numeric_second = pd.to_numeric(frame[second], errors="coerce").dropna().to_numpy(float)
            if not np.isfinite(numeric_second).all():
                raise AnalysisError("methods.constant_or_small")
    if test_id in {"fisher_exact", "mcnemar"} and second is not None:
        # Cardinality is checked before crosstab creates a potentially large table.
        pair = frame[[outcome, second]].dropna()
        if pair[outcome].nunique() != 2 or pair[second].nunique() != 2:
            raise AnalysisError("methods.binary_cardinality")


def run_test(
    test_id: str,
    frame: pd.DataFrame,
    outcome: str,
    group: str | None = None,
    alpha: float = 0.05,
    second: str | None = None,
    predictors: list[str] | None = None,
    test_value: float = 0,
    column_types: dict[str, str] | None = None,
) -> TestResult:
    """Run a test, normalize numerical failures, and reject non-finite inferential results."""
    try:
        result = _run_test(
            test_id, frame, outcome, group, alpha, second, predictors, test_value, column_types
        )
    except AnalysisError:
        raise
    except (np.linalg.LinAlgError, ValueError, FloatingPointError, ZeroDivisionError) as exc:
        raise AnalysisError("methods.constant_or_small") from exc
    values = [result.p]
    if result.statistic is not None:
        values.append(result.statistic)
    elif result.test_id != "fisher_exact" or result.effect_note != "infinite":
        raise AnalysisError("methods.constant_or_small")
    if isinstance(result.df, tuple):
        values.extend(result.df)
    elif result.df is not None:
        values.append(result.df)
    if result.model_f:
        values.extend(result.model_f)
    for coefficient in result.coefficients:
        values.extend(value for value in coefficient.values() if isinstance(value, (int, float)))
    for comparison in result.posthoc:
        values.extend(value for value in comparison.values() if isinstance(value, (int, float)))
    if not all(math.isfinite(float(value)) for value in values):
        raise AnalysisError("methods.constant_or_small")
    return result
def _fmt_df(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}"


def _effect_size_word(value: float, label: str = "r") -> str:
    """Apply d/g (.2/.5/.8), r/ρ and rank-biserial (.1/.3/.5),
    η²/ω²/ε² (.01/.06/.14), φ/V/w (.1/.3/.5), and R² (.02/.13/.26) bands.
    Odds ratios and other measures have no magnitude word.
    """
    thresholds = {
        "Cohen's d": (0.2, 0.5, 0.8),
        "Hedges' g": (0.2, 0.5, 0.8),
        "Cohen's d_z": (0.2, 0.5, 0.8),
        "r": (0.1, 0.3, 0.5),
        "ρ": (0.1, 0.3, 0.5),
        "rank-biserial r": (0.1, 0.3, 0.5),
        "η²": (0.01, 0.06, 0.14),
        "ω²": (0.01, 0.06, 0.14),
        "ε²": (0.01, 0.06, 0.14),
        "φ": (0.1, 0.3, 0.5),
        "Cramér's V": (0.1, 0.3, 0.5),
        "Cohen's w": (0.1, 0.3, 0.5),
        "R²": (0.02, 0.13, 0.26),
    }.get(label)
    if thresholds is None:
        return ""
    if value < thresholds[0]:
        return "negligible"
    if value < thresholds[1]:
        return "small"
    if value < thresholds[2]:
        return "medium"
    return "large"


def apa_line(
    test_id: str,
    statistic: float,
    p: float,
    df,
    effect_label: str,
    effect: float,
    estimate: float | None = None,
    ci: tuple[float, float] | None = None,
    model_f: tuple[float, float, int, int] | None = None,
    adjusted_r2: float | None = None,
    sample_summaries: list[tuple[float, float]] | None = None,
    significant: bool = False,
    one_sample: bool = False,
) -> str:
    """Build a paper-shaped template without leaking dataset column names."""
    p_text = "< .001" if p < 0.001 else f"= {format_p(p)}"
    if test_id in {"independent_t", "paired_t", "one_sample_t"} and not isinstance(df, tuple):
        names = {
            "independent_t": "A Welch independent-samples t-test",
            "paired_t": "A paired-samples t-test",
            "one_sample_t": "A one-sample t-test",
        }
        outcome_phrase = "differed" if significant else "did not differ significantly"
        prefix = f"{names[test_id]} showed that [outcome] {outcome_phrase}"
        if test_id == "independent_t" and sample_summaries:
            first, second = sample_summaries
            prefix += (
                f" between [group A] (M = {first[0]:.2f}, SD = {first[1]:.2f}) and "
                f"[group B] (M = {second[0]:.2f}, SD = {second[1]:.2f})"
            )
        elif test_id == "paired_t" and sample_summaries:
            first, second = sample_summaries
            prefix += (
                f" between time 1 (M = {first[0]:.2f}, SD = {first[1]:.2f}) and "
                f"time 2 (M = {second[0]:.2f}, SD = {second[1]:.2f})"
            )
        value = f"t({_fmt_df(df)}) = {statistic:.2f}, p {p_text}, {effect_label} = {effect:.2f}"
        if ci:
            value += f", 95 % CI [{ci[0]:.2f}, {ci[1]:.2f}]"
        return f"Template — {prefix}, {value}."
    if test_id in {"one_way_anova", "welch_anova"}:
        d1, d2 = df if isinstance(df, tuple) else (df, float("nan"))
        wording = "differed" if significant else "did not differ significantly"
        return (
            f"Template — [Outcome] {wording} across [groups], "
            f"F({_fmt_df(d1)}, {_fmt_df(d2)}) = {statistic:.2f}, "
            f"p {p_text}, {effect_label} = {effect:.2f}."
        )
    if test_id == "kruskal_wallis":
        wording = "differed" if significant else "did not differ significantly"
        return (
            f"Template — [Outcome] {wording} across [groups], H({_fmt_df(df)}) = {statistic:.2f}, "
            f"p {p_text}, ε² = {effect:.2f}."
        )
    if test_id == "mann_whitney":
        return f"Template — U = {statistic:.2f}, p {p_text}, rank-biserial r = {effect:.2f}."
    if test_id == "wilcoxon":
        if one_sample:
            wording = "differed from" if significant else "did not differ significantly from"
            return (
                f"Template — [Outcome] {wording} the reference value, W "
                f"= {statistic:.2f}, p {p_text}, rank-biserial r = {effect:.2f}."
            )
        wording = "differed" if significant else "did not differ significantly"
        return (
            f"Template — The paired measurements {wording}, W = {statistic:.2f}, "
            f"p {p_text}, rank-biserial r = {effect:.2f}."
        )
    if test_id in {"pearson", "spearman"}:
        wording = "a correlation" if significant else "no significant correlation"
        if significant and effect > 0:
            polarity = "positive "
        elif significant and effect < 0:
            polarity = "negative "
        else:
            polarity = ""
        correlation_wording = wording.replace("a correlation", f"a {polarity}correlation")
        return (
            f"Template — [Variable 1] and [variable 2] showed {correlation_wording}, "
            f"{effect_label}({_fmt_df(df)}) = {statistic:.2f}, p {p_text}, 95 % CI […]."
        )
    if test_id.startswith("chi_square"):
        if test_id == "chi_square_goodness":
            if significant:
                wording = "observed counts differed from equal expected proportions"
            else:
                wording = "observed counts did not differ significantly from equal expected proportions"
            return (
                f"Template — The {wording}, χ²({_fmt_df(df)}) = {statistic:.2f}, "
                f"p {p_text}, w = {effect:.2f}."
            )
        wording = "were associated" if significant else "were not significantly associated"
        return (
            f"Template — [Variables] {wording}, "
            f"χ²({_fmt_df(df)}) = {statistic:.2f}, p {p_text}, "
            f"{effect_label} = {effect:.2f}."
        )
    if test_id == "fisher_exact":
        return f"Template — Fisher's exact test, OR = {effect:.2f}, p {p_text}."
    if test_id == "mcnemar":
        return (
            f"Template — McNemar's test, statistic = {statistic:.2f}, p {p_text}, matched OR = {effect:.2f}."
        )
    if "regression" in test_id and model_f:
        f, model_p, df1, df2 = model_f
        adjusted_text = f"{adjusted_r2:.2f}" if adjusted_r2 is not None else "[…]"
        formatted_p = "< .001" if model_p < 0.001 else f"= {format_p(model_p)}"
        return (
            f"Template — The regression model was [significant / not significant], "
            f"F({df1}, {df2}) = {f:.2f}, p {formatted_p}, R² = {effect:.2f}; "
            f"adjusted R² = {adjusted_text}."
        )
    return (
        f"Template — [Describe result], statistic = {statistic:.2f}, "
        f"p {p_text}, {effect_label} = {effect:.2f}."
    )
