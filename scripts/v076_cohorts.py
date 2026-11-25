"""Acquire registered, authenticated native cohorts and keep held-out data sealed."""
import argparse
from scripts.v070_protocol import REPO, read, sha, write
from scripts.v076_catalog import CATALOG
from scripts.v076_design import target_scores
from scripts.v076_mechanics import PROTOCOL, ROUTE, measure, qualification_cases
from scripts.v076_protocol import RUN, SEEDS, TARGETS, now

CATALOG_TARGET_CHECK = RUN / 'target_registration/PRIVATE_DEVELOPMENT_CHECK.json'
FINAL = RUN / 'heldout_evaluation/FINAL_DECISIONS_FROZEN.json'


def assert_final_seal():
    final = read(FINAL)
    if final['catalog_sha256'] != sha(CATALOG):
        raise ValueError('Held-out catalog identity changed')
    for rel, expected in final['decision_files'].items():
        if sha(REPO / rel) != expected:
            raise ValueError(f'Frozen decision changed: {rel}')


def cohort(configuration, partition, purpose, *, level=2, route=None, selected_seeds=None):
    if partition == 'heldout':
        assert_final_seal()
    if partition not in ('development', 'heldout'):
        raise ValueError('Unsupported experimental cohort')
    route_status = read(ROUTE)
    registered = read(PROTOCOL)
    if route_status['protocol_sha256'] != sha(PROTOCOL) or not route_status['route']:
        raise ValueError('No qualified native mechanical route')
    if route is None:
        route = route_status['route']
    seeds = SEEDS[partition] if selected_seeds is None else selected_seeds
    if not seeds or set(seeds) - set(SEEDS[partition]):
        raise ValueError('Incorrect cohort seeds')
    if purpose not in ('target_attainability', 'logical_development_query', 'final_evaluation', 'numerical_check'):
        raise ValueError('Invalid purpose')
    if (partition == 'heldout' and purpose == 'logical_development_query') or (
        partition == 'development' and purpose == 'final_evaluation'):
        raise ValueError('Development objective and held-out analysis must remain separate')
    if purpose != 'numerical_check' and (level != registered['primary_mesh'] or route != route_status['route']):
        raise ValueError('Cohort must use registered primary route and mesh')
    rows, hits = [], []
    for seed in seeds:
        if configuration is None:
            rows.append({'seed': seed, 'status': 'INVALID_DECISION', 'structural_feasible': False,
                         'exact_composition': False, 'descriptors': None, 'apparent_modulus_MPa': None})
            continue
        result, cached = measure(configuration, seed, partition, level, route)
        geometry = result['geometry']
        rows.append({'seed': seed, 'status': result['status'],
            'structural_feasible': geometry['feasibility']['passed'],
            'exact_composition': geometry.get('phase_counts') == {'1': 44805, '5': 20731},
            'descriptors': geometry.get('morphology_v073') if geometry.get('array_sha256') else None,
            'geometry_runtime_seconds': geometry.get('generation_seconds'),
            'apparent_modulus_MPa': result['apparent_modulus_MPa'], 'mechanical_key': result['key']})
        hits.append(cached)
    return {'configuration_id': configuration, 'partition': partition, 'purpose': purpose, 'route': route,
            'level': level, 'attempts': rows, 'cached_realization_requests': sum(hits),
            'uncached_realization_requests': len(hits) - sum(hits),
            'structural_feasible': sum(row['structural_feasible'] for row in rows),
            'exact_composition': sum(row['exact_composition'] for row in rows),
            'scores': {target_id: {str(cap): target_scores([row['apparent_modulus_MPa'] for row in rows], target, cap)
                                   for cap in (.05, .10, .20)} for target_id, target in TARGETS.items()}}


def target_check():
    if CATALOG_TARGET_CHECK.exists():
        raise FileExistsError('Prospective development-only target check already retained')
    configurations = list(dict.fromkeys(qualification_cases()[label] for label in
                                       ('baseline', 'horizontal', 'vertical') if label in qualification_cases()))
    results = {}
    for name in configurations:
        results[name] = cohort(name, 'development', 'target_attainability')
        write(CATALOG_TARGET_CHECK.with_name('IN_PROGRESS.json'), results)
    write(CATALOG_TARGET_CHECK, {'access': 'evaluator only', 'registered_targets_MPa': TARGETS,
        'configurations': results, 'target_change_permitted': False, 'recorded_utc': now()})
    CATALOG_TARGET_CHECK.with_name('IN_PROGRESS.json').unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['target-check'])
    parser.parse_args()
    target_check()
