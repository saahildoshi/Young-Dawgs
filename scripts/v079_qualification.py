"""Qualify the selected nested F1 mechanism on a fresh discovery seed partition."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

import numpy as np

from scripts.v077_geometry import load_generator, stable_candidates
from scripts.v078_cohort import COHORT
from scripts.v078_sources import REPO, now, read, sha, write
from scripts.v079_ablations import HYBRID, ORIGINAL, ROOT as ABLATIONS, case_inputs, generate_observation, min_hamming
from scripts.v079_hybrid import generate_microstructure
from scripts.v079_protocol import RUN, SEEDS

ROOT = RUN / 'hybrid_generator'
LOCK = ROOT / 'HYBRID_QUALIFICATION_PLAN.json'
RESULTS = ROOT / 'HYBRID_QUALIFICATION.json'


def register():
    outcomes = ABLATIONS / 'ABLATION_OUTCOMES.json'
    write(LOCK, {'registered_utc': now(), 'ablation_sha256': sha(outcomes),
                 'generator_sha256': sha(HYBRID), 'baseline_sha256': sha(ORIGINAL),
                 'qualification_source_sha256': sha(Path(__file__)),
                 'mechanism': {'ranked_void': True}, 'seeds': SEEDS['qualification'],
                 'criterion': 'Each discovery field at least 11/12 valid, Hamming above .10, exact neutral replay and seeded replay.'})


def replay(task):
    method, seed, options = task
    got = generate_microstructure(seed, options)
    ref = (load_generator(ORIGINAL) if method == 'neutral' else load_generator(HYBRID)).generate_microstructure(seed, options)
    return bool(np.array_equal(got, ref))


def execute():
    state = read(LOCK)
    if state['generator_sha256'] != sha(HYBRID) or state['baseline_sha256'] != sha(ORIGINAL):
        raise ValueError('Unsealed candidate source')
    fields = read(COHORT)['sampled_fields']
    tasks = [('hybrid_generator', field, 'R1', seed, state['mechanism'], case_inputs(row), stable_candidates()['F00'])
             for field, row in fields.items() for seed in state['seeds']]
    baseline = stable_candidates()['F00']
    replay_tasks = [('neutral', seed, baseline | {'phase_counts': row['exact_phase_counts']})
                    for row in fields.values() for seed in state['seeds'][:2]]
    replay_tasks += [('ranked_void', state['seeds'][0], baseline | {'phase_counts': row['exact_phase_counts'],
                      'mechanisms': state['mechanism'] | {'target': case_inputs(row)['target']}})
                     for row in fields.values()]
    with ProcessPoolExecutor(max_workers=5) as pool:
        observations = list(pool.map(generate_observation, tasks, chunksize=1))
        replays = list(pool.map(replay, replay_tasks, chunksize=1))
    summary = {}
    for field in fields:
        rows = [row for row in observations if row['field'] == field]
        summary[field] = {'valid': sum(row['eligible'] for row in rows), 'total': len(rows),
                          'visible_loss': mean(row['visible_loss'] for row in rows),
                          'strict_loss': mean(row['strict_loss'] for row in rows), 'min_hamming': min_hamming(rows)}
    qualified = all(replays) and all(row['valid'] >= 11 and row['min_hamming'] >= .10 for row in summary.values())
    write(RESULTS, {'status': 'PASS' if qualified else 'FAIL', 'neutral_pixel_replay': replays[:8],
                    'ranked_void_replay': replays[8:], 'summary': summary,
                    'observations': observations, 'qualification_plan_sha256': sha(LOCK)})
    print('Hybrid qualification', qualified, summary, flush=True)


if __name__ == '__main__':
    import sys

    (register if sys.argv[1] == 'register' else execute)()
