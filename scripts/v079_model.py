"""Grouped discovery-only modeling using authenticated historical H2 mechanics."""
import argparse
from itertools import chain
from pathlib import Path

import numpy as np

from scripts.v078_cohort import COHORT
from scripts.v078_mechanics import PROTOCOL as NATIVE_PROTOCOL
from scripts.v078_sources import REPO, now, read, sha, write
from scripts.v078_structure import VISIBLE_SCALES, reference_labels, visible
from scripts.v079_descriptors import DEFINITIONS, ENHANCED_SCALES, MECHANICAL_SCALES, WITHHELD_SCALES, describe
from scripts.v079_discovery import csv_write
from scripts.v079_protocol import OLD, RUN

ROOT = RUN / 'grouped_model_validation'
PLAN = ROOT / 'GROUPED_PLAN_FROZEN.json'
RESULT = ROOT / 'GROUPED_MODEL_RESULTS.json'
DATA = RUN / 'mechanical_training_data/DISCOVERY_H2_DATASET.json'
ALPHA = .25
COMPOSITION = ('fiber_fraction', 'void_fraction')
STD = tuple(VISIBLE_SCALES)
ENH = tuple(ENHANCED_SCALES)
MI = tuple(MECHANICAL_SCALES)
MODELS = {
    'M0': COMPOSITION, 'M1': COMPOSITION + STD, 'M2': COMPOSITION + STD + ENH,
    'M3': COMPOSITION + MI, 'M4': COMPOSITION + STD + MI,
}


def register():
    write(PLAN, {'registered_utc': now(), 'model_source_sha256': sha(Path(__file__)),
                 'dataset_scope': 'v0.7.8 accepted F1 source arrays at H2 only. SHA deduplicated. Four scan groups.',
                 'models': MODELS, 'alpha': ALPHA, 'folds': 'Leave one group out. Group-equal fitting and reporting.',
                 'absolute': 'Intercept and train-only scaling and median imputation.',
                 'relative': 'No intercept, reference-relative feature and directional response differences.',
                 'omit_F1_EXT_02': 'Repeat all folds with the influential scan group removed.',
                 'O2_gate': 'M4 relative joint prediction MAE improves over M1 and M2 on average and in >=3 of 4 groups; improves on both after omission. Otherwise report O2 as exploratory discovery only.',
                 'extrapolation': 'Flag any input feature outside discovery training ranges. Apply O1 fallback for production use.',
                 'withheld_definition': WITHHELD_SCALES})


def authorize(case_paths, digest, native_index):
    values = {}
    for direction, path in case_paths.items():
        record = read(REPO / path)
        identity = record['identity']
        if (not record['accepted'] or native_index.get(path) != digest or
                identity['geometry_array_sha256'] != digest or identity['direction'] != direction or
                identity['mesh_level'] != 2 or identity['route'] != 'scalar' or
                identity['protocol_sha256'] != sha(NATIVE_PROTOCOL)):
            raise ValueError(f'Native training record rejected: {path}')
        values[direction] = record['E_MPa']
    return values


