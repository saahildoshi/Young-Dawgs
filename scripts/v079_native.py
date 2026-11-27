"""Execute the bounded prospective native mechanics and isolated direct benchmark."""
import argparse
from collections import Counter
from pathlib import Path
from statistics import mean

import psutil

from metamaterial_eval.simulation.mesh_artifacts import artifact_root
from scripts.v077_geometry import load_generator
from scripts.v078_mechanics import (ENGINE, ENGINE_FILES, PROTOCOL as HISTORICAL_PROTOCOL, accepted_modulus,
                                    geometry_hash, phase_summary, score_pair)
from scripts.v078_sources import REPO, now, read, sha, write
from scripts.v079_calibration import ROOT as CALIBRATION, assess_final, case_data, check_freeze, read_eligible_array
from scripts.v079_ablations import generate_observation
from scripts.v079_descriptors import WITHHELD_SCALES, describe
from scripts.v079_discovery import csv_write, strict
from scripts.v079_protocol import DOC, RUN
from scripts.v079_sources import MANIFEST, METHODS
from scripts.v078_structure import withheld

RAW = artifact_root() / 'solver/v079/run_001'
PROTOCOL = RUN / 'protocol/PROTOCOL.json'
ROOT = RUN / 'reference_mechanics'
LOCK = ROOT / 'NATIVE_COHORT_FROZEN.json'
PICK = RUN / 'generated_mechanics/DIRECT_SELECTION_FROZEN.json'
FINAL = RUN / 'generated_mechanics/RESULTS.json'
STRUCTURE = RUN / 'heldout_geometry/confirmation/FINAL_STRUCTURAL.json'
SELECTION = CALIBRATION / 'confirmation/SELECTIONS_FROZEN.json'
AXES = ('X', 'Y')
CAPS = (.05, .10, .20)


def identify(field, row, stage):
    if row is None or not row['eligible']:
        return None, None
    identity = {'field': field, 'array_sha256': row['array_sha256'], 'phase_counts': row['counts'],
                'seed': row['seed'], 'parameters': row['parameters'], 'stage': stage}
    return 'V079_' + geometry_hash(identity)[:21], identity | {'array_path': row['array']}


def prepare():
    if LOCK.exists():
        raise FileExistsError(LOCK)
    state = check_freeze()
    references = read(MANIFEST)['fields']
    selections = read(SELECTION)
    structural = read(STRUCTURE)
    if selections['methods_sha256'] != sha(METHODS) or structural['selection_sha256'] != sha(SELECTION):
        raise ValueError('Structural selections differ from their method seal')
    protocol = read(RUN / 'protocol/FOUNDATION.json')['resource_limits']
    inherited = read(HISTORICAL_PROTOCOL)['resource_limits']
    RAW.mkdir(parents=True, exist_ok=True)
    if psutil.disk_usage(str(RAW)).free < protocol['raw_storage_budget_bytes'] + protocol['disk_reserve_bytes']:
        raise ValueError('Insufficient native storage headroom')
    registered = {}
    requests = []
    refs = {}
    options = state['mechanics']
    for field, row in references.items():
        ref = field + '_REF'
        if row['eligible_for_primary_mechanics']:
            registered[ref] = {'field': field, 'array_sha256': row['categorical_array_sha256'],
                               'array_path': row['categorical_array_path'], 'phase_counts': row['exact_phase_counts'],
                               'stage': 'reference', 'seed': 'reference'}
            refs[field] = ref
    for row in structural['observations']:
        if row['seed'] != options['direct']['final_seed']:
            continue
        name, item = identify(row['field'], row, 'structural_final')
        if name:
            registered.setdefault(name, item)
        requests.append({'field': row['field'], 'method': row['method'], 'seed': row['seed'], 'key': name,
                         'structure_eligible': row['eligible'], 'new_withheld_loss': row['new_withheld_loss'],
                         'historical_strict_loss': row['historical_strict_loss']})
    direct = options['direct']
    field = direct['field']
    by_r0 = selections['candidate_summaries'][field]['R0']
    ranking = sorted((r for r in by_r0 if r['eligible']), key=lambda r: (r['O0'], r['candidate']))
    front = [r for r in ranking if r['O0'] <= ranking[0]['O0'] + .15][:direct['configurations']]
    inputs, _ = case_data(references[field])
    trials = []
    for row in front:
        for seed in direct['seeds']:
            observation = generate_observation(('candidate_evaluation/direct', field, row['candidate'], seed,
                                                row['flags'], inputs, row['base']))
            name, item = identify(field, observation, 'direct_development')
            if name:
                registered.setdefault(name, item)
            trials.append({'candidate': row['candidate'], 'seed': seed, 'key': name, 'structure': observation})
    refine, curves = {}, {}
    for policies, target in ((options['H3'], refine), (options['H2_full'], curves)):
        f = policies['field']
        for method in policies['methods']:
            if method == 'REF':
                target[method] = refs.get(f)
            else:
                target[method] = next((r['key'] for r in requests if r['field'] == f and r['method'] == method), None)
    max_directional = (len(registered) + 1) * 2 + len(set(refine.values()) - {None}) * 2 + len(set(curves.values()) - {None})
    if max_directional > protocol['maximum_directional_source_solves']:
        raise ValueError('Native candidate and evaluation budget exceeded')
    write(LOCK, {'frozen_utc': now(), 'methods_sha256': sha(METHODS), 'reference_manifest_sha256': sha(MANIFEST),
                 'structural_selection_sha256': sha(SELECTION), 'heldout_structure_sha256': sha(STRUCTURE),
                 'geometry': registered, 'reference_keys': refs, 'primary_requests': requests, 'direct_front': front,
                 'direct_development': trials, 'H3_selection': refine, 'H2_full_selection': curves,
                 'prospective_unique_directional_upper_bound': max_directional})
    write(PROTOCOL, {'frozen_utc': now(), 'inherited_code': {name: sha(REPO / name) for name in ENGINE_FILES},
                     'native_evaluator_sha256': sha(ENGINE), 'inherited_protocol_sha256': sha(HISTORICAL_PROTOCOL),
                     'methods_sha256': sha(METHODS), 'native_catalog_sha256': sha(LOCK),
                     'material': 'Inherited F1 PLANE182 plane stress matrix 1000, fiber 10000 MPa, both nu .30; explicit void.',
                     'resource_limits': {'maximum_native_jobs': 2 * protocol['maximum_directional_source_solves'],
                                         'native_campaign_seconds': protocol['maximum_native_seconds'],
                                         'raw_storage_budget_bytes': protocol['raw_storage_budget_bytes'],
                                         'disk_reserve_bytes': protocol['disk_reserve_bytes'],
                                         'solve_timeout_s': inherited['solve_timeout_s'], 'readback_timeout_s': inherited['readback_timeout_s']}})
    print('Native plan', max_directional, 'directional source solve upper bound before caching.', flush=True)


