"""Freeze and run the common-pool F1 reconstruction experiment."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

import numpy as np

from scripts.v077_geometry import stable_candidates
from scripts.v078_cohort import COHORT
from scripts.v078_sources import REPO, now, read, sha, write
from scripts.v078_structure import score, visible, withheld, field_bounds, reference_labels
from scripts.v079_ablations import HYBRID, ORIGINAL, generate_observation, min_hamming
from scripts.v079_descriptors import ENHANCED_SCALES, WITHHELD_SCALES, describe
from scripts.v079_discovery import csv_write, strict
from scripts.v079_model import RESULT as MODEL, predict
from scripts import v079_descriptors
from scripts.v079_protocol import RUN, SEEDS
from scripts.v079_qualification import RESULTS as QUALIFIED
from scripts.v079_sources import DRAW, MANIFEST, METHODS, open_fields

ROOT = RUN / 'calibration_methods'
PRIMARY_COUNT = 16
EXTENDED_COUNT = 32
WEIGHT_SPATIAL = .35
WEIGHT_MECHANICAL = .25
MECHANICAL_SCALE = .05
VALIDATION_MARGIN = .15


def pools():
    standard = list(stable_candidates().values())
    # The extension crosses three original controls at interior admissible values.
    extended = [standard[(i * 3) % len(standard)] | {'fiber_size_spread': s, 'fiber_void_association': a,
                'void_dispersion': d} for i, (s, a, d) in enumerate(zip(
                    [.82, .97, 1.13, 1.26] * 4, [-.55, -.19, .21, .57] * 4,
                    [.76, .87, 1.14, 1.31, 1.31, 1.14, .87, .76] * 2))]
    base = standard + extended
    original = [{'id': f'R0_{i:02d}', 'base': value, 'flags': {}} for i, value in enumerate(base)]
    hybrid = []
    for i, value in enumerate(base):
        # Paired central settings in two mechanism states. Each half contributes 8 per budget tier.
        idx = (i // 16) * 16 + (i % 16 // 2) * 2
        hybrid.append({'id': f'R1_{i:02d}', 'base': base[idx], 'flags': {'ranked_void': True} if i % 2 else {}})
    return {'R0': original, 'R1': hybrid}


def freeze():
    if METHODS.exists():
        raise FileExistsError(METHODS)
    if read(QUALIFIED)['status'] != 'PASS':
        raise ValueError('Hybrid is not qualified')
    if read(MODEL)['O2_qualification'] != 'PASS':
        raise ValueError('Mechanically informed objective is outside the registered qualification gate')
    sources = [Path(__file__), HYBRID, ORIGINAL, Path(v079_descriptors.__file__),
               REPO / 'scripts/v079_model.py', REPO / 'scripts/v079_ablations.py',
               REPO / 'scripts/v078_structure.py', REPO / 'scripts/v079_native.py']
    write(METHODS, {
        'frozen_utc': now(), 'source_sha256': {p.relative_to(REPO).as_posix(): sha(p) for p in sources},
        'confirmation_source_draw_sha256': sha(DRAW), 'hybrid_qualification_sha256': sha(QUALIFIED),
        'model_sha256': sha(MODEL), 'candidate_pools': pools(), 'primary_budget': PRIMARY_COUNT,
        'extended_budget': EXTENDED_COUNT, 'extended_scope': 'Discovery only, with identical depth for both representations',
        'seed_partitions': SEEDS, 'O0': 'Mean historical visible normalized residual.',
        'O1': '0.65*O0 plus 0.35*bounded equal-scale enhanced spatial loss.',
        'O2': '0.75*O0 plus 0.25*mean absolute modeled signed relative response divided by 0.05, capped at 5. Use O1 if residual features exceed training support.',
        'field_conditioning': 'Native counts, historical visible target, enhanced descriptors, public morphology and topology only. Mechanically informed score sees structural differences and frozen discovery weights.',
        'eligibility': 'Candidate must pass all four development slots, have minimum Hamming >=0.10. O2 candidates must additionally be within 0.15 historical visible loss of that representation’s best eligible O0.',
        'selection': 'Best mean objective, then lowest candidate ID. Retain null selections and all failures. One unchanged candidate pool per representation.',
        'final_heldout': 'Ten new common structure seeds per selected condition. One balanced mechanical seed, 11500, for every selected prospective condition.',
        'structural_preservation': 'Exact composition and morphology on all held-out attempts, minimum Hamming 0.10, new withheld mean loss within 0.15 units of R0_O0. 0.15 is 15% of one fixed characteristic descriptor scale averaged across descriptors.',
        'withheld_scales': WITHHELD_SCALES, 'enhanced_scales': ENHANCED_SCALES,
        'primary_compares': {'representation': ['R0_O0','R1_O0'], 'objective': ['R0_O0','R0_O2'],
                             'combined': ['R0_O0','R1_O2'], 'learned_vs_hand_designed': ['R1_O1','R1_O2']},
        'mechanics': {'caps': [.05,.10,.20], 'primary_cap': .10, 'mesh': 2, 'directions': ['X','Y'],
                      'practical_reduction': .002, 'practical_basis': '0.20 pp is rounded above historical maximum 0.168 pp paired mesh shift. Confirm sign with same-mesh H3.',
                      'direct': {'field': 'F1_CONF_01', 'representation': 'R0', 'configurations': 2,
                                 'candidate_rule': 'First two eligible R0 candidates by O0 (then ID) with development mean visible loss <= best R0_O0 plus .15.',
                                 'seeds': SEEDS['direct_development'][:2], 'final_seed': 11500,
                                 'selection': 'Lowest mean native reference-relative capped loss, then lowest candidate ID'},
                      'H3': {'field': 'F1_CONF_01', 'methods': ['REF','R0_O0','R1_O2'], 'seed': 11500},
                      'H2_full': {'field': 'F1_CONF_01', 'methods': ['REF','R0_O0'], 'directions': ['Y']}},
        'material': 'Inherited v0.7.8 normalized plane stress explicit void F1 H2 native qualification. Ex/Ey illustrative.',
        'independence': 'Two preregistered fields in one unused archive scan group. No authenticated physical specimen.',
    })


def check_freeze():
    state = read(METHODS)
    for path, digest in state['source_sha256'].items():
        if sha(REPO / path) != digest:
            raise ValueError(f'Frozen methodology source changed: {path}')
    for path, key in ((DRAW, 'confirmation_source_draw_sha256'), (QUALIFIED, 'hybrid_qualification_sha256'), (MODEL, 'model_sha256')):
        if sha(path) != state[key]:
            raise ValueError(f'Frozen evidence changed: {path}')
    return state


def geometric_key(candidate):
    flags = 'V' if candidate['flags'] else 'N'
    # IDs derive from fully specified controls rather than objective choices.
    return flags + '_' + '_'.join(str(candidate['base'][name]) for name in sorted(candidate['base']))


def read_eligible_array(row):
    path = REPO / row['array']
    if sha(path) != row['array_sha256']:
        raise ValueError('Calculated candidate differs from sealed geometry')
    return np.load(path, allow_pickle=False)


def case_data(row):
    labels = reference_labels(row)
    return {'target': visible(labels), 'bounds': field_bounds(labels), 'counts': row['exact_phase_counts'],
            'features': describe(labels)}, labels


def score_geometry(task):
    args, model = task
    record = generate_observation(args)
    if not record['eligible']:
        return record | {'O0': 5., 'O1': 5., 'O2': 5., 'outside_discovery': None}
    data = args[-2]
    geometry_features = describe(read_eligible_array(record))
    ref = data['features']
    spatial = score({k: geometry_features[k] for k in ENHANCED_SCALES},
                    {k: ref[k] for k in ENHANCED_SCALES}, ENHANCED_SCALES)['loss']
    standard = record['visible_loss']
    enhanced = (1 - WEIGHT_SPATIAL) * standard + WEIGHT_SPATIAL * spatial
    feature_delta = {}
    for name in model['features']:
        if name in ('fiber_fraction', 'void_fraction'):
            feature_delta[name] = 0.
        else:
            generated = (record['visible'] | geometry_features)[name]
            target = (data['target'] | ref)[name]
            feature_delta[name] = generated - target if generated is not None and target is not None else None
    predicted, out = predict(model, feature_delta)
    prediction_cost = min(5., float(np.abs(predicted).mean()) / MECHANICAL_SCALE)
    objective = enhanced if out else (1 - WEIGHT_MECHANICAL) * standard + WEIGHT_MECHANICAL * prediction_cost
    return record | {'O0': standard, 'O1': enhanced, 'O2': objective, 'spatial_loss': spatial,
                     'estimated_relative_XY': predicted.tolist(), 'outside_discovery': out,
                     'geometry_features': geometry_features}


def choose(records, objective, budget, threshold=True):
    allowed = [row for row in records if row['eligible'] and row['pool_index'] < budget]
    if not allowed:
        return None
    if objective == 'O2' and threshold:
        best_o0 = min(row['O0'] for row in allowed)
        allowed = [row for row in allowed if row['O0'] <= best_o0 + VALIDATION_MARGIN]
    return min(allowed, key=lambda row: (row[objective], row['candidate']))


def candidate_summary(configs, by_geometry):
    outcomes = []
    for idx, row in enumerate(configs):
        cohort = by_geometry[geometric_key(row)]
        diversity = min_hamming(cohort)
        means = {name: mean(r[name] for r in cohort) for name in ('O0', 'O1', 'O2')}
        outcomes.append(means | {'candidate': row['id'], 'pool_index': idx, 'base': row['base'], 'flags': row['flags'],
                                 'eligible': all(r['eligible'] for r in cohort) and diversity is not None and diversity >= .10,
                                 'valid': sum(r['eligible'] for r in cohort), 'min_hamming': diversity,
                                 'outside_discovery_slots': sum(bool(r['outside_discovery']) for r in cohort),
                                 'development_array_keys': [r.get('array_sha256') for r in cohort]})
    return outcomes


def assess_final(task):
    record = generate_observation(task)
    if not record['eligible']:
        return record | {'new_withheld_loss': 5., 'historical_strict_loss': 5.}
    data = task[-2]
    array = read_eligible_array(record)
    values = describe(array, include_withheld=True)
    new = score({k: values[k] for k in WITHHELD_SCALES}, data['withheld'], WITHHELD_SCALES)
    from scripts.v078_structure import WITHHELD_SCALES as HISTORICAL_SCALES
    historical = score(withheld(array), data['strict'], HISTORICAL_SCALES)
    return record | {'new_withheld_loss': new['loss'], 'new_residuals': new['errors_by_descriptor'],
                     'historical_strict_loss': historical['loss'], 'historical_residuals': historical['errors_by_descriptor']}


def run(stage):
    state = check_freeze()
    discovery = stage == 'discovery'
    fields = read(COHORT)['sampled_fields'] if discovery else read(MANIFEST)['fields']
    predictions = read(MODEL)
    budget = EXTENDED_COUNT if discovery else PRIMARY_COUNT
    configs = {k: v[:budget] for k, v in state['candidate_pools'].items()}
    development = SEEDS[f'{stage}_development']
    stage_root = ROOT / stage
    selection_path = stage_root / 'SELECTIONS_FROZEN.json'
    if selection_path.exists():
        raise FileExistsError(selection_path)
    all_cases = []
    decisions, details = {}, {}
    for field, row in fields.items():
        inputs, labels = case_data(row)
        model = predictions['crossfit'][row['archive_filename_group']] if discovery else predictions['all_discovery_model']
        unique = {geometric_key(c): c for values in configs.values() for c in values}
        all_cases.extend((('calibration_methods/' + stage, field, name, seed, c['flags'], inputs, c['base']), model)
                         for name, c in unique.items() for seed in development)
    with ProcessPoolExecutor(max_workers=6) as pool:
        development_rows = list(pool.map(score_geometry, all_cases, chunksize=1))
    write(stage_root / 'DEVELOPMENT_OBSERVATIONS.json', development_rows)
    for field in fields:
        decisions[field] = {}
        details[field] = {}
        group = {}
        for row in development_rows:
            if row['field'] == field:
                group.setdefault(row['method'], []).append(row)
        for representation, candidate_pool in configs.items():
            summaries = candidate_summary(candidate_pool, group)
            details[field][representation] = summaries
            for objective in ('O0', 'O1', 'O2'):
                decisions[field][f'{representation}_{objective}'] = choose(summaries, objective, PRIMARY_COUNT)
                if discovery:
                    decisions[field][f'{representation}_{objective}_extended'] = choose(summaries, objective, EXTENDED_COUNT)
        decisions[field]['TRANSFER'] = details[field]['R0'][0]
    write(selection_path, {'frozen_utc': now(), 'stage': stage, 'methods_sha256': sha(METHODS),
                           'selections': decisions, 'candidate_summaries': details})
    flat = []
    for field, by_rep in details.items():
        for rep, rows in by_rep.items():
            for objective in ('O0', 'O1', 'O2'):
                chosen = decisions[field][f'{rep}_{objective}']
                flat.extend(row | {'field': field, 'representation': rep, 'objective': objective,
                                   'selected': chosen is not None and row['candidate'] == chosen['candidate'],
                                   'mechanical_query_count': 0} for row in rows)
    csv_write(stage_root / 'CALIBRATION_OUTCOMES.csv', flat)
    print(stage, 'structural selections frozen', {f: {m: r['candidate'] if r else None for m, r in methods.items()}
                                                   for f, methods in decisions.items()}, flush=True)
    final_tasks = []
    arraymap = {}
    for field, row in fields.items():
        data, labels = case_data(row)
        data.update(withheld={k: v for k, v in describe(labels, include_withheld=True).items() if k in WITHHELD_SCALES},
                    strict=strict(withheld(labels)))
        for method, c in decisions[field].items():
            if c is None:
                continue
            name = geometric_key(c)
            key = (field, name)
            if key not in arraymap:
                final_tasks.extend((f'heldout_geometry/{stage}', field, name, seed, c['flags'], data, c['base'])
                                   for seed in SEEDS[f'{stage}_final'])
            arraymap.setdefault(key, []).append(method)
    with ProcessPoolExecutor(max_workers=6) as pool:
        observed = list(pool.map(assess_final, final_tasks, chunksize=1))
    outputs = [r | {'method': method} for r in observed for method in arraymap[r['field'], r['method']]]
    for field, methods in decisions.items():
        for method, selected in methods.items():
            if selected is None:
                outputs.extend({'field': field, 'method': method, 'seed': seed, 'eligible': False,
                                'new_withheld_loss': 5., 'historical_strict_loss': 5., 'visible_loss': 5.,
                                'failures': ['NO_ELIGIBLE_CANDIDATES']} for seed in SEEDS[f'{stage}_final'])
    destination = RUN / 'heldout_geometry' / stage / 'FINAL_STRUCTURAL.json'
    write(destination, {'cohort': stage, 'selection_sha256': sha(selection_path), 'observations': outputs})
    csv_write(destination.with_suffix('.csv'), outputs)
    print(stage, len(outputs), 'held-out structural slots complete', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['freeze', 'discovery', 'confirmation'])
    args = parser.parse_args()
    if args.stage == 'freeze':
        freeze()
    else:
        if args.stage == 'confirmation' and not MANIFEST.exists():
            open_fields(Path.home() / 'Downloads')
        run(args.stage)
