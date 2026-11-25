"""Prospective registration and historical authentication for the fixed P3 study."""
import argparse
from collections import Counter
from pathlib import Path
import re
import shutil

import psutil

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v075_protocol import DOC as V075_DOC, RUN as V075, V073, V074, REFERENCE, BASE as V075_RAW, git, now
from metamaterial_eval.simulation.mesh_artifacts import artifact_root

RUN = REPO / 'experiments/pipeline_v0.7.6/run_001'
DOC = REPO / 'docs/pipeline_v0.7.6'
BASE = artifact_root() / 'solver/v076/run_001'
START = 'a035c7f4293e3bcacb42d2b4c1b60aa022bd741b'
PARENT = V074 / 'starting_generator/generator.py'
POLICY = V073 / 'protocol/FEASIBILITY_FROZEN.json'
PARENT_SHA = '190d01bd8af82af6a2682d290b93ef11de8db047218fecd12af1d33e12adef11'
POLICY_SHA = '3a72f0286033e5cd2169d29754d6d0641483bbf0733cb3556fa4cfaa43bb2156'
SEEDS = {'calibration': list(range(8000, 8012)), 'development': list(range(8100, 8104)),
         'heldout': list(range(8200, 8206))}
TARGETS = {'A': 1640, 'B': 1740}


def inherited_seeds():
    seen = set()
    for name in git('ls-tree', '-r', '--name-only', '-z', START, '--', 'experiments').decode().split('\0'):
        path = REPO / name
        match = re.search(r'(?:^|[/_])seed[_-]?(\d+)(?:[/_.-]|$)', name, re.I)
        if match:
            seen.add(int(match[1]))
        if path.name in {'EVALUATOR_ONLY_SEEDS.json', 'SEED_REGISTRY.json'}:
            for values in read(path).values():
                if isinstance(values, list):
                    seen.update(v for v in values if type(v) is int)
    return seen


