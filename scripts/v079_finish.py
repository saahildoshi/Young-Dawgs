"""Authenticate v0.7.9 native evidence and verify the compact private release."""
import argparse
from collections import Counter
from pathlib import Path
import platform
import sys

import matplotlib
import numpy as np
import psutil
import scipy
from PIL import __version__ as pillow_version

from scripts.v075_protocol import git
from scripts.v078_sources import REPO, now, read, sha, write
from scripts.v079_calibration import check_freeze
from scripts.v079_discovery import csv_write
from scripts.v079_discovery_native import PLAN as DISC_PLAN, RESULT as DISC_RESULT
from scripts.v079_native import FINAL, RAW, LOCK, PICK
from scripts.v079_protocol import DOC, RUN, START, historical_audit
from scripts.v079_sources import MANIFEST, METHODS

ROOT = RUN / 'reproducibility'
INDEX = ROOT / 'FINAL_EVIDENCE_SHA256.json'


def protect_history():
    changed = git('diff', '--name-status', START, '--', 'experiments', 'docs', 'scripts', 'tests').decode().splitlines()
    unexpected = []
    for item in changed:
        status, path = item.split('\t', 1)
        valid = (path.startswith(('experiments/pipeline_v0.7.9/', 'docs/pipeline_v0.7.9/', 'scripts/v079_', 'tests/test_v079_'))
                 and status == 'A')
        if not valid:
            unexpected.append(item)
    if unexpected:
        raise ValueError(f'Unexpected changes outside new study additions: {unexpected}')
    audit = historical_audit()
    assert sum(len(entries) for entries in audit['historical_composition_replay']['replay'].values()) == 6
    assert all(r['status'] == 'PIXEL_IDENTICAL'
               for entries in audit['historical_composition_replay']['replay'].values() for r in entries)


def authenticate():
    details = []
    for path in sorted((RUN / 'directional_mechanics').glob('*.json')):
        record = read(path)
        identity = record['identity']
        name = path.stem
        if not record['accepted']:
            details.append({'name': name, 'identity': identity, 'status': record['status'],
                            'error': record.get('error'), 'scope': identity['partition']})
            continue
        accepted = RUN / 'native_result_manifests' / name
        reopened = accepted.with_name(name + '_read01')
        source = RAW / name
        restore = RAW / reopened.name
        sha_table = read(accepted / 'NATIVE_ARTIFACTS.json')
        receipt = read(accepted / 'EXECUTION.json')
        readback_receipt = read(reopened / 'EXECUTION.json')
        comparison = read(reopened / 'READBACK.json')
        arch = read(accepted / 'MODEL.json')
        if not (receipt['native_process_ok'] and readback_receipt['native_process_ok'] and
                comparison['source_unchanged'] and all(comparison['equal'].values()) and
                identity == arch['identity'] and all(record['checks'].values()) and
                sha(source / 'elastic.rst') == record['native_result_sha256'] and
                sha(source / 'model.db') == record['native_database_sha256'] and
                sha(restore / 'fields.csv') == record['independent_field_sha256'] and
                sha(source / 'input.inp') == sha_table['input.inp']['sha256'] and
                sha(source / 'mesh.inp') == sha_table['mesh.inp']['sha256']):
            raise ValueError(f'Native evidence failed authentication: {name}')
        details.append({'name': name, 'identity': identity, 'status': 'AUTHENTICATED',
                        'scope': identity['partition'], 'E_MPa': record['E_MPa'],
                        'result_sha256': record['native_result_sha256'], 'independent_field_sha256': record['independent_field_sha256'],
                        'source_solver_release': receipt['solver_release'], 'readback_solver_release': readback_receipt['solver_release'],
                        'source_seconds': receipt['process']['runtime_seconds'],
                        'readback_seconds': readback_receipt['process']['runtime_seconds']})
    execution = [read(p) for p in (RUN / 'native_result_manifests').glob('*/EXECUTION.json')]
    job_types = Counter(row['kind'] for row in execution)
    counts_by_mesh = Counter(row['identity']['mesh_level'] for row in details)
    scientific_accepted = sum(row['status'] == 'AUTHENTICATED' for row in details)
    result = {'observations': details, 'native_job_types': dict(job_types),
              'scientifically_authenticated_directional_results': scientific_accepted,
              'scientific_rejections': len(details) - scientific_accepted,
              'directional_compact_records': len(details), 'directional_by_mesh': dict(counts_by_mesh),
              'directional_by_partition': dict(Counter(row['scope'] for row in details)),
              'unique_native_geometries': len({row['identity']['geometry_array_sha256'] for row in details}),
              'prospective_in_process_cache_hits': read(FINAL)['accounting'].get('process_cache_hits', 0),
              'raw_bytes': sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file()),
              'cumulative_native_seconds': sum(p['process']['runtime_seconds'] for p in execution),
              'disk_free_bytes': psutil.disk_usage(str(RAW)).free,
              'historical_training_directional_observations': 134,
              'historical_reference_directional_results_reused': read(DISC_RESULT)['historical_reference_directional_records_reused']
              if DISC_RESULT.exists() else 0}
    write(ROOT / 'NATIVE_AUTHENTICATION.json', result)
    print({k: v for k, v in result.items() if k != 'observations'}, flush=True)


