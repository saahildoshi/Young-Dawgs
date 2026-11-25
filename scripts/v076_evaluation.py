"""Release only frozen held-out decisions and run bounded native verification."""
import argparse

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v076_catalog import CATALOG
from scripts.v076_cohorts import FINAL, assert_final_seal, cohort
from scripts.v076_design import target_scores
from scripts.v076_mechanics import PROTOCOL, ROUTE, measure
from scripts.v076_protocol import BASE, RUN, SEEDS, TARGETS, now
from scripts.v076_trials import ASSIGNMENT, CONVENTIONAL, REGISTERED

NUMERICAL = RUN / 'mechanical_qualification/NUMERICAL_VERIFICATION_FROZEN.json'
REFINEMENT = RUN / 'numerical_verification/CALIBRATION_H1_H2.json'
HELDOUT = RUN / 'heldout_evaluation/COHORTS.json'
BALANCED = RUN / 'numerical_verification/BALANCED_SELECTED_CONFIRMATION.json'


def register_numerical():
    if NUMERICAL.exists() or FINAL.exists():
        raise FileExistsError('Numerical subset already registered or decisions already frozen')
    base = read(PROTOCOL)
    write(NUMERICAL, {'recorded_utc': now(), 'mechanical_protocol_sha256': sha(PROTOCOL),
        'catalog_sha256': sha(CATALOG), 'calibration_configurations': base['scalar_qualification'],
        'calibration_seed': base['qualification_seed'], 'calibration_meshes': [1, 2],
        'calibration_response': 'Actual five-checkpoint source solve with independent full RST readback',
        'selected_method_seed': SEEDS['heldout'][0],
        'selected_method_sampling': 'Per target and method, take the final of the first stable trial ID with a valid final choice, independent of outcome. Deduplicate identical chosen configurations across all strata.',
        'selected_method_meshes': [1, 2], 'maximum_selected_configurations': 8,
        'H3': {'maximum_cases': 0, 'reason': 'Prioritize the fixed H2 cohorts and the bounded H1/H2 verification with complete native fields within the registered process and storage budget.'},
        'proof': 'No held-out geometry, response, or final method choice existed at numerical registration.'})


def verify_numerical():
    config = read(NUMERICAL)
    if config['catalog_sha256'] != sha(CATALOG) or config['mechanical_protocol_sha256'] != sha(PROTOCOL):
        raise ValueError('Registered numerical-design inputs changed')
    return config


def calibration_refinement():
    if REFINEMENT.exists():
        raise FileExistsError('Calibration refinement is retained')
    registered = verify_numerical()
    gate = read(ROUTE)
    if not gate['route']:
        raise ValueError('Native qualification did not pass')
    seed = registered['calibration_seed']
    results = {}
    for label, cfg in registered['calibration_configurations'].items():
        data = read(RUN / 'structural_calibration' / cfg / f'seed_{seed}.json')
        by_mesh = {mesh: measure(cfg, seed, 'calibration', mesh, 'full', data)[0] for mesh in (1, 2)}
        h1, h2 = (by_mesh[mesh]['apparent_modulus_MPa'] for mesh in (1, 2))
        results[label] = {'configuration_id': cfg, 'seed': seed, 'by_mesh': by_mesh,
            'relative_H2_minus_H1': (h2 - h1) / h1 if h1 is not None and h2 is not None else None,
            'target_by_mesh': {target: {mesh: target_scores([value], t)
                      for mesh, value in ((1, h1), (2, h2))} for target, t in TARGETS.items()}}
    write(REFINEMENT, results)


