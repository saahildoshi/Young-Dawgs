"""Bounded discovery-only paired native mechanics for the active ranked-void mechanism."""
import argparse
from pathlib import Path

import psutil

from scripts.v077_geometry import load_generator
from scripts.v078_cohort import COHORT
from scripts.v078_mechanics import ENGINE, PROTOCOL as OLD_PROTOCOL, accepted_modulus, phase_summary, score_pair
from scripts.v078_sources import REPO, now, read, sha, write
from scripts.v079_ablations import ROOT as ABLATIONS
from scripts.v079_discovery import csv_write
from scripts.v079_native import AXES, CAPS, FINAL, PROTOCOL, RAW, identify
from scripts.v079_protocol import DOC, OLD, RUN

ROOT = RUN / 'mechanism_ablations/native'
PLAN = ROOT / 'DISCOVERY_NATIVE_FROZEN.json'
RESULT = ROOT / 'DISCOVERY_NATIVE_RESULTS.json'
FIELDS = ('F1_EXT_02', 'F1_EXT_04')
ARMS = ('ORIGINAL', 'RANKED_VOID')
SEED = 11000


def register():
    if PLAN.exists():
        raise FileExistsError(PLAN)
    base = ABLATIONS / 'ABLATION_OUTCOMES.json'
    observations = read(base)['observations']
    references = read(COHORT)['sampled_fields']
    cases = []
    registry = (OLD / 'reproducibility/NATIVE_AUTHENTICATION.json')
    index = {r['compact_result']: r for r in read(registry)['observations'] if r['status'] == 'AUTHENTICATED'}
    for field in FIELDS:
        levels = (2, 3) if field == FIELDS[0] else (2,)
        paths = {}
        for level in levels:
            paths[str(level)] = {}
            for axis in AXES:
                path = OLD / 'directional_mechanics' / f'{field}_REF_reference_{axis}_H{level}_scalar.json'
                relative = path.relative_to(REPO).as_posix()
                record = read(path)
                assert record['accepted'] and record['identity']['protocol_sha256'] == sha(OLD_PROTOCOL)
                assert index[relative]['input_array_sha256'] == references[field]['categorical_array_sha256']
                paths[str(level)][axis] = {'path': relative, 'sha256': sha(path)}
        for arm in ARMS:
            selected = next(r for r in observations if r['field'] == field and r['method'] == arm and r['seed'] == SEED)
            name, geometry = identify(field, selected, 'discovery_mechanism')
            cases.append({'name': name, 'geometry': geometry, 'field': field, 'arm': arm, 'levels': levels,
                          'reference_records': paths, 'visible_loss': selected['visible_loss'],
                          'strict_loss': selected['strict_loss']})
    write(PLAN, {'registered_utc': now(), 'source_sha256': sha(Path(__file__)), 'evaluator_sha256': sha(ENGINE),
                 'ablation_outcomes_sha256': sha(base), 'historical_native_authentication_sha256': sha(registry),
                 'cases': cases, 'seed': SEED, 'native_source_cap': 12, 'native_readback_cap': 12,
                 'H2_source_cap': 8, 'H3_source_cap': 4, 'scope': 'Retrospective discovery, unchanged R0/F00 with and without the active ranked-void mechanism.',
                 'rationale': 'Prospective fields have no or very few pores. Test mechanically whether active pore geometry matters on fields with 542 and 592 annotated void pixels. Earliest registered ablation seed; common exact composition and no primary confirmation changes.',
                 'limitation': 'One common seed per discovery field. Comparisons diagnose the released numerical geometry only.'})
    print('Registered 12 directional discovery solves and six exact-reference cache reuses.', flush=True)


def execute():
    if RESULT.exists():
        raise FileExistsError(RESULT)
    plan = read(PLAN)
    if sha(Path(__file__)) != plan['source_sha256'] or sha(ENGINE) != plan['evaluator_sha256']:
        raise ValueError('Discovery native source changed after registration')
    confirmation = read(FINAL)
    maximum = confirmation['accounting']['raw_bytes'] + round((8 * .95 + 4 * 3.77 + 1.) * 2**30)
    limits = read(PROTOCOL)['resource_limits']
    if maximum > limits['raw_storage_budget_bytes'] or psutil.disk_usage(str(RAW)).free < maximum - confirmation['accounting']['raw_bytes'] + limits['disk_reserve_bytes']:
        raise ValueError('Discovery numerical verification exceeds reserved disk capacity')
    engine = load_generator(ENGINE)
    engine.RUN, engine.DOC, engine.BASE, engine.PROTOCOL, engine.CATALOG = RUN, DOC, RAW, PROTOCOL, PLAN
    cases = {row['name']: row for row in plan['cases'] if row['name']}

    def authorized(identity):
        reg = cases[identity['configuration_id']]
        if (identity['partition'] != 'discovery_mechanism' or
                identity['geometry_array_sha256'] != reg['geometry']['array_sha256'] or
                identity['realization'] != str(SEED) or identity['direction'] not in AXES or
                identity['mesh_level'] not in reg['levels'] or identity['route'] != 'scalar'):
            raise ValueError('Native discovery case is outside the seal')

    engine.authorize = authorized
    output = []
    for case in plan['cases']:
        for level in case['levels']:
            prior = {}
            observed = {}
            compact = {}
            for axis in AXES:
                item = case['reference_records'][str(level)][axis]
                path = REPO / item['path']
                historical = read(path)
                if (sha(path) != item['sha256'] or
                        sha(Path(historical['source_directory']) / 'elastic.rst') != historical['native_result_sha256']):
                    raise ValueError('Historical reference no longer authenticates')
                prior[axis] = historical
                if case['name']:
                    geometry = case['geometry']
                    result, _ = engine.solve_case(case['name'], SEED, 'discovery_mechanism',
                                                  axis, level, 'scalar', REPO / geometry['array_path'])
                    observed[axis] = result
                    name, _ = engine.paths(result['identity'])
                    compact[axis] = engine.source_path(name).relative_to(REPO).as_posix()
            vals = [accepted_modulus(x.get(axis)) for x in (observed, prior) for axis in AXES]
            output.append({'field': case['field'], 'arm': case['arm'], 'mesh': level, 'seed': SEED,
                           'strict_loss': case['strict_loss'], 'visible_loss': case['visible_loss'],
                           'Ex_MPa': vals[0], 'Ey_MPa': vals[1], 'reference_Ex_MPa': vals[2], 'reference_Ey_MPa': vals[3],
                           'native_compact': compact, 'phase_sharing': {a: phase_summary(observed.get(a)) for a in AXES}}
                          | score_pair(*vals, CAPS))
    write(RESULT, {'scope': 'discovery-only', 'sealed_utc': now(), 'plan_sha256': sha(PLAN),
                   'historical_reference_directional_records_reused': 6, 'observations': output})
    csv_write(ROOT / 'DISCOVERY_NATIVE_RESULTS.csv', output)
    print('Discovery native', len(output), 'registered geometry/mesh results', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['register', 'execute'])
    (register if parser.parse_args().stage == 'register' else execute)()