def execute():
    if FINAL.exists():
        raise FileExistsError(FINAL)
    state = check_freeze()
    lock = read(LOCK)
    reg = read(PROTOCOL)
    if sha(LOCK) != reg['native_catalog_sha256'] or sha(ENGINE) != reg['native_evaluator_sha256']:
        raise ValueError('Native engine or native catalog changed')
    for path, key in ((METHODS, 'methods_sha256'), (MANIFEST, 'reference_manifest_sha256'),
                      (SELECTION, 'structural_selection_sha256'), (STRUCTURE, 'heldout_structure_sha256')):
        if sha(path) != lock[key]:
            raise ValueError(f'Native input seal failed: {path}')
    registered = lock['geometry'].copy()
    engine = load_generator(ENGINE)
    engine.RUN, engine.DOC, engine.BASE, engine.PROTOCOL, engine.CATALOG = RUN, DOC, RAW, PROTOCOL, LOCK

    def authorize(identity):
        case = identity['configuration_id']
        geometry = registered[case]
        if (geometry['array_sha256'] != identity['geometry_array_sha256'] or
                str(geometry['seed']) != identity['realization'] or
                identity['direction'] not in AXES or identity['partition'] != geometry['stage']):
            raise ValueError('Invalid prospective native identity')
        if geometry['stage'] in ('direct_final', 'structural_final') and not PICK.exists():
            raise ValueError('Final native endpoints remain sealed')
        if identity['mesh_level'] not in (2, 3) or identity['route'] not in ('scalar', 'full'):
            raise ValueError('Mesh or route outside of the seal')
        if identity['mesh_level'] == 3 and case not in lock['H3_selection'].values():
            raise ValueError('H3 case outside of prospective plan')
        if identity['route'] == 'full' and (case not in lock['H2_full_selection'].values() or identity['direction'] != 'Y'):
            raise ValueError('Five-checkpoint case outside of prospective plan')

    engine.authorize = authorize
    memo = {}
    accounting = Counter()

    def measure(key, mesh=2, route='scalar', axes=AXES):
        if key is None:
            return {}
        row = registered[key]
        source = REPO / row['array_path']
        if sha(source) != row['array_sha256']:
            raise ValueError('Native geometry source changed')
        result = {}
        for axis in axes:
            token = (key, mesh, route, axis)
            if token in memo:
                accounting['process_cache_hits'] += 1
            else:
                output, cached = engine.solve_case(key, row['seed'], row['stage'], axis, mesh, route, source)
                name, _ = engine.paths(output['identity'])
                memo[token] = output | {'compact': engine.source_path(name).relative_to(REPO).as_posix()}
                accounting['persistent_cache_hits' if cached else 'directional_attempts'] += 1
            result[axis] = memo[token]
        return result

    def pair(observed, reference):
        values = [accepted_modulus(result.get(a)) for result in (observed, reference) for a in AXES]
        return score_pair(*values, CAPS) | {
            'Ex_MPa': values[0], 'Ey_MPa': values[1], 'reference_Ex_MPa': values[2], 'reference_Ey_MPa': values[3],
            'phase_sharing': {a: phase_summary(observed.get(a)) for a in AXES},
            'directional_records': {a: observed.get(a, {}).get('compact') for a in AXES},
        }

    references = {f: measure(k) for f, k in lock['reference_keys'].items()}
    direct = state['mechanics']['direct']
    field = direct['field']
    if PICK.exists():
        direct_state = read(PICK)
    else:
        direct_outputs = [trial | pair(measure(trial['key']), references.get(field, {}))
                          for trial in lock['direct_development']]
        summary = {}
        for candidate in lock['direct_front']:
            rows = [r for r in direct_outputs if r['candidate'] == candidate['candidate']]
            summary[candidate['candidate']] = mean(r['loss_by_cap']['0.1'] for r in rows)
        eligible = [c for c in lock['direct_front'] if any(r['complete'] and r['candidate'] == c['candidate']
                                                          for r in direct_outputs)]
        chosen = min(eligible, key=lambda c: (summary[c['candidate']], c['candidate'])) if eligible else None
        direct_state = {'frozen_utc': now(), 'mechanical_catalog_sha256': sha(LOCK), 'structural_lock_sha256': sha(SELECTION),
                        'candidate_native_attempts': direct_outputs, 'candidate_losses': summary, 'chosen': chosen}
        write(PICK, direct_state)
    if direct_state['mechanical_catalog_sha256'] != sha(LOCK):
        raise ValueError('Direct selection differs from registered catalog')
    final_requests = lock['primary_requests'].copy()
    if chosen := direct_state['chosen']:
        inputs, labels = case_data(read(MANIFEST)['fields'][field])
        inputs.update(withheld={k: v for k, v in describe(labels, include_withheld=True).items() if k in WITHHELD_SCALES},
                      strict=strict(withheld(labels)))
        row = assess_final(('heldout_geometry/direct', field, 'DIRECT', direct['final_seed'], chosen['flags'], inputs, chosen['base']))
        identity, item = identify(field, row, 'structural_final')
        if identity:
            if identity in lock['H3_selection'].values() or identity in registered:
                registered.setdefault(identity, item)
            else:
                registered[identity] = item | {'stage': 'direct_final'}
        final_requests.append({'field': field, 'method': 'DIRECT', 'seed': row['seed'], 'key': identity,
                               'structure_eligible': row['eligible'], 'new_withheld_loss': row['new_withheld_loss'],
                               'historical_strict_loss': row['historical_strict_loss']})
    else:
        final_requests.append({'field': field, 'method': 'DIRECT', 'seed': direct['final_seed'], 'key': None,
                               'structure_eligible': False, 'status': 'NO_ELIGIBLE_NATIVE_DEVELOPMENT_SELECTION'})
    outcomes = [request | pair(measure(request['key']), references.get(request['field'], {}))
                for request in final_requests]
    write(FINAL.parent / 'PRIMARY.json', {'references': references, 'outcomes': outcomes})
    refine = {}
    ref3 = measure(lock['H3_selection']['REF'], 3)
    for method, key in lock['H3_selection'].items():
        refine[method] = {'H2': pair(measure(key), references.get(field, {})), 'H3': pair(measure(key, 3), ref3)}
    curves = {method: measure(key, 2, 'full', ('Y',)) for method, key in lock['H2_full_selection'].items()}
    receipts = [read(path) for path in (RUN / 'native_result_manifests').glob('*/EXECUTION.json')]
    counts = Counter(x['kind'] for x in receipts)
    accepted = Counter(x['kind'] for x in receipts if x['native_process_ok'])
    results = {'sealed_utc': now(), 'native_catalog_sha256': sha(LOCK), 'references': references, 'outcomes': outcomes,
               'direct_selection_sha256': sha(PICK), 'H3_field': field, 'refinement': refine, 'full_curves': curves,
               'accounting': dict(accounting) | {'processes': dict(counts), 'accepted_processes': dict(accepted),
               'raw_bytes': sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file()),
               'cumulative_native_seconds': sum(row['process']['runtime_seconds'] for row in receipts)}}
    write(FINAL, results)
    csv_write(FINAL.with_name('FINAL_RECONSTRUCTION_OUTCOMES.csv'), outcomes)
    csv_write(FINAL.with_name('NUMERICAL_VERIFICATION.csv'),
              [val | {'method': method, 'mesh': mesh} for method, obs in refine.items() for mesh, val in obs.items()])
    print(results['accounting'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare', 'execute'])
    globals()[parser.parse_args().stage]()
