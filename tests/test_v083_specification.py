"""Checks on corrected inference, finite-domain objectives, and evidence identities."""
from collections import Counter
from statistics import mean

import numpy as np
import pytest

from scripts.v077_mechanics import weighted_quantile
from scripts.v078_structure import field_bounds
from scripts.v080_recalculate import ROOT, read, table
from scripts.v081_baseline import correlations, integer_counts
from scripts.v082_projection import project
from scripts.v083_audit import OUT as AUDIT, exact_tail, fallback_features
from scripts.v083_benchmark import OUT, PLAN


def test_sign_flip_resolution_and_exact_ties():
    assert exact_tail([100, 90, 80, 70, 60, 1], 1e-15) == .03125
    assert exact_tail([100, 90, 80, 70, 60, -1], 1e-15) == .0625
    assert exact_tail([.0022711, 0, 0, 0, 0, 0], 1e-12) == 1.


def test_correlation_exchange_targets_use_full_grid():
    a = np.array([[0, 1, 0, 0], [1, 0, 1, 0], [0, 1, 0, 0], [1, 0, 1, 0]], dtype=np.uint8)
    response = correlations(a, [0, 1], [2])
    assert response[1].tolist() == [.25, .375]
    assert not np.any(a[::2, ::2] == 1)
    assert integer_counts([.25, .25, .50], 6).tolist() == [2, 1, 3]


def test_raw_score_transfer_queue():
    soft = np.array([[[.7, .5, .5], [.7, .5, .5], [.9, .1, .1]]])
    assert project(soft, np.array([1, 1, 1])).tolist() == [[1, 2, 0]]


def test_stress_percentiles_are_weighted_and_not_interpolated():
    assert weighted_quantile([8, 3, 20], [2, 4, 1], 4/7) == 3
    assert weighted_quantile([8, 3, 20], [2, 4, 1], .95) == 20


def test_common_p3_and_descriptor_membership():
    labels = np.load(ROOT/'experiments/pipeline_v0.7.0/run_002_real_microscopy/references/P3/evaluation_only_labels.npy')
    rule = field_bounds((labels == 5).astype(np.uint8))['fiber']
    archived = next(r for r in table(AUDIT/'FIELD_GATE_CONSTANTS.csv') if r['field']=='P3')
    assert rule['max_component_extent_px'] == int(archived['max_component_extent_px'])
    assert rule['max_noise_fraction'] == float(archived['max_noise_fraction'])
    groups = table(AUDIT/'DESCRIPTOR_GROUP_MEMBERSHIP.csv')
    members = lambda role: {r['key'] for r in groups if r['group']==role}
    assert members('historical_inclusive') - members('historical_strict') == {'void.largest_component_fraction'}
    assert len(members('MCRpy_nonoverlap_F1')) == 4
    assert not (members('MCRpy_nonoverlap_F1') & members('prospective_holdout'))


def test_native_multigrid_evidence_and_fixed_designations():
    plan = read(PLAN)
    outcomes = read(OUT/'GEOMETRY.json')['observations']
    assert {(r['field'],r['seed']) for r in outcomes} == {(f,s) for f in plan['fields'] for s in plan['seeds']}
    targets = read(OUT/'TARGET_REGISTRY.json')['observations']
    assert all(all(shape[1] == 3 for shape in row['shape_by_descriptor'].values()) for row in targets)
    for row in outcomes:
        assert [s['shape'][0] for s in row['stages']] == plan['method']['resolution']
        assert all(s['nit'] <= 250 and s['nfev'] >= s['nit'] for s in row['stages'])
        assert row['native']['native_counts'] != row['counts_target']
        assert row['projected']['native_counts'] == row['counts_target']
        assert 'void.fragmentation' in row['projected']['failures']
        assert not row['eligible']
    slots = read(OUT/'NATIVE_DESIGNATIONS.json')['observations']
    assert [(s['field'], s['seed']) for s in slots] == [(f,12720) for f in plan['fields']]
    assert all(s['Ex'] is None and s['Ey'] is None for s in slots)


def test_pair_recalculation_and_selected_fallback():
    record = read(AUDIT/'STATISTICAL_INTERPRETATION.json')['p3_code_revision'][1]
    assert record['PAIR_06_diff'] == pytest.approx(-.05472497076226865)
    assert record['pairs_01_to_05_positive'] == 3
    caps = table(AUDIT/'CAP_DECOMPOSITION.csv')
    for r in caps:
        parts = ('accepted_error_component', 'accepted_clipping_component', 'missing_penalty_component')
        assert sum(float(r[x]) for x in parts) == pytest.approx(float(r['total']))
    lookup = {tuple(r[k] for k in ('field','representation','candidate','seed')) for r in
              table(AUDIT/'PROSPECTIVE_FALLBACK_FEATURES.csv') if r['eligible_candidate']=='True'}
    counts = Counter(key[:2] for key in lookup)
    assert counts == {('F1_CONF_01','R0'):33, ('F1_CONF_01','R1'):28, ('F1_CONF_02','R0'):1}
    finalists = table(AUDIT/'PROSPECTIVE_FINAL_LOGICAL_SLOTS.csv')
    assert len(finalists) == 15 and len({r['key'] for r in finalists}) == 6
    assert fallback_features(dict(features=['f'], impute=[0], range_lo=[-1], range_hi=[1]), {'f':1+1e-11})[0][-1] is None


def test_fixed_pairs_and_whole_generator_aggregate():
    expected = {'F1_EXT_02': .010717459226661716, 'F1_EXT_04': -.005812701656257385}
    rows = table(AUDIT/'WHOLE_GENERATOR_PER_SEED.csv')
    for f, value in expected.items():
        assert mean(float(r['gain']) for r in rows if r['field']==f) == pytest.approx(value)
    ledger = table(AUDIT/'FIXED_FIBER_PAIR_LEDGER.csv')
    assert len(ledger) == 8 and sum(r['native_pair_complete']=='True' for r in ledger) == 3
    assert next(r['eligible'] for r in ledger if r['field']=='F1_EXT_02' and r['seed']=='12401') == 'False'