def build():
    comparative = read(OLD / 'generalization_analysis/COMPARATIVE_ANALYSIS.json')
    sources = read(COHORT)['sampled_fields']
    native = read(OLD / 'reproducibility/NATIVE_AUTHENTICATION.json')['observations']
    native_index = {row['compact_result']: row['input_array_sha256'] for row in native if row['status'] == 'AUTHENTICATED'}
    structural = {(r['field'], r['case'], r['seed']): r for r in read(
        OLD / 'generalization_analysis/STRUCTURAL_ANALYSIS.json')['rows']}
    calibrations = read(OLD / 'protocol/FINAL_REPRESENTATIONS_FROZEN.json')
    provenance = [row for row in comparative['merged_attempts'] if row['complete']]
    known = set()
    rows = []

    def add(source, record, array, digest, native_paths, role, seed=None, generator_source=None, visible_loss=None,
            strict_loss=None):
        field_id = record['field']
        assert sha(REPO / source) == digest
        if digest in known:
            return
        values = authorize(native_paths, digest, native_index)
        known.add(digest)
        features = visible(array) | describe(array) | {'fiber_fraction': float(np.mean(array == 1)),
                                                        'void_fraction': float(np.mean(array == 2))}
        rows.append({'field': field_id, 'group': sources[field_id]['archive_filename_group'],
                     'specimen': None, 'representation': role, 'seed': seed, 'array_path': source,
                     'array_sha256': digest, 'generator_sha256': generator_source, 'mesh': 2,
                     'material_loading_solver_protocol_sha256': sha(NATIVE_PROTOCOL),
                     'counts': {str(k): int((array == k).sum()) for k in range(3)},
                     'properties': values, 'features': features, 'directional_records': native_paths,
                     'phase_by_axis': record.get('phase_by_axis') or {a: record[f'{a}_phase_stress_and_energy'] for a in 'XY'},
                     'visible_loss': visible_loss, 'strict_loss': strict_loss})

    for record in comparative['reference_mechanics']:
        manifest = sources[record['field']]
        add(manifest['categorical_array_path'], record, reference_labels(manifest), record['source_array_sha256'],
            {a: record[f'{a}_record'] for a in 'XY'}, 'REF')
    for record in provenance:
        path = record['mechanical_seed_source']
        info = structural[record['field'], record['case'], record['seed']]
        add(path, record, np.load(REPO / path, allow_pickle=False), info['array_sha256'],
            record['directional_native_compact'], record['case'], record['seed'], info['source_sha256'],
            info['visible_loss'], info['strict_loss'])
    lookup = {row['field']: row for row in rows if row['representation'] == 'REF'}
    write(DATA, {'rows': rows, 'generated_complete_slots': len(provenance), 'unique_array_count': len(rows),
                 'identities': {'reference_cohort': sha(COHORT), 'native_protocol': sha(NATIVE_PROTOCOL),
                                'native_authentication': sha(OLD / 'reproducibility/NATIVE_AUTHENTICATION.json')}})
    csv_write(DATA.with_suffix('.csv'), [row | row['features'] | {f'E{axis}_MPa': val for axis, val in row['properties'].items()}
                                        for row in rows])
    return rows, lookup


def examples(rows, references, endpoint):
    if endpoint == 'absolute':
        return [(row, row['features'], row['properties']) for row in rows]
    out = []
    for row in rows:
        reference = references[row['field']]
        if row['representation'] == 'REF':
            continue
        delta = {k: value - reference['features'][k] if value is not None and reference['features'][k] is not None else
                 None for k, value in row['features'].items()}
        out.append((row, delta, {a: row['properties'][a] / reference['properties'][a] - 1 for a in 'XY'}))
    return out


def fit(train, names, relative):
    x = np.asarray([[feature[k] if feature[k] is not None else np.nan for k in names] for _, feature, _ in train])
    y = np.asarray([[response[a] for a in 'XY'] for _, _, response in train])
    # Relative features with no available source pair have no usable training information.
    impute = [float(np.median(col[np.isfinite(col)])) if np.isfinite(col).any() and not relative else 0. for col in x.T]
    x = np.where(np.isfinite(x), x, impute)
    groups = [row['group'] for row, _, _ in train]
    weight = np.asarray([1 / groups.count(group) for group in groups])
    weight /= weight.sum()
    center = np.zeros(x.shape[1]) if relative else np.average(x, axis=0, weights=weight)
    spread = np.sqrt(np.average((x - center)**2, axis=0, weights=weight))
    spread[spread < 1e-10] = 1.
    x_scaled = (x - center) / spread
    offset = np.zeros(y.shape[1]) if relative else np.average(y, axis=0, weights=weight)
    gram = x_scaled.T @ (weight[:, None] * x_scaled)
    weights = np.linalg.solve(gram + ALPHA * np.eye(len(names)), x_scaled.T @ (weight[:, None] * (y - offset)))
    return dict(features=names, coefficients=weights.tolist(), center=center.tolist(), spread=spread.tolist(),
                offset=offset.tolist(), impute=impute, range_lo=x.min(axis=0).tolist(), range_hi=x.max(axis=0).tolist())


