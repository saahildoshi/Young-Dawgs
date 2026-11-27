"""Build protocol-scoped v0.7.8 machine-readable and human-readable analyses."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean, stdev

import numpy as np
from scipy import ndimage as ndi
from scipy.stats import spearmanr

from scripts.v078_calibration import EXTENDED, MATCHED
from scripts.v078_cohort import COHORT
from scripts.v078_heldout import RESULTS as HELDOUT
from scripts.v078_llm import capture_path, eval_path, registered
from scripts.v078_mechanics import LOCK as MECH_COHORT, RESULTS as MECHANICS, phase_summary
from scripts.v078_sources import DOC, REPO, RUN, read, sha, write
from scripts.v078_structure import FAILURE_CAP, PROTOCOL, score, visible, withheld, reference_labels, VISIBLE_SCALES, WITHHELD_SCALES


TABLES = RUN / 'reproducibility/tables'
STRUCT = RUN / 'generalization_analysis/STRUCTURAL_ANALYSIS.json'
ANALYSIS = RUN / 'generalization_analysis/COMPARATIVE_ANALYSIS.json'
RULES = RUN / 'protocol/ANALYSIS_RULES_FROZEN.json'
EXCLUSION = RUN / 'protocol/STRICT_WITHHELD_ENDPOINT_ADDENDUM.json'
METHODS = ('A', 'B', 'C', 'B_EXTENDED')
PRIMARY_COMPARISONS = (('A', 'B'), ('A', 'C'), ('B', 'C'), ('B_EXTENDED', 'C'))
SEED_GROUPS = {
    'fiber.size': ('fiber.aspect_q90',),
    'fiber.spatial': ('fiber.centroid_nn_cv', 'fiber.window_32px_fraction_sd', 'fiber.window_16px_fraction_sd',
                      'fiber.S2_mean_16', 'fiber.S2_mean_32'),
    'fiber_matrix.interface': ('interface_density_0_1',),
    'void.relationships': ('void.aspect_q90', 'fiber_void.fiber_pixels_within_2px_of_void_fraction'),
}


def average(values):
    good = [v for v in values if v is not None]
    return mean(good) if good else None


def fmt(value, digits=3):
    return 'Unavailable' if value is None else f'{value:.{digits}f}'


def pct(value):
    return 'Unavailable' if value is None else f'{100 * value:.3f}%'


def grid(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |',
                      *['| ' + ' | '.join(str(v) for v in r) + ' |' for r in rows]])


def text(filename, title, *parts):
    (DOC / filename).write_text('\n\n'.join([f'# {title}', *[part for part in parts if part]]) + '\n',
                               encoding='utf-8', newline='\n')


def table(name, rows):
    TABLES.mkdir(parents=True, exist_ok=True)
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with (TABLES / name).open('w', encoding='utf-8', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def all_fields(rows, metric, omit_seed=None, omit_field=None, accepted=False):
    trajectories = defaultdict(list)
    for r in rows:
        if r['seed'] == omit_seed or r['field'] == omit_field or (accepted and not r['accepted']):
            continue
        trajectories[r['field'], r['condition'], r['case']].append(r[metric])
    fields = defaultdict(lambda: defaultdict(list))
    for (field, condition, case_id), data in trajectories.items():
        fields[field][condition].append(average(data))
    return {field: {condition: average(values) for condition, values in methods.items()}
            for field, methods in fields.items()}


def comparisons(fields, pairs=PRIMARY_COMPARISONS):
    effects = {}
    for first, second in pairs:
        key = f'{first}_minus_{second}'
        paired = {field: d[first] - d[second] for field, d in fields.items()
                  if d.get(first) is not None and d.get(second) is not None}
        values = list(paired.values())
        effects[key] = {'by_field': paired, 'mean': average(values), 'field_count': len(values),
                        'between_field_SD': stdev(values) if len(values) > 1 else None,
                        'improved_fields': sum(v > 0 for v in values)}
    return effects


def strict_score(row, exclude):
    if row['status'] != 'ELIGIBLE':
        return FAILURE_CAP, FAILURE_CAP
    metrics = row['withheld_error']['errors_by_descriptor']
    strict = average([v for key, v in metrics.items() if key not in exclude])
    grouped = average([average([metrics.get(key) for key in keys]) for keys in SEED_GROUPS.values()])
    return strict, grouped


def acquisition_metadata():
    source = read(COHORT)['sampled_fields']
    table('EXTERNAL_REFERENCE_INVENTORY.csv', [dict(row, candidate_admission='FROZEN') for row in source.values()])
    return source


def candidate_inventory():
    shortlist = read(MATCHED)['trajectories']
    complete = read(EXTENDED)['trajectories']
    trial_order = registered()['dispatch_order']
    rows = []
    for field, item in complete.items():
        for candidate in item['evaluations']:
            earliest_ids = {entry['candidate'] for entry in shortlist[field]['evaluations']}
            chosen_b = shortlist[field]['selected'].get('representation')
            chosen_ext = item['selected'].get('representation')
            rows.append({
                'field': field, 'condition': 'B_SHARED_WITH_EXTENDED' if candidate['candidate'] in earliest_ids else 'B_EXTENDED',
                'trajectory': field, **candidate,
                'generator_sha256': item['A']['source_sha256'],
                'selected_A': candidate['candidate'] == 'F00', 'selected_B': candidate['candidate'] == chosen_b,
                'selected_extended': candidate['candidate'] == chosen_ext,
            })
    selected = {r['trial']: r for r in read(HELDOUT)['outcomes'] if r['condition'] == 'C'}
    model_rows = []
    for trial in trial_order:
        evaluations = [read(eval_path(trial, turn)) for turn in (1, 2)]
        field = registered()['trials'][trial]['field']
        choice = selected[trial].get('representation')
        model_rows.append({'field': field, 'trial': trial, 'selected': choice,
                           'r0_visible': evaluations[0]['visible_loss'], 'r1_visible': evaluations[1]['visible_loss'],
                           'r0_accepted': evaluations[0]['accepted'], 'r1_accepted': evaluations[1]['accepted']})
        baseline = shortlist[field]['A']
        rows.append({'field': field, 'condition': 'C', 'trajectory': trial, 'candidate': 'F00',
                     'generator_sha256': baseline['source_sha256'], 'parameters': baseline['parameters'],
                     'visible_loss': baseline['development_visible_loss'], 'eligible': baseline['development_eligible'],
                     'selected_C': choice == 'F00'})
        for turn, e in enumerate(evaluations, 1):
            row = {'field': field, 'condition': 'C', 'trajectory': trial, 'candidate': e['candidate'],
                   'generator_sha256': e['generator_sha256'], 'parameters': e['parameters'],
                   'visible_loss': e['visible_loss'], 'eligible': e['eligible'], 'selected_C': choice == e['candidate']}
            source = read(capture_path(trial, turn))
            row['response_sha256'] = source['response_sha256']
            row['native_code_scope'] = source['capture_method']
            row['generation_seconds_in_evaluation'] = [r.get('generator_seconds') for r in e['rows']]
            rows.append(row)
    table('CANDIDATE_REPRESENTATIONS.csv', rows)
    return model_rows


def annotation_sensitivity(source):
    changes = []
    for field, row in source.items():
        labels = reference_labels(row)
        raw = labels == 1
        orig = visible(labels)
        hidden = withheld(labels)
        for variant, operation in (('dilation_1px', ndi.binary_dilation), ('erosion_1px', ndi.binary_erosion)):
            # Avoid interpreting crop boundaries as independent physical contours.
            if variant == 'erosion_1px':
                fibers = operation(raw, border_value=1)
            else:
                fibers = operation(raw)
            revised = np.where(labels == 2, 2, fibers).astype(np.uint8)
            changes.append({
                'field': field, 'evaluator_only_variant': variant,
                'fiber_fraction_delta': float(np.mean(revised == 1) - np.mean(raw)),
                'visible_shift': score(visible(revised), orig, VISIBLE_SCALES)['loss'],
                'withheld_shift': score(withheld(revised), hidden, WITHHELD_SCALES)['loss'],
            })
    table('ANNOTATION_SENSITIVITY.csv', changes)
    return changes


def structural():
    hold = read(HELDOUT)
    rule = read(RULES)
    if rule['withheld_addendum_sha256'] != sha(EXCLUSION):
        raise ValueError('Registered primary withheld designation changed')
    source = acquisition_metadata()
    models = candidate_inventory()
    exclude = set(read(EXCLUSION)['strict_primary_excludes'])
    rows = []
    for case in hold['outcomes']:
        for attempt in case['outcome']['rows']:
            strict, grouped = strict_score(attempt, exclude)
            rows.append({
                'case': case['case_id'], 'field': case['field'], 'condition': case['condition'], 'trial': case.get('trial'),
                'run_key': case['run_key'], 'seed': attempt['identity']['seed'], 'source_sha256': case.get('source_sha256'),
                'representation': case.get('representation'), 'generation_success': bool(attempt.get('array_sha256')),
                'exact_composition': attempt.get('observed_counts') == source[case['field']]['exact_phase_counts'],
                'accepted': attempt['status'] == 'ELIGIBLE', 'status': attempt['status'],
                'visible_loss': attempt['visible_loss'], 'inclusive_withheld_loss': attempt['withheld_loss'],
                'strict_loss': strict, 'strict_cap3': min(3., strict) if strict is not None else None,
                'group_weighted_loss': grouped, 'withheld_individual': attempt.get('withheld_error', {}).get('errors_by_descriptor'),
                'distribution_errors': attempt.get('distribution_errors'), 'runtime_seconds': attempt.get('generator_seconds'),
                'failure': attempt['failures'], 'geometry_path': attempt.get('relative_array_path'),
                'array_sha256': attempt.get('array_sha256'), 'ensemble_min_hamming': case['outcome'].get('min_hamming'),
            })
    table('HELDOUT_STRUCTURAL_OUTCOMES.csv', rows)
    fields = all_fields(rows, 'strict_loss')
    sensitivity = {
        'all_original_descriptors': comparisons(all_fields(rows, 'inclusive_withheld_loss')),
        'cap_three': comparisons(all_fields(rows, 'strict_cap3')),
        'group_weights': comparisons(all_fields(rows, 'group_weighted_loss')),
        'accepted_only': comparisons(all_fields(rows, 'strict_loss', accepted=True)),
        'field_omission': {f: comparisons(all_fields(rows, 'strict_loss', omit_field=f)) for f in fields},
        'seed_omission': {s: comparisons(all_fields(rows, 'strict_loss', omit_seed=s)) for s in sorted({r['seed'] for r in rows})},
        'annotation': annotation_sensitivity(source),
    }
    stats = {'rows': rows, 'field_strict': fields, 'field_visible': all_fields(rows, 'visible_loss'),
             'paired_effects': comparisons(fields), 'sensitivity': sensitivity,
             'model_trials': models, 'heldout_sha256': sha(HELDOUT),
             'observed_source_families': ['F1'], 'specimen_independence': 'UNRESOLVED'}
    write(STRUCT, stats)
    struct_table = grid(('External field', 'A transfer', 'B matched', 'C adaptation', 'B extended'),
        [(f, *[fmt(m.get(c)) for c in METHODS]) for f, m in fields.items()])
    model_table = grid(('Chat', 'r0 visible loss', 'r1 visible loss', 'Selected representation'),
        [(r['trial'], fmt(r['r0_visible']), fmt(r['r1_visible']), r['selected']) for r in models])
    text('V0_7_8_HELDOUT_STRUCTURAL_RESULTS.md', 'Held-out external-field structural reconstruction',
         'Mean normalized strict withheld loss uses the full attempted set. Each C field average weights its two nested chats equally. Lower is better.',
         struct_table, f'{sum(row["accepted"] for row in rows)} of {len(rows)} logical realizations passed structural checks.',
         'Separate tables retain descriptor errors, null source descriptors, distribution distances, stochastic diversity, and all failures. The inclusive score retains the original descriptor group for sensitivity.')
    text('V0_7_8_LLM_GENERATIVE_ADAPTATION.md', 'Ordinary ChatGPT generator adaptation',
         'Eight original standalone chats contributed two genuine replies each. Shared quantitative prompts used source counts and visible descriptors plus the frozen composition-conditioned module. They contained no reference masks, native mechanical results, withheld values, or evaluation seeds.',
         model_table,
         'The single revision in each original chat received actual structural-only development feedback. Original UI-selected GPT-6.2 High labels and conversation identities are retained. A visible interface setting does not disclose the underlying model checkpoint or account context.',
         'Python source came directly from the displayed code frames and passed the registered source audit before bounded execution. Standalone chat scope avoids the prior project move. No extra repair calls or researcher source repairs were used.')
    return stats


def field_centered(rows, x, y):
    by_field = defaultdict(list)
    for row in rows:
        if row.get(x) is not None and row.get(y) is not None:
            by_field[row['field']].append((row[x], row[y]))
    left, right = [], []
    for observations in by_field.values():
        ax = mean(a for a, b in observations)
        ay = mean(b for a, b in observations)
        left.extend(a - ax for a, _ in observations)
        right.extend(b - ay for _, b in observations)
    rho = float(spearmanr(left, right).statistic) if len(left) > 2 and len(set(left)) > 1 and len(set(right)) > 1 else None
    return {'rho': rho, 'unique_realizations': len(left), 'field_count': len(by_field)}


def mesh_analysis(data):
    rows, sensitivity = [], []
    for item in data['refinement']:
        for level, result in sorted(item['mesh'].items()):
            for axis in ('X', 'Y'):
                record = result['directional_native_records'].get(axis)
                phase = result['phase_by_axis'][axis]
                rows.append({'field': item['field'], 'role': item['role'], 'geometry': item['array_key'], 'level': int(level),
                             'axis': axis, 'modulus': result['modulus_MPa'][axis], 'reference_modulus': result['reference_modulus_MPa'][axis],
                             'directional_ratio': result['modulus_MPa']['X'] / result['modulus_MPa']['Y']
                             if all(result['modulus_MPa'].values()) else None,
                             'same_mesh_error': result['joint_reference_relative']['joint_error'],
                             'joint_hit_2': result['joint_reference_relative']['joint_hit_2'],
                             'phase': phase, 'matrix_Q95': phase['1']['relative_Q95'] if phase else None,
                             'matrix_Q90': phase['1']['relative_Q90'] if phase else None,
                             'fiber_energy': phase['2']['elastic_energy_share'] if phase else None,
                             'status': record['status'] if record else 'NOT_RUN',
                             'native_record': record.get('compact_source') if record else None})
    keys = ('modulus', 'directional_ratio', 'matrix_Q95', 'matrix_Q90', 'fiber_energy')
    for i, entry in enumerate(rows):
        previous = next((r for r in rows[:i] if (r['field'], r['role'], r['axis'], r['level'])
                         == (entry['field'], entry['role'], entry['axis'], entry['level'] - 1)), None)
        relative = {k: abs(entry[k] / previous[k] - 1) if previous and entry[k] is not None and previous[k] else None for k in keys}
        change_error = None
        hit_changed = None
        if previous and previous['same_mesh_error'] is not None and entry['same_mesh_error'] is not None:
            change_error = abs(entry['same_mesh_error'] - previous['same_mesh_error'])
            hit_changed = entry['joint_hit_2'] != previous['joint_hit_2']
        rows[i].update(relative_changes_from_coarser=relative, absolute_joint_error_shift=change_error, joint_hit_changed=hit_changed)
        if entry['level'] == 3 and previous:
            sensitivity.append({'field': entry['field'], 'role': entry['role'], 'axis': entry['axis'],
                                'changes': relative, 'joint_error_shift': change_error, 'joint_hit_changed': hit_changed})
    table('NUMERICAL_VERIFICATION.csv', rows)
    return rows, sensitivity


def mesh_ranks(native):
    ranks = {}
    for level in ('1', '2', '3'):
        effects = {}
        for row in native['refinement']:
            result = row['mesh'][level]['joint_reference_relative']
            if row['role'] != 'REF' and result['complete']:
                effects.setdefault(row['field'], {})[row['role']] = result['joint_error']
        for field, methods in effects.items():
            if {'C1', 'C2'} <= methods.keys():
                methods['C'] = mean((methods.pop('C1'), methods.pop('C2')))
            ranks.setdefault(field, {})[f'H{level}'] = {
                'same_mesh_joint_error': methods,
                'order': sorted(methods, key=lambda method: (methods[method], method)),
                'B_minus_C_gap': methods['B'] - methods['C'] if {'B', 'C'} <= methods.keys() else None,
            }
    return ranks


def mesh_trends(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['field'], row['role'], row['axis']].append(row)
    trends = []
    for (field, role, axis), received in grouped.items():
        answer = {'field': field, 'role': role, 'axis': axis}
        for key in ('modulus', 'matrix_Q95', 'fiber_energy'):
            values = [r[key] for r in sorted(received, key=lambda r: r['level'])]
            if any(value is None for value in values) or len(values) != 3:
                answer[key] = 'INSUFFICIENT_NATIVE_CHECKS'
            else:
                coarse, fine = np.diff(values)
                if coarse * fine < 0:
                    answer[key] = 'NONMONOTONIC_ON_REGISTERED_MESHES'
                elif abs(fine) <= abs(coarse):
                    answer[key] = 'SHRINKING_PAIRED_SHIFT'
                else:
                    answer[key] = 'GROWING_PAIRED_SHIFT'
        trends.append(answer)
    table('NUMERICAL_TREND_CLASSIFICATIONS.csv', trends)
    return trends


def synthesis():
    stats = read(STRUCT)
    native = read(MECHANICS)
    frozen = read(MECH_COHORT)
    if native['native_cohort_sha256'] != sha(MECH_COHORT) or frozen['heldout_sha256'] != stats['heldout_sha256']:
        raise ValueError('Native outcomes mismatch the sealed stochastic inputs')
    structured = {(r['case'], r['seed']): r for r in stats['rows']}
    merged = []
    for entry in native['attempts']:
        struct = structured[entry['case'], entry['seed']]
        merged.append(entry | {
            'accepted': entry['complete'], 'visible_loss': struct['visible_loss'], 'strict_loss': struct['strict_loss'],
            'cap5_loss': entry['loss_by_cap']['0.05'], 'cap10_loss': entry['loss_by_cap']['0.1'],
            'cap20_loss': entry['loss_by_cap']['0.2'], 'uncapped_loss': entry['joint_error'],
            'first_2pct_joint_hit': float(entry['joint_hit_2']), 'first_1pct_joint_hit': float(entry['joint_hit_1']),
            'mechanical_seed_source': struct['geometry_path'], 'mesh_level': 2, 'run_key': struct['run_key'],
            **(struct['withheld_individual'] or {}),
        })
    table('GENERATED_MECHANICS.csv', merged)
    ref = []
    for field, record in native['references'].items():
        x, y = record['X'], record['Y']
        ex, ey = (r['E_MPa'] if r['accepted'] else None for r in (x, y))
        ref.append({'field': field, 'source_array_sha256': x['identity']['geometry_array_sha256'], 'mesh_level': 2,
                    'E_x_MPa': ex, 'E_y_MPa': ey, 'ratio_Ex_over_Ey': ex/ey if ex and ey else None,
                    'X_phase_stress_and_energy': phase_summary(x), 'Y_phase_stress_and_energy': phase_summary(y),
                    'X_status': x['status'], 'Y_status': y['status'],
                    'X_record': x['compact_source'], 'Y_record': y['compact_source']})
    table('REFERENCE_MECHANICS.csv', ref)
    fields = all_fields(merged, 'cap10_loss')
    mechanics_effects = comparisons(fields, PRIMARY_COMPARISONS[:3])
    mesh, shifts = mesh_analysis(native)
    pairs = { (r['field'], r['run_key'], r['seed']): r for r in merged if r['complete']}
    assoc_keys = ('visible_loss', 'strict_loss', *WITHHELD_SCALES)
    association = {key: field_centered(pairs.values(), key, 'joint_error') for key in assoc_keys}
    table('STRUCTURE_PROPERTY_ASSOCIATIONS.csv', [{'descriptor': key, **obs} for key, obs in association.items()])
    by_condition = []
    for field, structural_data in stats['field_strict'].items():
        for condition, loss in structural_data.items():
            subset = [r for r in stats['rows'] if r['field'] == field and r['condition'] == condition]
            mechanical_subset = [r for r in merged if r['field'] == field and r['condition'] == condition]
            by_condition.append({
                'field': field, 'physical_specimen': None, 'condition': condition, 'structural_loss': loss,
                'visible_structural_loss': stats['field_visible'][field][condition],
                'mechanical_loss': fields[field].get(condition), 'structural_attempts': len(subset),
                'structural_accepted': sum(r['accepted'] for r in subset),
                'mechanical_attempts': len(mechanical_subset), 'mechanical_complete': sum(r['complete'] for r in mechanical_subset),
                'joint_2pct_rate': average([r['first_2pct_joint_hit'] for r in mechanical_subset]),
                'joint_1pct_rate': average([r['first_1pct_joint_hit'] for r in mechanical_subset]),
                'x_signed_bias': average([r.get('X_bias') for r in mechanical_subset]),
                'y_signed_bias': average([r.get('Y_bias') for r in mechanical_subset]),
                'directional_ratio_error': average([r.get('ratio_error') for r in mechanical_subset]),
                'ensemble_min_hamming': min((r['ensemble_min_hamming'] for r in subset
                                             if r['ensemble_min_hamming'] is not None), default=None),
                'mean_generator_seconds': average([r['runtime_seconds'] for r in subset]),
                'development_candidates_per_trajectory': 1 if condition == 'A' else (16 if condition == 'B_EXTENDED' else 3),
                'structural_delta_vs_A': structural_data.get('A', loss) - loss,
                'mechanical_delta_vs_A': fields[field].get('A', fields[field].get(condition)) - fields[field].get(condition)
                    if fields[field].get(condition) is not None and fields[field].get('A') is not None else None,
            })
    table('FIELD_COMPARISONS.csv', by_condition)
    sensitivity = {
        key: comparisons(all_fields(merged, metric, accepted=(key == 'accepted_only')), PRIMARY_COMPARISONS[:3])
        for key, metric in (('cap_5pct', 'cap5_loss'), ('cap_20pct', 'cap20_loss'), ('accepted_only', 'uncapped_loss'))
    }
    sensitivity['field_omission'] = {f: comparisons(all_fields(merged, 'cap10_loss', omit_field=f), PRIMARY_COMPARISONS[:3]) for f in fields}
    sensitivity['seed_omission'] = {seed: comparisons(all_fields(merged, 'cap10_loss', omit_seed=seed), PRIMARY_COMPARISONS[:3])
                                    for seed in sorted({r['seed'] for r in merged})}
    result = {'heldout_mechanics_sha256': sha(MECHANICS), 'structural_analysis_sha256': sha(STRUCT),
              'reference_mechanics': ref, 'merged_attempts': merged, 'field_summary': by_condition,
              'field_mechanical': fields, 'mechanical_effects': mechanics_effects, 'mesh': mesh, 'H2_H3_shifts': shifts,
              'association': association, 'native_receipts': native['receipts'], 'sensitivity': sensitivity,
              'same_mesh_method_ranks': mesh_ranks(native), 'numerical_trend_classifications': mesh_trends(mesh),
              'distinct_association_realizations': len(pairs),
              'associations_are_descriptive': True, 'specimen_generalization': 'NOT_ESTABLISHED',
              'verified_families': ['F1'], 'P3': read(COHORT)['P3_primary_status']}
    write(ANALYSIS, result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('structural', 'synthesis'))
    globals()[parser.parse_args().action]()
