"""Stable identifiers for Writing Gym modes."""

GYM_MODES = ("drill", "cards", "gapfill", "phrases", "weak", "daily")


def attempt_skills_by_mode() -> dict[str, frozenset[str]]:
    """Return the valid compact-history skills from the Gym's modes and datasets."""
    from mentor.gym.stats import SKILL_ORDER

    gapfill = frozenset({"register", "precision", "collocation"})
    phrases = frozenset({"conclusions", "gap", "hedging", "limitations", "methods", "results", "signposting"})
    non_drill = frozenset({"vocab", "weak", "daily", "all"}) | gapfill | phrases
    return {
        "drill": frozenset(SKILL_ORDER),
        "card": frozenset({"vocab"}),
        "gapfill": gapfill,
        "phrase": phrases,
        "daily": non_drill | frozenset(SKILL_ORDER),
        "quiz": non_drill | frozenset(SKILL_ORDER),
        "weak": frozenset({"weak"}),
    }
