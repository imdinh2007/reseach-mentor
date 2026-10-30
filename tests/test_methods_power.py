import pytest

from mentor.methods.power import (
    PowerError,
    correlation,
    independent_means,
    one_way_anova,
    paired_means,
    survey_proportion,
    two_proportions,
)


def test_reference_sample_sizes():
    assert independent_means(0.5).n_per_group == 64
    ratio = independent_means(0.5, ratio=2)
    assert (ratio.n_per_group, ratio.n_total - ratio.n_per_group) == (48, 96)
    assert paired_means(0.5).n_total == 34
    assert two_proportions(h=0.2).n_per_group == 393
    assert correlation(0.3).n_total == 85
    assert (one_way_anova(0.25, 3).n_per_group, one_way_anova(0.25, 3).n_total) == (53, 159)
    assert survey_proportion().n_total == 385
    assert survey_proportion(population=1000).n_total == 278
    assert survey_proportion(population=1000, response_rate=0.3).n_total == 927


@pytest.mark.parametrize(
    "call",
    [
        lambda: independent_means(0),
        lambda: independent_means(0.5, power=0.05),
        lambda: paired_means(-0.2),
        lambda: two_proportions(0.5, 0.5),
        lambda: correlation(0),
        lambda: one_way_anova(0.25, 1),
        lambda: survey_proportion(margin=0),
    ],
)
def test_invalid_inputs_raise_safe_errors(call):
    with pytest.raises(PowerError):
        call()


def test_prior_study_effect_helper_rejects_bad_sample_sizes_and_variance():
    from mentor.methods.power import PowerError, pooled_cohens_d

    for values in ((1, 10, 1, 2, 10, 30), (1, -1, 30, 2, 10, 30), (1, 0, 30, 2, 0, 30)):
        with pytest.raises(PowerError):
            pooled_cohens_d(*values)


def test_one_sided_template_and_survey_completes_are_separate_from_invitations():
    one_sided = independent_means(0.5, tails=1)
    assert one_sided.n_per_group < independent_means(0.5, tails=2).n_per_group
    assert "one-sided" in one_sided.template
    survey = survey_proportion(population=1000, response_rate=0.3)
    assert survey.n_complete == 278
    assert survey.n_total == 927
