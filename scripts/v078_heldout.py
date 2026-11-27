"""Run the frozen independent stochastic structural cohort with no repair or new selection."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from statistics import mean
import subprocess
import sys

from scripts.v078_cohort import COHORT
from scripts.v078_llm import audit
from scripts.v078_sources import REPO, RUN, now, read, sha, write
from scripts.v078_structure import DECISIONS, FAILURE_CAP, PRIVATE, PROTOCOL, RUNTIME_LIMIT, SEED_FILE, run_candidate, verify


PLAN = PRIVATE / 'EXECUTION_PLAN_FROZEN.json'
RESULTS = PRIVATE / 'STRUCTURAL_RESULTS.json'


def identity_key(row):
    typed = [row['field'], row['source_sha256'], row['parameters']]
    return hashlib.sha256(json.dumps(typed, sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()


def register():
    if PLAN.exists():
        raise FileExistsError('Held-out structure plan already sealed')
    verify()
    lock = read(DECISIONS)
    if sha(PROTOCOL) != lock['structural_protocol_sha256'] or any(sha(REPO / path) != expected
        for path, expected in lock['decision_inputs'].items()
    ):
        raise ValueError('Representation selection identity changed')
    groups = {}
    cases = []
    for item in lock['selections']:
        key = identity_key(item) if item['eligible_selection'] else None
        if key:
            source = REPO / item['source_path']
            if sha(source) != item['source_sha256']:
                raise ValueError('Selected generator differs from its sealed source')
            groups.setdefault(key, {'field': item['field'], 'parameters': item['parameters'],
                                    'source_path': item['source_path'], 'source_sha256': item['source_sha256']})
        cases.append({'case_id': item.get('trial') or f"{item['field']}_{item['condition']}", 'run_key': key, **item})
    write(PLAN, {'frozen_utc': now(), 'source_sha256': sha(__file__), 'representation_sha256': sha(DECISIONS),
                 'sources': groups, 'cases': cases, 'seed_registry_sha256': sha(SEED_FILE), 'cohort_sha256': sha(COHORT)})


def plan():
    data = read(PLAN)
    for path, key in ((DECISIONS, 'representation_sha256'), (Path(__file__), 'source_sha256'),
                      (SEED_FILE, 'seed_registry_sha256'), (COHORT, 'cohort_sha256')):
        if sha(path) != data[key]:
            raise ValueError(f'Frozen held-out identity changed: {path}')
    return data


def worker(key):
    row = plan()['sources'][key]
    source = REPO / row['source_path']
    if sha(source) != row['source_sha256'] or audit(source.read_text(encoding='utf-8')):
        raise ValueError('Held-out source fails its audit')
    run_candidate(source, row['parameters'], row['field'], PRIVATE / 'realizations' / key[:20], 'heldout')


def failed(seed, detail):
    return {'identity': {'seed': seed}, 'status': 'FAILED', 'failures': [detail],
            'visible_loss': FAILURE_CAP, 'withheld_loss': FAILURE_CAP}


def finish_worker(key):
    folder = PRIVATE / 'realizations' / key[:20]
    summary = folder / 'SUMMARY.json'
    seeds = read(SEED_FILE)['heldout']
    if not summary.exists():
        folder.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, '-m', 'scripts.v078_heldout', 'worker', key]
        with (folder / 'worker.log').open('w', encoding='utf-8') as log:
            try:
                proc = subprocess.run(cmd, cwd=REPO, stdout=log, stderr=subprocess.STDOUT,
                                      timeout=len(seeds) * (2 * RUNTIME_LIMIT + 10.) + 20., check=False)
            except subprocess.TimeoutExpired:
                error = 'REGISTERED_WORKER_TIMEOUT'
            else:
                error = f'WORKER_EXIT_{proc.returncode}'
        if not summary.exists():
            rows = [read(item) if (item := folder / f'seed_{seed}.json').is_file() else failed(seed, error)
                    for seed in seeds]
            write(summary, {'visible_loss': mean(r['visible_loss'] for r in rows),
                            'withheld_loss': mean(r['withheld_loss'] for r in rows), 'rows': rows, 'failure': error,
                            'accepted': sum(r['status'] == 'ELIGIBLE' for r in rows), 'attempted': len(seeds), 'eligible': False})
    obs = read(summary)
    print(key[:12], obs['accepted'], obs['attempted'], obs['withheld_loss'], flush=True)
    return key, {'summary_path': summary.relative_to(REPO).as_posix(), 'sha256': sha(summary), 'summary': obs}


def execute():
    if RESULTS.exists():
        raise FileExistsError('Held-out structure results already sealed')
    lock = plan()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(finish_worker, sorted(lock['sources'])))
    seeds = read(SEED_FILE)['heldout']
    outcomes = []
    for case in lock['cases']:
        group = results.get(case['run_key'])
        if group:
            out = group['summary']
        else:
            out = {'rows': [failed(seed, 'NO_ELIGIBLE_DEVELOPMENT_REPRESENTATION') for seed in seeds],
                   'attempted': len(seeds), 'accepted': 0, 'eligible': False,
                   'visible_loss': FAILURE_CAP, 'withheld_loss': FAILURE_CAP}
        outcomes.append(case | {'outcome': out, 'realization_summary_sha256': group['sha256'] if group else None})
    write(RESULTS, {'recorded_utc': now(), 'plan_sha256': sha(PLAN), 'outcomes': outcomes,
                    'distinct_representation_inputs': len(results),
                    'physical_or_specimen_level_generalization': 'UNRESOLVED'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('register', 'worker', 'execute'))
    parser.add_argument('key', nargs='?')
    args = parser.parse_args()
    if args.stage == 'worker':
        worker(args.key)
    else:
        globals()[args.stage]()