def predict(model, features):
    x = np.array([features[name] if features[name] is not None else fill
                  for name, fill in zip(model['features'], model['impute'], strict=True)])
    limits = (x < np.asarray(model['range_lo']) - 1e-10) | (x > np.asarray(model['range_hi']) + 1e-10)
    value = (x - model['center']) / model['spread'] @ np.asarray(model['coefficients']) + model['offset']
    return value, [key for key, outside in zip(model['features'], limits, strict=True) if outside]


def validate(rows, lookup, endpoint, omit_equivalent=False):
    pool = examples([row for row in rows if not omit_equivalent or row['field'] != 'F1_EXT_02'], lookup, endpoint)
    groups = sorted({row['group'] for row, _, _ in pool})
    output = []
    fits = {}
    for name, features in MODELS.items():
        fits[name] = {}
        for group in groups:
            train = [sample for sample in pool if sample[0]['group'] != group]
            test = [sample for sample in pool if sample[0]['group'] == group]
            assert {row['group'] for row, _, _ in train}.isdisjoint({group})
            model = fit(train, features, endpoint == 'relative')
            fits[name][group] = model
            errors = []
            outside = 0
            for row, values, actual in test:
                predicted, limits = predict(model, values)
                errors.append(predicted - [actual[a] for a in 'XY'])
                outside += bool(limits)
            errors = np.array(errors)
            output.append({'endpoint': endpoint, 'model': name, 'group': group, 'omit_F1_EXT_02': omit_equivalent,
                           'test_count': len(test), 'train_group_count': len(groups) - 1,
                           'mean_joint_MAE': float(np.abs(errors).mean()), 'x_MAE': float(np.abs(errors[:, 0]).mean()),
                           'y_MAE': float(np.abs(errors[:, 1]).mean()), 'x_bias': float(errors[:, 0].mean()),
                           'y_bias': float(errors[:, 1].mean()), 'outside_training_box': outside})
    return output, fits


def execute():
    plan = read(PLAN)
    if plan['model_source_sha256'] != sha(Path(__file__)):
        raise ValueError('Unregistered model source')
    rows, lookup = build()
    reports = []
    crossfit = None
    for endpoint in ('absolute', 'relative'):
        for omit in (False, True):
            output, folds = validate(rows, lookup, endpoint, omit)
            reports.extend(output)
            if endpoint == 'relative' and not omit:
                crossfit = folds['M4']
    relative = [x for x in reports if x['endpoint'] == 'relative']

    def gains(model, omit):
        by_model = {n: {x['group']: x['mean_joint_MAE'] for x in relative
                         if x['model'] == n and x['omit_F1_EXT_02'] == omit} for n in (model, 'M4')}
        return [by_model[model][g] - value for g, value in by_model['M4'].items()]

    diagnostics = {m: gains(m, False) for m in ('M1', 'M2')}
    qualified = all(sum(v) > 0 and sum(g > 0 for g in v) >= 3 and sum(gains(m, True)) > 0 for m, v in diagnostics.items())
    frozen = fit(examples(rows, lookup, 'relative'), MODELS['M4'], True)
    write(RESULT, {'dataset_sha256': sha(DATA), 'model_plan_sha256': sha(PLAN), 'scores': reports,
                   'O2_qualification': 'PASS' if qualified else 'NOT_ESTABLISHED',
                   'all_discovery_model': frozen, 'crossfit': crossfit, 'relative_fold_gains': diagnostics})
    csv_write(ROOT / 'GROUPED_METRICS.csv', reports)
    definitions = []
    for group, scales in (('enhanced', ENHANCED_SCALES), ('mechanical_candidate', MECHANICAL_SCALES),
                          ('truly_withheld', WITHHELD_SCALES)):
        for key, value in scales.items():
            is_directional = key.endswith(('_x', '_y'))
            definitions.append(dict(descriptor=key, definition=DEFINITIONS[key[:-2] if is_directional else key],
                                    group=group, scale=value, units='dimensionless', directional=is_directional,
                                    qualification='fixture tested', calibration_visible=group != 'truly_withheld'))
    csv_write(ROOT / 'DESCRIPTOR_INVENTORY.csv', definitions)
    print(len(rows), 'unique H2 geometries;', 'O2 qualification', qualified, diagnostics, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['register', 'execute'])
    args = parser.parse_args()
    (register if args.stage == 'register' else execute)()
