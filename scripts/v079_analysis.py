"""Aggregate field-level structural and mechanical evidence without pseudo-replication."""
from collections import Counter, defaultdict
from itertools import combinations
from statistics import mean, median

import numpy as np

from scripts.v078_cohort import COHORT
from scripts.v078_sources import REPO, read, sha, write
from scripts.v078_structure import reference_labels
from scripts.v079_calibration import ROOT as CAL, read_eligible_array
from scripts.v079_descriptors import describe
from scripts.v079_discovery import csv_write
from scripts.v079_model import DATA
from scripts.v079_native import FINAL, PICK
from scripts.v079_protocol import RUN
from scripts.v079_sources import MANIFEST, METHODS

ROOT = RUN / 'statistical_analysis'


def diversity(rows):
    arrays = {row['array_sha256']: read_eligible_array(row) for row in rows if row['eligible']}
    return min((float((a != b).mean()) for a, b in combinations(arrays.values(), 2)), default=None)


def aggregate_structure(stage):
    references = read(MANIFEST)['fields'] if stage == 'confirmation' else read(COHORT)['sampled_fields']
    state = read(CAL / stage / 'SELECTIONS_FROZEN.json')
    results = read(RUN / f'heldout_geometry/{stage}/FINAL_STRUCTURAL.json')['observations']
    candidates = read(CAL / stage / 'DEVELOPMENT_OBSERVATIONS.json')
    by_field = defaultdict(list)
    summaries = []
    for record in results:
        by_field[record['field'], record['method']].append(record)
    for (field, method), rows in sorted(by_field.items()):
        choice = state['selections'][field][method]
        groups = references[field]['archive_filename_group']
        row = {'cohort': stage, 'field': field, 'group': groups, 'specimen': None, 'method': method,
               'candidate': choice['candidate'] if choice else None, 'slots': len(rows),
               'eligible': sum(r['eligible'] for r in rows), 'distinct_arrays': len({r.get('array_sha256') for r in rows if r['eligible']}),
               'visible_loss': mean(r['visible_loss'] for r in rows),
               'new_loss': mean(r['new_withheld_loss'] for r in rows),
               'historical_strict': mean(r['historical_strict_loss'] for r in rows),
               'hamming': diversity(rows), 'mean_seconds': mean(r.get('seconds', 0.) for r in rows),
               'failures': dict(Counter(x for r in rows for x in r.get('failures', []))),
               'ranked_void': bool(choice and choice['flags'].get('ranked_void')),
               'candidate_outside_support': choice['outside_discovery_slots'] if choice else None}
        summaries.append(row)
    coverage = {}
    for field in references:
        rows = [x for x in candidates if x['field'] == field]
        coverage[field] = {
            'unique_development_slots': len(rows), 'valid': sum(x['eligible'] for x in rows),
            'out_of_domain': sum(x['eligible'] and bool(x['outside_discovery']) for x in rows),
            'out_of_domain_features': dict(Counter(k for x in rows if x['eligible'] for k in (x['outside_discovery'] or []))),
            'total_generation_seconds': sum(x['seconds'] for x in rows)}
    return summaries, coverage


def directional_case():
    field = 'F1_EXT_04'
    ref = read(COHORT)['sampled_fields'][field]
    array = reference_labels(ref)
    orig, turned = describe(array), describe(np.rot90(array))
    data = read(DATA)['rows']
    historical_cases = [row for row in data if row['field'] == field]
    reference = next(row for row in historical_cases if row['representation'] == 'REF')
    return {'reference': reference, 'geometry_descriptors': orig, 'rotated_geometry_descriptors': turned,
            'rotated_native_mechanics': 'NOT_RUN', 'generated_historical': [
                {'representation': row['representation'], 'Ex_over_Ey': row['properties']['X'] / row['properties']['Y']}
                for row in historical_cases if row['representation'] != 'REF']}


