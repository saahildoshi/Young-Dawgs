import numpy as np
import pytest

from scripts.v077_geometry import load_generator, stable_candidates
from scripts.v079_calibration import choose, geometric_key, pools
from scripts.v079_hybrid import BASELINE, generate
from scripts.v079_model import fit, predict
from scripts.v079_native import identify
from scripts.v079_protocol import SEEDS
from scripts.v079_sources import draw_unused


def test_neutral_retains_actual_original_replay():
    params = stable_candidates()['F00'] | {'phase_counts': {'0': 46511, '1': 18483, '2': 542}}
    got = generate(11000, params)
    expected = load_generator(BASELINE).generate_microstructure(11000, params)
    assert np.array_equal(got, expected)


def test_ranked_void_enforces_budget_counts_and_replay():
    params = stable_candidates()['F00'] | {
        'phase_counts': {'0': 46511, '1': 18483, '2': 542},
        'mechanisms': {'ranked_void': True, 'fiber_budget': 6,
                       'target': {'void.count4': 2, 'void.diameter_mean_px': 17.}},
    }
    effort = {}
    got = generate(11001, params, effort)
    assert np.array_equal(got, generate(11001, params))
    assert dict(zip(*np.unique(got, return_counts=True))) == {0: 46511, 1: 18483, 2: 542}
    assert 0 < effort['fiber_candidates'] <= 6
    assert 0 < effort['void_candidates'] <= 24


def test_primary_pool_has_16_distinct_configs_and_extended_aliases_are_reused():
    catalog = pools()
    for rows in catalog.values():
        assert len(rows) == 32
        assert len({geometric_key(row) for row in rows[:16]}) == 16
        # The sealed discovery extension contains two aliases per representation.
        assert len({geometric_key(row) for row in rows}) == 30
        assert not rows[0]['flags']
    assert geometric_key(catalog['R0'][0]) == geometric_key(catalog['R1'][0])
    assert geometric_key(catalog['R1'][0]) != geometric_key(catalog['R1'][1])


def test_choose_retains_failures_and_bounds_morphology_before_o2():
    rows = [
        dict(candidate='R0_00', eligible=True, pool_index=0, O0=.50, O2=.40),
        dict(candidate='R0_01', eligible=True, pool_index=1, O0=.68, O2=.20),
        dict(candidate='R0_02', eligible=False, pool_index=2, O0=.1, O2=.1),
        dict(candidate='R0_03', eligible=True, pool_index=3, O0=.50, O2=.40),
    ]
    assert choose(rows, 'O2', 4)['candidate'] == 'R0_00'
    assert choose(rows, 'O0', 4)['candidate'] == 'R0_00'
    assert choose(rows[1:], 'O0', 1) is None


def row(name, scan, x, digest, augmentation=None):
    return {'image_member': name, 'archive_filename_group': scan, 'filename_array_yx': [128, x],
            'dihedral_image_sha256': digest, 'augmentation': augmentation, 'exclusion_reasons': []}


def test_prospective_draw_excludes_used_groups_and_augmentations():
    known = {'F1_EXT_02': row('historical', 'known', 0, 'hash-used')}
    rows = [row('same group', 'known', 1000, 'fresh'), row('rotation duplicate', 'new', 1000, 'hash-used'),
            row('augmented', 'new', 2000, 'hash-a', 'flip'), row('raw A', 'new', 4000, 'hash-b'),
            row('raw B', 'new', 5000, 'hash-c')]
    selected = draw_unused(rows, known, 3)
    assert {r['image_member'] for r in selected} == {'raw A', 'raw B'}
    assert selected == draw_unused(list(reversed(rows)), known, 3)


def test_prospective_draw_refuses_overlapping_tiles():
    rows = [row('first', 'new', 128, 'a'), row('overlap', 'new', 240, 'b')]
    assert len(draw_unused(rows, {}, 3)) == 1


def test_ridge_anchored_prediction_and_discovery_domain():
    data = [({'group': 'g1'}, {'descriptor': .25}, {'X': .01, 'Y': -.015}),
            ({'group': 'g2'}, {'descriptor': .5}, {'X': .02, 'Y': -.03})]
    model = fit(data, ['descriptor'], relative=True)
    center, outside = predict(model, {'descriptor': 0.})
    assert np.array_equal(center, [0., 0.])
    assert outside == ['descriptor']
    predicted, inside = predict(model, {'descriptor': .35})
    assert inside == []
    assert predicted[0] > 0 > predicted[1]


def test_native_identity_keeps_exact_generator_config_and_failure():
    row = {'eligible': True, 'array_sha256': 'a', 'counts': {'0': 1}, 'seed': 11500, 'parameters': {'p': 1},
           'array': 'sealed.npy'}
    key, identity = identify('F1_CONF_01', row, 'structural_final')
    different, _ = identify('F1_CONF_01', row | {'parameters': {'p': 2}}, 'structural_final')
    assert key != different
    assert identity['array_path'] == 'sealed.npy'
    assert identify('F1_CONF_01', row | {'eligible': False}, 'structural_final') == (None, None)
    assert set(SEEDS['confirmation_final']).isdisjoint(SEEDS['direct_development'])
