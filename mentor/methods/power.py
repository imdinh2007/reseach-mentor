"""Sample-size calculations using scipy's established probability distributions."""

from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.stats import ncf, nct, norm


class PowerError(ValueError):
    """An invalid or unsupported sample-size input."""


@dataclass(frozen=True)
class PowerResult:
    kind: str
    inputs: dict[str, float | int | str]
    n_per_group: int | None = None
    n_total: int | None = None
    notes: tuple[str, ...] = ()
    template: str = ""
    n_complete: int | None = None


EFFECT_CONVENTIONS = {
    "d": ((0.2, "small"), (0.5, "medium"), (0.8, "large")),
    "r": ((0.1, "small"), (0.3, "medium"), (0.5, "large")),
    "f": ((0.1, "small"), (0.25, "medium"), (0.4, "large")),
    "h": ((0.2, "small"), (0.5, "medium"), (0.8, "large")),
    "w": ((0.1, "small"), (0.3, "medium"), (0.5, "large")),
}
EFFECT_NOTE = "Prefer an effect from prior studies or a pilot; conventions are a last resort."


def _validate(alpha: float, power: float, effect: float) -> None:
    if (
        not all(math.isfinite(value) for value in (alpha, power, effect))
        or not 0 < alpha < 0.5
        or not alpha < power < 1
        or effect <= 0
    ):
        raise PowerError("invalid_alpha_power_or_effect")


def _tails(alpha: float, tails: int) -> float:
    if isinstance(tails, bool) or tails not in {1, 2}:
        raise PowerError("invalid_tails")
    return alpha / tails


def independent_means(
    d: float, alpha: float = 0.05, power: float = 0.8, tails: int = 2, ratio: float = 1
) -> PowerResult:
    _validate(alpha, power, d)
    if not math.isfinite(ratio) or ratio <= 0:
        raise PowerError("invalid_ratio")
    tail_alpha = _tails(alpha, tails)
    n1 = 2
    while n1 < 100_000:
        n2 = math.ceil(n1 * ratio)
        df = n1 + n2 - 2
        critical = nct.ppf(1 - tail_alpha, df, 0)
        delta = d * math.sqrt(n1 * n2 / (n1 + n2))
        achieved = nct.sf(critical, df, delta)
        if tails == 2:
            achieved += nct.cdf(-critical, df, delta)
        if achieved >= power:
            break
        n1 += 1
    if n1 >= 100_000:
        raise PowerError("search_limit")
    return PowerResult(
        "independent_means",
        {"d": d, "alpha": alpha, "power": power, "tails": tails, "ratio": ratio},
        n1,
        n1 + n2,
        (),
        (
            f"Template — An a priori power analysis "
            f"({'two-sided' if tails == 2 else 'one-sided'} independent-samples t-test, "
            f"d = {d:.2f}, α = {alpha:.2f}, power = {power:.2f}) indicated {n1} and {n2} "
            "participants per group [justify the effect size: …]."
        ),
    )


def paired_means(d_z: float, alpha: float = 0.05, power: float = 0.8, tails: int = 2) -> PowerResult:
    _validate(alpha, power, d_z)
    tail_alpha = _tails(alpha, tails)
    for n in range(3, 100_000):
        df = n - 1
        critical = nct.ppf(1 - tail_alpha, df, 0)
        delta = d_z * math.sqrt(n)
        achieved = nct.sf(critical, df, delta) + (nct.cdf(-critical, df, delta) if tails == 2 else 0)
        if achieved >= power:
            return PowerResult(
                "paired_means",
                {"d_z": d_z, "alpha": alpha, "power": power, "tails": tails},
                n_total=n,
                template=(
                    f"Template — An a priori power analysis for a paired t-test (d_z = {d_z:.2f}, "
                    f"α = {alpha:.2f}, power = {power:.2f}) indicated {n} pairs "
                    "[justify the effect size: …]."
                ),
            )
    raise PowerError("search_limit")