def aggregate_mechanics():
    result = read(FINAL)
    observed = result['outcomes']
    pairs = []
    outcomes = {(r['field'], r['method']): r for r in observed}
    geometry = read(MANIFEST)['fields']
    rule = read(METHODS)['primary_compares']
    structural = aggregate_structure('confirmation')[0]
    for field, ref in geometry.items():
        summary = {r['method']: r for r in structural if r['field'] == field}
        baseline = summary['R0_O0']
        for comparison, (left, right) in rule.items():
            a, b = outcomes[field, left], outcomes[field, right]
            target = summary[right]
            pass_morphology = (target['eligible'] == target['slots'] and target['hamming'] is not None and
                               target['hamming'] >= .10 and target['new_loss'] <= baseline['new_loss'] + .15)
            row = {'field': field, 'scan_group': ref['archive_filename_group'], 'physical_specimen': None,
                   'comparison': comparison, 'left': left, 'right': right,
                   'capped_joint_loss_delta': a['loss_by_cap']['0.1'] - b['loss_by_cap']['0.1'],
                   'cap05_delta': a['loss_by_cap']['0.05'] - b['loss_by_cap']['0.05'],
                   'cap20_delta': a['loss_by_cap']['0.2'] - b['loss_by_cap']['0.2'],
                   'uncapped_delta': a['joint_error'] - b['joint_error'] if a['complete'] and b['complete'] else None,
                   'same_geometry': a['key'] == b['key'] and a['key'] is not None,
                   'withheld_delta': summary[left]['new_loss'] - target['new_loss'],
                   'structural_preservation': pass_morphology,
                   'independent_specimen_confirmation': False}
            for level in ('H2', 'H3'):
                mapping = result['refinement']
                if field == result['H3_field'] and left in mapping and right in mapping:
                    h2, h3 = [mapping[m][level]['joint_error'] for m in (left, right)]
                    row[f'{level}_matched_contrast'] = h2 - h3 if h2 is not None and h3 is not None else None
            pairs.append(row)
    direct = read(PICK)
    direct_field = result['H3_field']
    if (direct_field, 'DIRECT') in outcomes:
        a, b = [outcomes[direct_field, m] for m in ('R0_O0', 'DIRECT')]
        pairs.append({'field': direct_field, 'scan_group': geometry[direct_field]['archive_filename_group'],
                      'physical_specimen': None, 'comparison': 'measurement_assisted_direct',
                      'left': 'R0_O0', 'right': 'DIRECT', 'capped_joint_loss_delta': a['loss_by_cap']['0.1'] - b['loss_by_cap']['0.1'],
                      'cap05_delta': a['loss_by_cap']['0.05'] - b['loss_by_cap']['0.05'],
                      'cap20_delta': a['loss_by_cap']['0.2'] - b['loss_by_cap']['0.2'],
                      'uncapped_delta': a['joint_error'] - b['joint_error'] if a['complete'] and b['complete'] else None,
                      'same_geometry': a['key'] == b['key'] and a['key'] is not None,
                      'withheld_delta': a['new_withheld_loss'] - b['new_withheld_loss'] if b.get('new_withheld_loss') is not None else None,
                      'structural_preservation': None, 'independent_specimen_confirmation': False})
    verify_metrics = []
    for method, levels in result['refinement'].items():
        for axis, key in (('X','Ex_MPa'), ('Y','Ey_MPa')):
            for mesh, row in levels.items():
                record_path = row['directional_records'][axis]
                if record_path:
                    rec = read(REPO / record_path)
                    verify_metrics.append({'field': direct_field, 'method': method, 'level': mesh, 'axis': axis,
                                           'exact_geometry': rec['identity']['geometry_array_sha256'],
                                           'modulus_MPa': row[key], 'joint_error': row['joint_error'],
                                           'phase_metrics': row['phase_sharing'][axis], 'native_record': record_path})
    aggregate = {
        'complete_count': sum(r['complete'] for r in observed), 'attempts': len(observed),
        'accepted_only_mean': mean(r['joint_error'] for r in observed if r['complete']) if any(r['complete'] for r in observed) else None,
        'accepted_only_median': median(r['joint_error'] for r in observed if r['complete']) if any(r['complete'] for r in observed) else None,
        'accepted_only_max': max((r['joint_error'] for r in observed if r['complete']), default=None),
        'all_attempt_10pct': mean(r['loss_by_cap']['0.1'] for r in observed),
        'all_attempt_05pct': mean(r['loss_by_cap']['0.05'] for r in observed),
        'all_attempt_20pct': mean(r['loss_by_cap']['0.2'] for r in observed),
        'cap10_saturated_among_accepted': sum(r['complete'] and r['joint_error'] >= .10 for r in observed),
        'joint_hit_2_count': sum(r['joint_hit_2'] for r in observed),
        'joint_hit_1_count': sum(r['joint_hit_1'] for r in observed),
        'direct_development_directional_queries': sum(sum(bool(v) for v in r['directional_records'].values())
                                                      for r in direct['candidate_native_attempts']),
        'final_logical_slots_share_source_group': True,
    }
    write(ROOT / 'MECHANICAL_COMPARISONS.json', {'cohort': 'prospective archive fields', 'comparisons': pairs,
                                                'numerics': verify_metrics, 'summary': aggregate})
    csv_write(ROOT / 'PRIMARY_SCIENTIFIC_COMPARISONS.csv', pairs)
    csv_write(ROOT / 'DIRECTIONAL_NUMERICAL_VERIFICATION.csv', verify_metrics)
    return aggregate


def execute():
    structure_outcomes = []
    domains = {}
    for stage in ('discovery', 'confirmation'):
        rows, coverage = aggregate_structure(stage)
        structure_outcomes.extend(rows)
        domains[stage] = coverage
    write(ROOT / 'STRUCTURAL_COMPARISONS.json', {'outcomes': structure_outcomes, 'feature_domain': domains,
                                                'anisotropic_discovery_field': directional_case()})
    csv_write(ROOT / 'STRUCTURAL_COMPARISONS.csv', structure_outcomes)
    if FINAL.exists():
        print(aggregate_mechanics(), flush=True)


if __name__ == '__main__':
    execute()