def heldout():
    assert_final_seal()
    if HELDOUT.exists():
        raise FileExistsError('Final held-out cohorts are already retained')
    seal = read(FINAL)
    conventional = read(CONVENTIONAL)['trials']
    configurations = {row['configuration_id'] for row in seal['llm_decisions']}
    configurations.update(cfg for row in conventional for cfg in row['configurations'])
    orders = [sorted(set(cfg for cfg in configurations if cfg is not None)),
              sorted(set(read(CATALOG)['entries']) - configurations)]
    results, deferred = {}, []
    interim = HELDOUT.with_name('IN_PROGRESS.json')
    limits = read(PROTOCOL)['resource_limits']
    selected_count = len({row['configuration_id'] for row in selected_strata().values() if row})
    extra_jobs = selected_count * (4 if read(ROUTE)['route'] == 'scalar' else 2)
    for optional, group in enumerate(orders):
        for name in group:
            if optional:
                receipts = list(BASE.glob('*/process_receipt.json'))
                elapsed = sum(read(path)['runtime_seconds'] for path in receipts)
                cohort_processes = 2 * len(SEEDS['heldout'])
                if (len(receipts) + cohort_processes + extra_jobs > limits['maximum_native_jobs']
                        or elapsed + 600 + 60 * extra_jobs > limits['native_campaign_seconds']):
                    deferred.append(name)
                    continue
            results[name] = cohort(name, 'heldout', 'final_evaluation')
            write(interim, results)
    if None in configurations:
        results['INVALID_DECISION'] = cohort(None, 'heldout', 'final_evaluation')
    write(HELDOUT, {'frozen_decisions_sha256': sha(FINAL), 'selected_first': orders[0],
        'complete_catalog_attempted': len(set(read(CATALOG)['entries']) & results.keys()) == len(read(CATALOG)['entries']),
        'catalog_configurations_deferred_to_reserve_balanced_confirmation': deferred,
        'heldout_cohorts': results, 'recorded_utc': now()})
    if interim.exists():
        interim.unlink()


def selected_strata():
    arms = read(ASSIGNMENT)['arms']
    final_decisions = [row for row in read(FINAL)['llm_decisions']
                       if row['turn'] == 3 and row['configuration_id'] is not None]
    runs = read(CONVENTIONAL)['trials']
    classes = {}
    targets = read(REGISTERED)['trials_in_initial_submission_order']
    for target in TARGETS:
        for arm in ('IF', 'NF'):
            first = min((row for row in final_decisions if targets[row['trial']] == target and arms[row['trial']] == arm),
                        key=lambda row: row['trial'], default=None)
            classes[f'{target}_{arm}'] = first and {'trial': first['trial'], 'configuration_id': first['configuration_id']}
        for method in ('random', 'model_based'):
            first = min((row for row in runs if row['target'] == target and row['method'] == method),
                        key=lambda row: row['trial_id'], default=None)
            classes[f'{target}_{method}'] = first and {'trial': first['trial_id'], 'configuration_id': first['configurations'][-1]}
    return classes


def balanced_confirmation():
    assert_final_seal()
    if BALANCED.exists():
        raise FileExistsError('Balanced numerical confirmation is retained')
    rule = verify_numerical()
    gate = read(ROUTE)
    classes = selected_strata()
    names = sorted({record['configuration_id'] for record in classes.values() if record})
    chosen_seeds = [rule['selected_method_seed']]
    results = {}
    for name in names:
        route_records = {'H2_primary': cohort(name, 'heldout', 'numerical_check', route=gate['route'], selected_seeds=chosen_seeds),
            'H1_full': cohort(name, 'heldout', 'numerical_check', level=1, route='full', selected_seeds=chosen_seeds),
            'H2_full': cohort(name, 'heldout', 'numerical_check', route='full', selected_seeds=chosen_seeds)}
        results[name] = route_records
        write(BALANCED.with_name('IN_PROGRESS.json'), {'strata': classes, 'comparisons': results})
    write(BALANCED, {'seed': chosen_seeds[0], 'strata': classes, 'comparisons': results})
    interim = BALANCED.with_name('IN_PROGRESS.json')
    if interim.exists():
        interim.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('register-numerical', 'calibration-refinement', 'heldout', 'balanced-confirmation'))
    args = parser.parse_args()
    globals()[args.action.replace('-', '_')]()
