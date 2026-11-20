"""Run the registered held-out mechanics in two reproducible local stages."""
import argparse

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v075_protocol import RUN, TRIALS, now
from scripts.v075_trials import FROZEN, evaluate, native, verify_freeze

STRUCTURES = RUN / 'frozen_scripts/HELDOUT_ARRAYS_FROZEN.json'


def structural_evidence(trial, revision, seeds):
    folder = RUN / 'structures' / trial / f'r{revision}/heldout'
    summary = folder / 'SUMMARY.json'
    structure = read(summary)
    if [r['seed'] for r in structure['rows']] != seeds:
        raise ValueError(f'Incomplete or inconsistent held-out seeds for {trial} revision {revision}')
    files = [summary]
    for row in structure['rows']:
        seed = row['seed']
        files.append(folder / f'seed_{seed}.json')
        if row['status'] != 'GENERATED':
            continue
        array = folder / f'seed_{seed}.npy'
        if sha(array) != row['array_file_sha256']:
            raise ValueError(f'Generated array changed: {array}')
        files.extend([array, folder / f'seed_{seed}.png'])
    return {path.relative_to(REPO).as_posix(): sha(path) for path in files}


def verify_structure_freeze():
    evidence = read(STRUCTURES)
    if evidence['collective_freeze_sha256'] != sha(FROZEN):
        raise ValueError('Frozen conversation or source manifests changed')
    for filename, digest in evidence['files'].items():
        if sha(REPO / filename) != digest:
            raise ValueError(f'Frozen held-out evidence changed: {filename}')
    return evidence


def generation():
    verify_freeze()
    if STRUCTURES.exists():
        verify_structure_freeze()
        return
    seeds = read(RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json')['heldout']
    files = {}
    for trial in TRIALS:
        for revision in (0, 1):
            folder = RUN / 'structures' / trial / f'r{revision}/heldout'
            if not folder.exists():
                print(f'EVALUATING {trial} revision {revision}', flush=True)
                evaluate(trial, revision, 'heldout')
            if not (folder / 'SUMMARY.json').is_file():
                raise RuntimeError(f'Interrupted structural evaluation preserved at {folder}')
            files.update(structural_evidence(trial, revision, seeds))
    write(STRUCTURES, {'frozen_utc': now(), 'files': files,
        'collective_freeze_sha256': sha(FROZEN), 'registered_attempts': len(seeds) * len(TRIALS) * 2})


def mechanics(level):
    verify_freeze()
    verify_structure_freeze()
    partitions = read(RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json')
    seeds = partitions['heldout' if level == 1 else 'H2']
    for trial in TRIALS:
        for revision in (0, 1):
            campaign = RUN / 'mechanical_campaigns' / f'{trial}_r{revision}_heldout_H{level}.json'
            if campaign.exists():
                if [r['seed'] for r in read(campaign)['cases']] != seeds:
                    raise RuntimeError(f'Interrupted campaign preserved at {campaign}')
                print(f'COMPLETE {trial} revision {revision} H{level}', flush=True)
                continue
            print(f'RUNNING {trial} revision {revision} H{level}', flush=True)
            native(trial, revision, 'heldout', level)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['generation', 'H1', 'H2'])
    args = parser.parse_args()
    if args.stage == 'generation':
        generation()
    else:
        mechanics(int(args.stage[1]))
