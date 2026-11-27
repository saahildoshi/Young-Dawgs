from scripts.v080_recalculate import capped, pair_test, xy, catalog_trials, randomized_p3


def test_failure_scoring_retains_null_and_caps_at_ten_percent():
    assert capped(None) == .1
    assert capped(.18) == .1
    assert capped(.01) == .01


def test_exact_sign_flip_counts():
    assert pair_test([1, 1])['p'] == .5
    assert pair_test([1, -1])['p'] == 1.


def test_joint_hit_requires_both_directions():
    error, largest = xy(100, 103, 100, 100)
    assert abs(error - .015) < 1e-12
    assert largest > .02


def test_finite_catalog_methods_do_not_overwrite_assigned_trials():
    assert abs(catalog_trials(6)['overall']['mean']-.000588506084867) < 1e-9
    assert abs(catalog_trials(7)['overall']['mean']+.000895268794509) < 1e-9


def test_primary_randomization_and_denominator_keep_failed_slots():
    result = randomized_p3()['H1_main_0.1']
    assert (result['attempts'],result['accepted'],result['p']) == (144,126,.84375)