def two_proportions(
    p1: float | None = None,
    p2: float | None = None,
    alpha: float = 0.05,
    power: float = 0.8,
    *,
    h: float | None = None,
) -> PowerResult:
    """Estimate equal group sizes using Cohen's h and a two-sided normal approximation."""
    if h is None:
        if p1 is None or p2 is None or not 0 < p1 < 1 or not 0 < p2 < 1:
            raise PowerError("invalid_proportions")
        h = 2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p2))
    _validate(alpha, power, abs(h))
    n = math.ceil(2 * (norm.ppf(1 - alpha / 2) + norm.ppf(power)) ** 2 / h**2)
    inputs: dict[str, float | int | str] = {"h": abs(h), "alpha": alpha, "power": power}
    if p1 is not None and p2 is not None:
        inputs.update({"p1": p1, "p2": p2})
    return PowerResult(
        "two_proportions",
        inputs,
        n,
        2 * n,
        (),
        (
            f"Template — A two-sided power analysis for two proportions (h = {abs(h):.2f}, "
            f"α = {alpha:.2f}, power = {power:.2f}) indicated {n} participants per group "
            "[justify the expected proportions: …]."
        ),
    )


def correlation(r: float, alpha: float = 0.05, power: float = 0.8) -> PowerResult:
    _validate(alpha, power, abs(r))
    if not 0 < abs(r) < 1:
        raise PowerError("invalid_correlation")
    z = 0.5 * math.log((1 + abs(r)) / (1 - abs(r)))
    n = math.ceil(((norm.ppf(1 - alpha / 2) + norm.ppf(power)) / z) ** 2 + 3)
    return PowerResult(
        "correlation",
        {"r": r, "alpha": alpha, "power": power},
        n_total=n,
        template=(
            f"Template — A two-sided power analysis for a correlation (r = {r:.2f}, "
            f"α = {alpha:.2f}, power = {power:.2f}) indicated {n} participants "
            "[justify the expected correlation: …]."
        ),
    )


def one_way_anova(effect_f: float, groups: int, alpha: float = 0.05, power: float = 0.8) -> PowerResult:
    _validate(alpha, power, effect_f)
    if isinstance(groups, bool) or not isinstance(groups, int) or groups < 2:
        raise PowerError("invalid_group_count")
    for per_group in range(2, 100_000):
        total = per_group * groups
        df2 = total - groups
        critical = ncf.isf(alpha, groups - 1, df2, 0)
        if ncf.sf(critical, groups - 1, df2, effect_f**2 * total) >= power:
            return PowerResult(
                "one_way_anova",
                {"f": effect_f, "groups": groups, "alpha": alpha, "power": power},
                per_group,
                total,
                (),
                (
                    f"Template — An a priori one-way ANOVA power analysis (f = {effect_f:.2f}, "
                    f"{groups} groups, α = {alpha:.2f}, power = {power:.2f}) indicated "
                    f"{per_group} participants per group ({total} total) "
                    "[justify the effect size: …]."
                ),
            )
    raise PowerError("search_limit")


def survey_proportion(
    confidence: float = 0.95,
    margin: float = 0.05,
    proportion: float = 0.5,
    population: int | None = None,
    response_rate: float = 1.0,
) -> PowerResult:
    if not 0.5 < confidence < 1 or not 0 < margin < 1 or not 0 < proportion < 1 or not 0 < response_rate <= 1:
        raise PowerError("invalid_survey_inputs")
    if population is not None and (
        isinstance(population, bool) or not isinstance(population, int) or population < 1
    ):
        raise PowerError("invalid_population")
    z = norm.ppf((1 + confidence) / 2)
    n0 = z**2 * proportion * (1 - proportion) / margin**2
    n = math.ceil(n0)
    if population is not None:
        n = min(population, math.ceil(n0 / (1 + (n0 - 1) / population)))
    invites = math.ceil(n / response_rate)
    return PowerResult(
        "survey_proportion",
        {
            "confidence": confidence,
            "margin": margin,
            "proportion": proportion,
            "population": population or "infinite",
            "response_rate": response_rate,
        },
        n_total=invites,
        n_complete=n,
        notes=("invitations",),
        template=(
            f"Template — A survey sample-size estimate at {confidence:.0%} confidence and "
            f"±{margin:.0%} precision (p = {proportion:.2f}) indicated {n} complete responses; "
            f"allow {invites} invitations [justify the population and response rate: …]."
        ),
    )


def pooled_cohens_d(mean1: float, sd1: float, n1: int, mean2: float, sd2: float, n2: int) -> float:
    if sd1 < 0 or sd2 < 0 or n1 < 2 or n2 < 2:
        raise PowerError("invalid_prior_study")
    pooled = math.sqrt(((n1 - 1) * sd1**2 + (n2 - 1) * sd2**2) / (n1 + n2 - 2))
    if pooled == 0:
        raise PowerError("zero_pooled_sd")
    return (mean1 - mean2) / pooled
