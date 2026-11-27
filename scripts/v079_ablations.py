"""Execute source-sealed, effort-matched discovery experiments on native F1 labels."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import mean
import sys
from time import perf_counter

import numpy as np

from scripts.v077_geometry import load_generator, stable_candidates
from scripts.v078_cohort import COHORT
from scripts.v078_sources import REPO, array_sha, now, read, sha, write
from scripts.v078_structure import (VISIBLE_SCALES, WITHHELD_SCALES, eligible, field_bounds, reference_labels,
                                    score, visible, withheld)
from scripts.v079_discovery import LLM, ORIGINAL, PRIMARY, csv_write, strict
from scripts.v079_hybrid import generate
from scripts.v079_protocol import OLD, RUN, SEEDS

ROOT = RUN / 'mechanism_ablations'
PLAN = ROOT / 'ABLATION_PLAN_FROZEN.json'
HYBRID = REPO / 'scripts/v079_hybrid.py'
CONFIGS = {
    'ORIGINAL': {}, 'ORIGINAL_6': {'fiber_budget': 6}, 'RETARGET': {'retarget': True},
    'RANGE_1': {'retarget': True, 'wider': {'radius_scale': .84, 'contact_scale': .20}, 'fiber_size_spread': .32},
    'RANGE_2': {'retarget': True, 'wider': {'radius_scale': .90, 'contact_scale': .35}, 'fiber_size_spread': .45},
    'RANGE_3': {'retarget': True, 'wider': {'radius_scale': .96, 'contact_scale': .50}, 'fiber_size_spread': .58},
    'RANGE_4': {'retarget': True, 'wider': {'radius_scale': 1.03, 'contact_scale': .60}, 'fiber_size_spread': .70},
    'RANKED_FIBER': {'ranked_fiber': True}, 'RANKED_VOID': {'ranked_void': True},
    'COMBINED': {'ranked_fiber': True, 'ranked_void': True},
    'COMBINED_6': {'ranked_fiber': True, 'ranked_void': True, 'fiber_budget': 6},
    'C1_R1': {'llm': 'C1'}, 'C2_R1': {'llm': 'C2'},
    'C1_R1_6': {'llm': 'C1', 'fiber_budget': 6}, 'C2_R1_6': {'llm': 'C2', 'fiber_budget': 6},
}


def historical_llm(trajectory):
    source = LLM / f'V078_{PRIMARY}_{trajectory}' / 'generator_r1.py'
    development = read(source.parent / 'DEVELOPMENT_R1.json')
    return source, development['parameters']


def register():
    if PLAN.exists():
        raise FileExistsError(PLAN)
    paths = [Path(__file__), HYBRID, ORIGINAL, COHORT] + [historical_llm(trial)[0] for trial in ('C1', 'C2')]
    identities = {
        'mechanisms': CONFIGS, 'frozen_utc': now(), 'sources': {path.relative_to(REPO).as_posix(): sha(path) for path in paths},
        'primary': PRIMARY, 'primary_seeds': SEEDS['ablation'], 'retrospective_seeds': SEEDS['ablation'][:4],
        'retrospective_conditions': ['ORIGINAL', 'RETARGET', 'RANGE_1', 'RANKED_VOID', 'RANKED_FIBER', 'COMBINED'],
        'common_capacity': '12 outer fiber candidates and 24 void builders for comparative mechanism arms. Six outer fiber candidates for paired effort sensitivity; original C1/C2 run unchanged in reproduction arms.',
        'geometry_only': True, 'selection': 'Prefer a simple variant with >=7/8 valid primary seeds, improved strict loss relative to original and no greater than 0.1 discovery-field median strict loss degradation among retrospective fields.',
        'failure': 'Retain all failures with structural loss 5. Common 0.10 pairwise categorical diversity floor.',
    }
    write(PLAN, identities)


def trace_llm(source, seed, parameters, budget, effort):
    module = load_generator(source)
    if budget is not None:
        module.MAX_CANDIDATES = budget
        module.MAX_VOID_FIELDS = min(module.MAX_VOID_FIELDS, 24)
    counts = Counter()
    file = module.generate_microstructure.__code__.co_filename

    def profile(frame, event, _):
        if event == 'call' and frame.f_code.co_filename == file:
            counts[frame.f_code.co_name] += 1

    try:
        sys.setprofile(profile)
        return module.generate_microstructure(seed, parameters)
    finally:
        sys.setprofile(None)
        effort.update(fiber_candidates=counts['_pack_fibers'], void_candidates=counts['_make_voids'],
                      related_calls=dict(counts))


def case_inputs(row):
    labels = reference_labels(row)
    return {'target': visible(labels), 'bounds': field_bounds(labels), 'counts': row['exact_phase_counts'],
            'strict': strict(withheld(labels))}


def output_paths(stage, field, name, seed):
    return RUN / stage / 'arrays' / field / name / f'seed_{seed}.npy'


def generate_observation(task):
    stage, field, name, seed, config, data, base = task
    flags = config.copy()
    trajectory = flags.pop('llm', None)
    parameters = base | {'phase_counts': data['counts']}
    if 'fiber_size_spread' in flags:
        parameters['fiber_size_spread'] = flags.pop('fiber_size_spread')
    if flags.get('retarget'):
        flags['retarget'] = data['target']
    if flags.get('ranked_fiber') or flags.get('ranked_void'):
        flags['target'] = data['target']
    if flags:
        parameters['mechanisms'] = flags
    effort = {}
    start = perf_counter()
    array = None
    try:
        if trajectory:
            path, llm_params = historical_llm(trajectory)
            array = trace_llm(path, seed, llm_params, flags.get('fiber_budget'), effort)
        else:
            array = generate(seed, parameters, effort)
        failure = eligible(array, data['counts'], data['bounds'])
        if perf_counter() - start > 90:
            failure.append('GENERATION_EXCEEDED_90S')
    except (ValueError, RuntimeError) as error:
        failure = [f'{type(error).__name__}: {error}']
    elapsed = perf_counter() - start
    observed = {'field': field, 'method': name, 'seed': seed, 'eligible': not failure, 'failures': failure,
                'seconds': elapsed, 'effort': effort, 'parameters': parameters}
    if array is not None:
        output = output_paths(stage, field, name, seed)
        output.parent.mkdir(parents=True, exist_ok=True)
        np.save(output, array, allow_pickle=False)
        observed.update(array=output.relative_to(REPO).as_posix(), array_sha256=sha(output),
                        semantic_sha256=array_sha(array), counts={str(k): int((array == k).sum()) for k in range(3)})
    if not failure:
        measure = visible(array)
        target = data['target']
        scored = score(measure, target, VISIBLE_SCALES)
        observed.update(visible=measure, visible_loss=scored['loss'], visible_errors=scored['errors_by_descriptor'])
        if 'strict' in data:
            other = score(withheld(array), data['strict'], WITHHELD_SCALES)
            observed.update(strict_loss=other['loss'], strict_errors=other['errors_by_descriptor'])
    else:
        observed.update(visible_loss=5., strict_loss=5.)
    return observed


def min_hamming(rows):
    arrays = [np.load(REPO / row['array'], allow_pickle=False) for row in rows if row['eligible']]
    return min((float(np.mean(left != right)) for left, right in combinations(arrays, 2)), default=None)


def execute():
    state = read(PLAN)
    for path, value in state['sources'].items():
        if sha(REPO / path) != value:
            raise ValueError(f'Unregistered source {path}')
    inputs = read(COHORT)['sampled_fields']
    base = stable_candidates()['F00']
    tasks = []
    for field, row in inputs.items():
        data = case_inputs(row)
        methods = CONFIGS if field == PRIMARY else {m: CONFIGS[m] for m in state['retrospective_conditions']}
        seeds = state['primary_seeds'] if field == PRIMARY else state['retrospective_seeds']
        tasks.extend(('mechanism_ablations', field, method, seed, config, data, base)
                     for method, config in methods.items() for seed in seeds)
    with ProcessPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(generate_observation, tasks, chunksize=1))
    summary = {}
    for field in inputs:
        summary[field] = {}
        for method in sorted({r['method'] for r in rows if r['field'] == field}):
            cohort = [r for r in rows if r['field'] == field and r['method'] == method]
            summary[field][method] = {
                'slots': len(cohort), 'valid': sum(row['eligible'] for row in cohort),
                'strict_loss': mean(row['strict_loss'] for row in cohort),
                'visible_loss': mean(row['visible_loss'] for row in cohort),
                'fiber_candidates_mean': mean(row['effort'].get('fiber_candidates', 0) for row in cohort),
                'void_candidates_mean': mean(row['effort'].get('void_candidates', 0) for row in cohort),
                'generation_seconds_mean': mean(row['seconds'] for row in cohort), 'min_hamming': min_hamming(cohort),
            }
    write(ROOT / 'ABLATION_OUTCOMES.json', {'summary': summary, 'observations': rows, 'plan_sha256': sha(PLAN)})
    csv_write(ROOT / 'ABLATION_OUTCOMES.csv', rows)
    print(f'Completed {len(rows)} preregistered mechanism and range diagnostic slots.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['register', 'execute'])
    args = parser.parse_args()
    (register if args.stage == 'register' else execute)()