def register(request):
    if (RUN / 'protocol/FOUNDATION.json').exists() or BASE.exists():
        raise FileExistsError('Foundation or native output already exists')
    head = git('rev-parse', 'HEAD').decode().strip()
    assert head == START
    assert sha(PARENT) == PARENT_SHA and sha(POLICY) == POLICY_SHA
    source = read(PARENT.parent / 'COMMON_STARTING_POINT_FROZEN.json')
    assert source['common_generator_sha256'] == PARENT_SHA and source['maximum_candidates'] == 8
    assert sha(REFERENCE) == read(V075 / 'protocol/PROTOCOL.json')['reference_sha256']
    manifest = read(V075 / 'summary/FINAL_PACKAGE_HASHES.json')['files']
    for name, expected in manifest.items():
        if sha(REPO / name) != expected:
            raise ValueError(f'v0.7.5 package changed: {name}')
    results = read(V075 / 'summary/MEASURED_RESULTS.json')
    actual_primary = read(V075 / 'script_level_analysis/PRIMARY_ANALYSIS.json')['matched_pairs']
    assert actual_primary['mean'] == results['matched_effect'] and actual_primary['paired_n'] == 6
    historical = inherited_seeds()
    assert not historical.intersection(seed for cohort in SEEDS.values() for seed in cohort)
    free = shutil.disk_usage(artifact_root()).free
    assert free >= 260 * 2**30
    previous = read(V075 / 'protocol/PROTOCOL.json')
    resource = {**previous['resource_limits'], 'maximum_native_jobs': 280,
                'native_campaign_seconds': 16800, 'raw_storage_budget_bytes': 210 * 2**30}
    protocol = {
        'registered_utc': now(), 'starting_head': head, 'starting_branch': git('branch', '--show-current').decode().strip(),
        'request_sha256': sha(request), 'reference_sha256': sha(REFERENCE), 'parent_sha256': PARENT_SHA,
        'policy_sha256': POLICY_SHA, 'targets_MPa': TARGETS, 'primary_mesh': 2,
        'bands': [.01, .02], 'caps_and_failure_penalties': [.05, .10, .20],
        'full_checkpoints': [.001, .002, .003, .004, .005], 'scalar_checkpoints': [.005],
        'scalar_agreement_relative': .0005, 'qualification_seed': SEEDS['calibration'][0],
        'preferred_pairs_per_target': 6, 'balanced_fallback_pairs_per_target': 4,
        'allocation_seed': 76027, 'logical_queries': 2, 'decisions': 3,
        'native_base': str(BASE), 'resource_limits': resource,
        'resource_basis': {'available_RAM_bytes': psutil.virtual_memory().available,
            'free_disk_bytes': free, 'max_primary_H2_cases': 120,
            'historical_heldout_H2_seconds_per_case': 100, 'reserved_headroom_GiB': 50,
            'basis': 'v0.7.5 observed one-at-a-time H2, including separate readback. Budget includes bounded qualification and confirmation.'},
        'material': previous['material'], 'element': previous['element'], 'loading': previous['loading'],
        'NLGEOM': previous['NLGEOM'], 'tolerances': previous['tolerances'],
        'history_authenticated_files': len(manifest), 'prior_summary_sha256': sha(V075 / 'summary/MEASURED_RESULTS.json'),
        'historical_seed_count': len(historical), 'seed_collision': False,
        'literature_sha256': sha(DOC / 'V0_7_6_LITERATURE_AND_RESEARCH_GAP.md'),
    }
    for directory in (RUN, DOC):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / '.gitattributes').write_text('* -text\n', encoding='utf-8', newline='\n')
    write(RUN / 'protocol/FOUNDATION.json', protocol)
    write(RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json', SEEDS)
    shutil.copyfile(request, RUN / 'protocol/USER_REQUEST.txt')
    shutil.copyfile(POLICY, RUN / 'protocol/FEASIBILITY_FROZEN.json')
    write(RUN / 'audit/V075_AUTHENTICATION.json', {'release_commit': START,
        'release_hash_files_verified': len(manifest), 'primary_effect': actual_primary['mean'],
        'native_dispositions': results['mechanics'], 'prior_matched_pair_SD': actual_primary['sample_SD'],
        'prior_native_audit_sha256': sha(V075 / 'audit/HISTORICAL_RAW_AVAILABILITY.json')})
    print(f'Authenticated {len(manifest)} v0.7.5 package files and registered fresh seed partitions.', flush=True)


def check_historical_raw():
    counts = Counter()
    rows = []
    for study in (V073, V074, V075):
        for manifest in sorted((study / 'native_result_manifests').glob('*/NATIVE_ARTIFACTS.json')):
            for filename, entry in read(manifest).items():
                original = Path(entry['path'])
                alternatives = [original]
                if 'solver' in original.parts:
                    alternatives.append(artifact_root().joinpath(*original.parts[original.parts.index('solver'):]))
                path = next((p for p in alternatives if p.is_file()), None)
                digest = sha(path) if path else None
                state = 'UNAVAILABLE' if path is None else ('AUTHENTICATED' if digest == entry['sha256'] else 'HASH_MISMATCH')
                counts[state] += 1
                rows.append({'source_manifest': manifest.relative_to(REPO).as_posix(), 'file': filename,
                             'actual_path': str(path) if path else None, 'expected_sha256': entry['sha256'],
                             'observed_sha256': digest, 'state': state})
    write(RUN / 'audit/HISTORICAL_RAW_AVAILABILITY.json', {'checked_utc': now(), 'counts': dict(counts), 'rows': rows})
    print(dict(counts), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['register', 'audit-history'])
    parser.add_argument('--request', type=Path)
    args = parser.parse_args()
    if args.operation == 'register':
        if args.request is None:
            parser.error('--request is required')
        register(args.request)
    else:
        check_historical_raw()
