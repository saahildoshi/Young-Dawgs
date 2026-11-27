"""Profile a diagnostic replay of each attempted representation on the first development seed."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

from scripts.v077_geometry import load_generator
from scripts.v078_calibration import EXTENDED
from scripts.v078_llm import eval_path, registered, source_path
from scripts.v078_sources import REPO, RUN, read, sha, write
from scripts.v078_structure import SEED_FILE
from scripts.v078_transfer import adapter_path


OUTPUT = RUN / 'reproducibility/GENERATOR_WORK_DIAGNOSTICS.json'


def inspect(case):
    src, params, original, candidate = case
    path = Path(src)
    if sha(path) != original['identity']['source_sha256']:
        raise ValueError('Replay source differs from development identity')
    sample = load_generator(path)
    calls = Counter()
    target_file = sample.generate_microstructure.__code__.co_filename

    def trace(frame, event, arg):
        if event == 'call' and frame.f_code.co_filename == target_file:
            calls[frame.f_code.co_name] += 1

    began = perf_counter()
    error = None
    try:
        sys.setprofile(trace)
        array = sample.generate_microstructure(original['identity']['seed'], params)
    except Exception as exc:
        error = f'{type(exc).__name__}: {exc}'
    finally:
        sys.setprofile(None)
    if error:
        if (original['status'] == 'ELIGIBLE') or error not in original['failures']:
            raise ValueError('Profiled generation did not reproduce its original outcome')
    else:
        retained = np.load(REPO / original['relative_array_path'], allow_pickle=False)
        if not np.array_equal(array, retained):
            raise ValueError('Profiled candidate differs from original categorical array')
    return candidate | {
        'seed': original['identity']['seed'],
        'source_sha256': original['identity']['source_sha256'], 'source_path': path.relative_to(REPO).as_posix(),
        'recorded_original_generation_seconds': original.get('generator_seconds'),
        'profile_replay_seconds': perf_counter() - began,
        'fiber_packing_candidate_calls': calls['_pack_fibers'],
        'void_field_builder_calls': calls['_make_voids'],
        'python_functions_observed': dict(calls), 'error': error,
    }


def execute():
    first = read(SEED_FILE)['development'][0]
    cases = []
    for ref, study in read(EXTENDED)['trajectories'].items():
        for row in study['evaluations']:
            recorded = read(REPO / row['summary_path'])['rows']
            source = next(x for x in recorded if x['identity']['seed'] == first)
            cases.append((str(adapter_path('F1')), row['parameters'], source,
                          {'field': ref, 'method': 'shared_A_B', 'candidate': row['candidate']}))
    for trial, info in registered()['trials'].items():
        for turn in (1, 2):
            observed = read(eval_path(trial, turn))
            source = next(row for row in observed['rows'] if row.get('identity', {}).get('seed') == first)
            cases.append((str(source_path(trial, turn)), observed['parameters'], source,
                          {'field': info['field'], 'method': 'C', 'trial': trial, 'candidate': observed['candidate']}))
    with ProcessPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(inspect, cases))
    write(OUTPUT, {'scope': 'Diagnostic replay of one common development seed, over all generator settings and originals. Profiling wall time has overhead. Each original timed execution remains independently retained.',
                   'developer_seed': first, 'model_billed_tokens_and_cost': None,
                   'internal_geometry_diagnostics': result})
    print(f'Profiled {len(result)} generator settings at the first development seed.', flush=True)


if __name__ == '__main__':
    execute()