def verify_isolation():
    methods = check_freeze()
    manifest = read(MANIFEST)
    primary = read(LOCK)
    direct = read(PICK)
    assert manifest['method_freeze_sha256'] == sha(METHODS)
    assert methods['frozen_utc'] < manifest['opened_utc'] < primary['frozen_utc'] < direct['frozen_utc']
    assert direct['structural_lock_sha256'] == primary['structural_selection_sha256']
    assert read(FINAL)['direct_selection_sha256'] == sha(PICK)
    assert METHODS.name not in [r['path'] for row in read(DISC_PLAN)['cases'] for mesh in row['reference_records'].values()
                                for r in mesh.values()]
    development = set(methods['seed_partitions']['confirmation_development'])
    direct_development = set(methods['mechanics']['direct']['seeds'])
    final = set(methods['seed_partitions']['confirmation_final'])
    assert not (development & final or direct_development & final or development & direct_development)
    return {'method_freeze': methods['frozen_utc'], 'source_opened': manifest['opened_utc'],
            'native_catalog_freeze': primary['frozen_utc'], 'direct_selection': direct['frozen_utc'],
            'prospective_group_count': len({r['archive_filename_group'] for r in manifest['fields'].values()}),
            'prospective_specimens_authenticated': sum(r['physical_specimen_id'] is not None for r in manifest['fields'].values())}


def mechanism_table():
    history = read(RUN / 'f1_ext02_source_analysis/HISTORICAL_RECONSTRUCTION.json')
    entries = [
        ('integer_fiber_areas', '_ranked_disk', '_make_disk_templates', 'rank finite radial distances by subpixel center',
         'reduces raster disk area scatter and section merging', 'up to 12 × 22000 proposed centers in discovery experiment',
         '8/8 primary eligible; failed all denser-field attempts'),
        ('void_integer_allocation', '_make_voids', '_ranked_void', 'integer component budgets applied to finite elliptical rank',
         'control separate labeled pores and complete diameter', '≤24 outer builders; ≤24 placement attempts per component',
         'qualified; transferred in discovery; all prospective selections neutral'),
        ('fiber_edge_and_exclusion', '_centroid_is_admissible', '_exclusion_offsets',
         'reject adjacent sections and allocate boundary-censored grains',
         'reduces merged components and permits boundary populations', 'depends on local clearance and in-range centers',
         'included in ranked fiber diagnostic; full original captured edge policy not separately isolated'),
        ('adaptive_proposal_effort', '_adapt_settings', '_candidate_parameters', 'change candidate parameters based on generated geometry',
         'affects finite search and RNG stream', 'captured source and measured effort retained',
         'compared at historical and six-call ceilings, where supported'),
    ]
    rows = []
    for ident, c1, c2, math, effect, cost, result in entries:
        authentic = [(history['authentic_sources'][f'{key}_r1']['path'],
                      history['authentic_sources'][f'{key}_r1']['functions'][function]) for key, function in (('C1', c1), ('C2', c2))]
        rows.append({'mechanism': ident, 'authentic_source_locations': authentic, 'mathematical_description': math,
                     'expected_effect': effect, 'computational_cap': cost, 'ablation_status': result})
    csv_write(ROOT / 'MECHANISM_INVENTORY.csv', rows)


def index():
    protect_history()
    write(ROOT / 'INFORMATION_ISOLATION.json', verify_isolation())
    mechanism_table()
    changelog = git('log', '--reverse', '--format=%H%x09%s', START + '..HEAD').decode().splitlines()
    write(ROOT / 'CAMPAIGN_COMMITS.json', {
        'starting_head': START,
        'source_branch': git('branch', '--show-current').decode().strip(),
        'observed_origin_master': git('rev-parse', 'origin/master').decode().strip(),
        'commits_before_final_release_index': [
            {'commit': row.split('\t', 1)[0], 'subject': row.split('\t', 1)[1]} for row in changelog],
    })
    write(ROOT / 'ENVIRONMENT.json', {'Python': sys.version, 'platform': platform.platform(), 'NumPy': np.__version__,
                                     'SciPy': scipy.__version__, 'Matplotlib': matplotlib.__version__, 'Pillow': pillow_version,
                                     'psutil': psutil.__version__, 'native_solver': 'ANSYS Mechanical APDL 2024 R1 SMP 2 cores'})
    files = list(RUN.rglob('*')) + list(DOC.glob('*.md')) + list((REPO / 'scripts').glob('v079_*.py'))
    files.extend((REPO / 'tests').glob('test_v079_*.py'))
    files = [p for p in files if p.is_file() and p != INDEX and '__pycache__' not in p.parts]
    values = {p.relative_to(REPO).as_posix(): sha(p) for p in sorted(files)}
    write(INDEX, {'scope': 'Private study evidence; raw native artifacts remain in configured artifact root.',
                  'historical_checkout': START, 'built_utc': now(), 'files': values})
    verify()


def verify():
    manifest = read(INDEX)
    for path, digest in manifest['files'].items():
        if sha(REPO / path) != digest:
            raise ValueError(f'Final release file changed: {path}')
    print(f"Verified {len(manifest['files'])} v0.7.9 evidence hashes.", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['authenticate', 'index', 'verify'])
    globals()[parser.parse_args().stage]()
