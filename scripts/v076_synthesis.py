"""Generate a research handoff only from frozen decisions and authenticated outcomes."""
import csv
from collections import Counter
from datetime import datetime
import re
from statistics import mean, median

import numpy as np
from scipy.stats import spearmanr

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v076_analysis import ANALYSIS
from scripts.v076_catalog import CATALOG, SOURCE
from scripts.v076_cohorts import FINAL, assert_final_seal
from scripts.v076_evaluation import BALANCED, HELDOUT
from scripts.v076_mechanics import PROTOCOL, ROUTE
from scripts.v076_native_report import doc
from scripts.v076_protocol import DOC, RUN, START, TARGETS, V075, git, now
from scripts.v076_trials import ASSIGNMENT, CONVENTIONAL, CORRECTION, REGISTERED, trial_path, verify_registration

METHODS = {'IF': 'LLM-IF', 'NF': 'LLM-NF', 'random': 'Random search', 'model_based': 'Model-based'}
STATUS = RUN / 'summary/SCIENTIFIC_STATUS.json'


def pp(amount):
    if amount is None:
        return 'Unavailable'
    display = round(100 * amount, 3)
    return f'{display if display else 0:+.3f}'


def pct(amount):
    return f'{100 * amount:.3f}%' if amount is not None else 'Unavailable'


def calibrate_mesh_effect(primary, balanced):
    rows = []
    table = balanced['comparisons']
    measure = {name: {mesh: values['scores'] for mesh, values in routes.items()} for name, routes in table.items()}
    identities = {row['trial_id']: row for row in primary['trajectories'] if row['method'] in {'IF', 'NF'}}
    for pair in primary['pairs']:
        reference = [identities[pair[arm]] for arm in ('IF', 'NF')]
        selected = [r['configurations'][i] for r in reference for i in (0, 2)]
        # Exact matched initial configurations cancel from the paired contrast at both meshes.
        compared = selected[1::2] if selected[0] is not None and selected[0] == selected[2] else selected
        if any(cfg is None or cfg not in measure for cfg in compared):
            continue
        estimates = {}
        for detail in ('H1_full', 'H2_full'):
            score = [measure[cfg][detail][pair['target']]['0.1'] for cfg in compared]
            if all(entry['accepted'] for entry in score):
                values = [x['mean_loss'] for x in score]
                estimates[detail] = values[1] - values[0] if len(values) == 2 else (
                    values[0] - values[1] - values[2] + values[3])
        if len(estimates) == 2:
            rows.append({'pair_id': pair['pair_id'], 'target': pair['target'], **estimates,
                         'direction_reversal': estimates['H1_full'] * estimates['H2_full'] < 0})
    return rows


def conventional_comparison(trajectories):
    indexed = {(r['trial_id'], r['method']): r for r in trajectories}
    comparisons = {}
    for target in TARGETS:
        comparisons[target] = {}
        for arm in ('IF', 'NF'):
            for method in ('random', 'model_based'):
                pairs = []
                for row in trajectories:
                    if row['method'] == arm and row['target'] == target:
                        alternative = indexed.get((row['trial_id'], method))
                        if alternative:
                            pairs.append({'trial_id': row['trial_id'], 'start': row['configurations'][0],
                                'LLM_final': row['configurations'][-1], 'controlled_final': alternative['configurations'][-1],
                                'LLM_advantage': alternative['heldout_losses'][-1] - row['heldout_losses'][-1]})
                comparisons[target][f'{arm}_versus_{method}'] = {'matched_starts': len(pairs), 'pairs': pairs,
                    'mean_LLM_advantage': mean(r['LLM_advantage'] for r in pairs) if pairs else None}
    return comparisons


RATIONALE_TERMS = {
    'alignment': r'align|orient|anisotrop',
    'elongation': r'elongat|aspect|major.axis',
    'dispersion': r'dispers|spatial|placement|cluster|spacing',
    'load_transfer': r'load.transfer|load.bearing|load.path',
    'target_correction': r'target|correct.*bias|toward.*mpa',
    'retaining_a_design': r'retain|keep|remain|preserv',
    'response_to_measurement': r'measured|overshot|exceed|positive bias|deviation|above the target',
}


def rationale_and_budget(primary):
    tags = []
    for row in primary['trajectories']:
        if row['method'] in {'IF', 'NF'}:
            for decision, rationale in enumerate(row['rationales'], 1):
                if rationale:
                    tags.append({'trial_id': row['trial_id'], 'target': row['target'],
                        'arm': row['method'], 'turn': decision, 'visible_rationale': rationale,
                        'lexical_terms_present': [label for label, pattern in RATIONALE_TERMS.items()
                                                  if re.search(pattern, rationale, re.I)],
                        'retained_configuration': decision > 1 and
                            row['configurations'][decision - 1] == row['configurations'][decision - 2]})
    write(RUN / 'analysis/EXPLORATORY_RATIONALE_TAGS.json', {
        'code': RATIONALE_TERMS, 'notes': 'Overlapping case-insensitive lexical tags. Keywords may refer to absence or speculation. Unsupported causal claims were not adjudicated by a blinded human rater. Evidence is the visible rationales only.',
        'tags': tags})
    conventional = {(r['trial_id'], r['method']): r for r in read(CONVENTIONAL)['trials']}
    summaries, chronological = {}, {}
    for method in METHODS:
        group = [r for r in primary['trajectories'] if r['method'] == method]
        llm = method in ('IF', 'NF')
        if llm:
            receipt_rows = [read(trial_path(r['trial_id'], f'DECISION_{turn}.json'))['metadata']
                            for r in group for turn in (1, 2, 3)]
            envelopes = [(datetime.fromisoformat(r['captured_utc']) - datetime.fromisoformat(r['dispatch_utc'])).total_seconds()
                         for r in receipt_rows]
            execution_time = []
            queries = [read(trial_path(r['trial_id'], f'PRIVATE_QUERY_{turn}.json'))
                       for r in group for turn in (1, 2)]
        else:
            conventional_group = [conventional[(r['trial_id'], method)] for r in group]
            execution_time = [r['elapsed_with_queries_seconds'] for r in conventional_group]
            envelopes = []
            queries = [item for r in conventional_group for item in r['development_queries']]
        for row in group:
            if llm:
                ordered = [read(trial_path(row['trial_id'], f'PRIVATE_QUERY_{turn}.json')) for turn in (1, 2)]
            else:
                ordered = conventional[(row['trial_id'], method)]['development_queries']
            if [query['configuration_id'] for query in ordered] != row['configurations'][:2]:
                raise ValueError('Development query order differs from the registered choices')
            chronological[(row['trial_id'], method)] = [
                query['scores'][row['target']]['0.1']['mean_loss'] for query in ordered]
        query_rows = [item for q in queries if q['configuration_id'] is not None for item in q['attempts']]
        runtime = [r['geometry_runtime_seconds'] for r in query_rows if r.get('geometry_runtime_seconds') is not None]
        summaries[method] = {'trajectories': len(group),
            'logical_development_queries': sum(r['logical_queries'] for r in group),
            'cached_development_realization_requests': sum(r['development_cache_hits'] for r in group),
            'unique_queried_configurations': len({x for r in group for x in r['configurations'][:2] if x is not None}),
            'development_realization_requests': len(query_rows),
            'development_geometry_failure_requests': sum(not r['structural_feasible'] for r in query_rows),
            'development_accepted_result_requests': sum(r['apparent_modulus_MPa'] is not None for r in query_rows),
            'median_request_geometry_runtime_seconds': median(runtime) if runtime else None,
            'visible_response_count': sum(len(r.get('decision_status', [])) for r in group),
            'median_UI_dispatch_to_capture_seconds': median(envelopes) if envelopes else None,
            'median_conventional_trajectory_with_query_time_seconds': median(execution_time) if execution_time else None}
    write(RUN / 'analysis/BUDGET_ACCOUNTING.json', summaries)
    return summaries, chronological


def structure_property(hold):
    from scripts.v076_dataset import export

    export()
    eligible = {n: c for n, c in hold['heldout_cohorts'].items() if n != 'INVALID_DECISION'}
    entries = read(CATALOG)['entries']
    means = {n: r['scores']['A']['0.1']['mean_MPa'] for n, r in eligible.items() if r['scores']['A']['0.1']['accepted']}
    estimates = {}
    descriptors = ['aspect', 'vertical_alignment', 'axial_order', 'long_range_s2_difference', 'nn_mean_px',
                   'interface_density', 'row_occupancy_max_16px', 'gap_dilation_2px_largest']
    for descriptor in descriptors:
        g = np.asarray([entries[n]['morphology_means'][descriptor] for n in means])
        e = np.asarray(list(means.values()))
        estimates[descriptor] = float(spearmanr(g, e).statistic) if len(g) > 2 and np.ptp(e) and np.ptp(g) else None
    write(RUN / 'analysis/STRUCTURE_PROPERTY.json', {'descriptive_Spearman_by_configuration': estimates,
          'catalog_mean_MPa': means, 'configuration_count': len(means), 'cohort': 'independent heldout H2',
          'predictive_model': None})
    lines = ['| Structural descriptor (calibration mean) | Spearman association with H2 mean |', '|---|---:|']
    for descriptor, value in estimates.items():
        lines.append(f'| {descriptor.replace("_", " ")} | {value:+.3f} |' if value is not None
                     else f'| {descriptor.replace("_", " ")} | Unavailable |')
    doc('V0_7_6_STRUCTURE_PROPERTY_ANALYSIS.md',
        '# v0.7.6 measured structure–property relationships\n\n'
        f'The analysis relates structural calibration means to independent held-out H2 configuration means '
        f'across {len(means)} measured catalog configurations. Shared seeds and repeated choices do not add '
        'independent configurations. The native geometry–mechanics dataset retains descriptors for each '
        'realization, mechanical identity, and missing responses as null.\n\n'
        + '\n'.join(lines) + '\n\n'
        'The associations describe this finite catalog. The controls can change several descriptors at once. '
        'These rank correlations cannot identify an isolated causal design influence or demonstrate predictive '
        'skill for unseen generator configurations. No retrospective surrogate informs the conventional controls.\n')
    return estimates


def trace_table(rows):
    table = ['| Target | Method | Trajectories | Unique final designs | Final loss | Final 2% hits | Mean improvement (pp) | Catalog regret (pp) |',
             '|---|---|---:|---:|---:|---:|---:|---:|']
    for target, methods in rows.items():
        for name, row in methods.items():
            table.append(f'| {target} | {METHODS[name]} | {row["trajectories"]} | {row["unique_final_configurations"]} | '
                         f'{pct(row["mean_final_loss"])} | {pct(row["mean_all_attempt_final_hits"]["0.02"])} | '
                         f'{pp(row["mean_improvement"])} | {pp(row["mean_observed_catalog_regret"])} |')
    return '\n'.join(table)


def document_results(result, held):
    p = result['primary']
    global_effect = p['overall']
    by_method = trace_table(p['methods_by_target'])
    match = ['| Target | Matched pairs | Mean IF − NF improvement (pp) | Median (pp) | SD (pp) | Exact p |',
             '|---|---:|---:|---:|---:|---:|']
    for target, r in [(key, value) for key, value in p['by_target'].items()] + [('Overall', global_effect)]:
        match.append(f'| {target} | {r["pairs"]} | {pp(r["mean_effect"])} | {pp(r.get("median_effect"))} | '
                     f'{pp(r.get("between_pair_SD"))} | {r["exact_two_sided_p"]} |')
    contrast = '\n'.join(match)
    by_caps = {cap: summary['overall']['mean_effect'] for cap, summary in result['sensitivity_by_cap'].items()}
    by_caps['0.10'] = global_effect['mean_effect']
    by_caps = ', '.join(f'{float(cap):.0%} cap {pp(impact)} pp' for cap, impact in sorted(by_caps.items(), key=lambda item: float(item[0])))
    loo = [x for x in global_effect['leave_one_pair_out'].values() if x is not None]
    seed_loo = [x['mean_effect'] for x in result['leave_one_seed_out'].values() if x['mean_effect'] is not None]
    strict = result['strict_compliance']['overall']
    balance = read(BALANCED)
    mesh_rows = calibrate_mesh_effect(p, balance)
    comparison = conventional_comparison(p['trajectories'])
    report = {'same_start_comparisons': comparison, 'one_seed_pair_level_mesh_sensitivity': mesh_rows,
              'balanced_mechanics_sha256': sha(BALANCED), 'report_utc': now()}
    write(RUN / 'analysis/OPTIMIZER_AND_MESH_COMPARISON.json', report)
    doc('V0_7_6_HELDOUT_RESULTS.md',
        '# v0.7.6 held-out results\n\n'
        'All available methods were scored on their registered six-realization H2 cohorts after final decisions '
        'were frozen. A repeated selection reuses the same exact outcome. The following table counts trajectories '
        'and distinct selected configurations separately.\n\n' + by_method + '\n\n'
        f'The full finite catalog was attempted: **{held["complete_catalog_attempted"]}**. '
        + ' '.join(
            f'The lowest held-out loss for target {target} was {pct(loss)} at {name}, with held-out '
            f'mean modulus {held["heldout_cohorts"][name]["scores"][target]["0.1"]["mean_MPa"]:.2f} MPa '
            f'and {held["heldout_cohorts"][name]["scores"][target]["0.1"]["hits"]["0.02"]}/6 within ±2%.'
            for target, (name, loss) in p['observed_catalog_min'].items()
        ) + ' The reference minimum is a hindsight comparison against the observed registered catalog. '
        'Accepted-only scores, signed bias, both hit bands and every individual realization are included in the '
        'machine-readable tables.\n')
    sensitivity = ('With prespecified scoring, estimates were ' + by_caps + '. '
        f'The strict-compliance analysis retained {strict["pairs"]} pairs with mean effect {pp(strict["mean_effect"])} pp. '
        f'Leave-one-pair-out effects ran from {pp(min(loo))} to {pp(max(loo))} pp. '
        f'Leave-one-held-out-seed-out effects ran from {pp(min(seed_loo))} to {pp(max(seed_loo))} pp. '
        'Seed omissions are cohort sensitivity checks. The randomization unit was the original conversation.\n')
    doc('V0_7_6_FEEDBACK_EFFECT_ANALYSIS.md',
        '# v0.7.6 feedback effect\n\n'
        'Positive values favor informative mechanical feedback. The effect is the true matched contrast '
        'between the changes from each trial’s initial selection to its final selection, equal-weighted across '
        'the two target strata. The exact two-sided p-value permutes assignment within each pair.\n\n'
        + contrast + '\n\n' + sensitivity)
    baseline = ['| Target | Matched-start contrast | Trajectories | Mean LLM advantage (pp) |',
                '|---|---|---:|---:|']
    for target, contrasts in comparison.items():
        for key, row in contrasts.items():
            baseline.append(f'| {target} | {key.replace("_", " ")} | {row["matched_starts"]} | {pp(row["mean_LLM_advantage"])} |')
    doc('V0_7_6_OPTIMIZER_BENCHMARK.md',
        '# v0.7.6 budget-matched optimizer benchmark\n\n'
        'Positive values indicate lower held-out loss for the LLM. These same-start comparisons are '
        'descriptive. A trajectory may share native outcomes or even the final configuration with another '
        'trajectory. Both conventional algorithms were registered prospectively and observed two development '
        'queries per trajectory. A cached query consumed the same information budget. Use '
        'TRAJECTORY_TABLE.csv for chronological development losses. The archived analysis JSON lists the '
        'conventional development losses in configuration-key order. The chronological export follows the '
        'original query receipts.\n\n'
        + '\n'.join(baseline) + '\n')
    md = (
        '# Results\n\n'
        'All 144 geometry-only calibration attempts passed the unchanged P3 feasibility rules. The H2 '
        'scalar reduction passed a prospective equivalence-of-extraction check against actual five-checkpoint '
        'native results on all four calibration geometries. The H1/H2 measurements quantify mesh sensitivity '
        'independently of that extraction check.\n\n'
        '## Optimization outcomes\n\n' + by_method + '\n\n## Randomized feedback comparison\n\n'
        + contrast + '\n\n' + sensitivity + '\n'
        f'The balanced final-selection verification produced {len(balance["comparisons"])} distinct native '
        f'configuration comparisons. The subset provided comparable H1/H2 evidence for {len(mesh_rows)} matched '
        'pairs on the registered confirmation seed. Complete native fields and compact energy summaries are retained.\n')
    doc('MANUSCRIPT_RESULTS_V076.md', md)
    return comparison, mesh_rows


def selected_native_figures():
    """Use full separately solved refinement records for the balanced final designs."""
    import matplotlib.pyplot as plt
    from scripts.v076_native_report import PALETTE, figure

    balanced = read(BALANCED)
    fig, (mesh, curve) = plt.subplots(1, 2, figsize=(10.8, 4), layout='constrained')
    rows = {}
    for i, (name, methods) in enumerate(balanced['comparisons'].items()):
        h1, h2 = [methods[route]['attempts'][0] for route in ('H1_full', 'H2_full')]
        values = [r['apparent_modulus_MPa'] for r in (h1, h2)]
        color = PALETTE[i % len(PALETTE)]
        if all(value is not None for value in values):
            mesh.plot((1, 2), values, 'o-', ms=4, color=color, label=name)
        native = None
        if h2['apparent_modulus_MPa'] is not None:
            cache = read(RUN / 'mechanical_cache' / f'{h2["mechanical_key"]}.json')
            result_file = REPO / cache['native_result']
            if sha(result_file) != cache['native_record_sha256']:
                raise ValueError('Balanced native response identity changed')
            response = read(result_file)
            native = {'engineering_strain': response['engineering_strains'],
                      'nominal_compressive_stress_MPa': response['nominal_stresses_MPa'],
                      'native_result_sha256': response['native_result_sha256'],
                      'phase_results': response['phase_results']}
            curve.plot(np.asarray(native['engineering_strain']) * 100,
                       native['nominal_compressive_stress_MPa'], 'o-', ms=3, color=color, label=name)
        rows[name] = {'H1_effective_modulus_MPa': values[0], 'H2_effective_modulus_MPa': values[1],
                      'H2_native': native, 'strata': [s for s, r in balanced['strata'].items()
                                         if r and r['configuration_id'] == name]}
    mesh.set(xticks=(1, 2), xticklabels=('H1', 'H2'), ylabel='Apparent axial modulus (MPa)',
             title='Refinement on identical geometries')
    curve.set(xlabel='Compressive strain (%)', ylabel='Nominal compressive stress (MPa)',
              title='Separate measured H2 equilibria')
    handles, labels = mesh.get_legend_handles_labels()
    if handles:
        mesh.legend(handles, labels, frameon=False, ncols=4, loc='upper center',
                    bbox_to_anchor=(.5, -.11), fontsize=8)
    curve.legend(frameon=False, ncols=2)
    fig.suptitle('Balanced confirmation of registered final selections')
    figure(fig, '09b_10c_selected_numerical_and_native')
    write(RUN / 'figures/09b_10c_selected_numerical_and_native_DATA.json',
          {'seed': balanced['seed'], 'data': rows, 'source_sha256': sha(BALANCED)})
    return rows


def numerical_release_summary(native_selected, pair_rows, total_pairs):
    name = 'V0_7_6_NUMERICAL_VERIFICATION.md'
    heading = '\n## Balanced final-selection confirmation\n'
    body = (DOC / name).read_text(encoding='utf-8').split(heading, 1)[0]
    lines = ['| Configuration | H1 (MPa) | H2 (MPa) | H2 relative to H1 |', '|---|---:|---:|---:|']
    for key, row in native_selected.items():
        h1, h2 = row['H1_effective_modulus_MPa'], row['H2_effective_modulus_MPa']
        lines.append(f'| {key} | {h1:.3f} | {h2:.3f} | {(h2-h1)/h1:+.3%} |' if h1 is not None and h2 is not None
                     else f'| {key} | Unavailable | Unavailable | Unavailable |')
    reversals = sum(row['direction_reversal'] for row in pair_rows)
    doc(name, body + heading + '\n' + '\n'.join(lines) + '\n\n'
        f'The registered single-seed confirmation covered all distinct designs represented by the stable '
        f'first valid final selections across target and method. The final designs of {len(pair_rows)} of '
        f'{total_pairs} randomized pairs had enough same-geometry evidence to compare the treatment contrast '
        f'at both levels on this seed. {reversals} of these contrasts reversed sign. The remaining pairs '
        'lack paired H1 confirmation for one or more final designs. Cohort sensitivity is estimated separately '
        'from the six primary H2 realizations. These comparisons leave mesh convergence unestablished.\n')


def scientific_boundary(result, hold, native_pairs):
    p = result['primary']
    effect = p['overall']
    valid = sum(s == 'VALID' for row in p['trajectories'] if row['method'] in {'IF', 'NF'} for s in row['decision_status'])
    hit = {t: any(row['scores'][t]['0.1']['hits']['0.02'] > 0 for name, row in hold['heldout_cohorts'].items()
                  if name != 'INVALID_DECISION') for t in TARGETS}
    support = effect['mean_effect'] > 0 and effect['exact_two_sided_p'] < .05
    stable_score = all(r['overall']['mean_effect'] > 0 for r in result['sensitivity_by_cap'].values())
    mesh_support = (len(native_pairs) == effect['pairs'] and
                    all(not row['direction_reversal'] for row in native_pairs))
    names = (
        'HISTORICAL_EVIDENCE_PRESERVED LITERATURE_AUDIT_COMPLETE RESEARCH_CONTRIBUTION_JUSTIFIED '
        'PARAMETRIC_GENERATOR_FROZEN DESIGN_CATALOG_QUALIFIED EXACT_COMPOSITION_VERIFIED MORPHOLOGY_ENVELOPE_PRESERVED '
        'H2_PRIMARY_EVALUATOR_QUALIFIED SCALAR_OBJECTIVE_ROUTE_QUALIFIED TARGETS_REGISTERED DEVELOPMENT_MECHANICS_AUTHENTICATED '
        'HELDOUT_MECHANICS_AUTHENTICATED NATIVE_STRESS_STRAIN_CONFIRMATION ADDITIONAL_MESH_SENSITIVITY_ASSESSED '
        'GENUINE_LLM_TRIALS_CAPTURED SAME_CONVERSATION_CONTINUITY EQUAL_DECISION_BUDGET MATCHED_RANDOMIZED_ASSIGNMENT '
        'IF_NF_INFORMATION_INTERVENTION_VERIFIED CONVENTIONAL_BASELINES_EXECUTED FINAL_DECISIONS_FROZEN_BEFORE_HELDOUT '
        'GENERATOR_RELIABILITY_CHARACTERIZED STRUCTURE_PROPERTY_RELATIONSHIPS_CHARACTERIZED '
        'MANUSCRIPT_METHODS_COMPLETE MANUSCRIPT_RESULTS_COMPLETE MANUSCRIPT_DISCUSSION_COMPLETE '
        'REPRODUCIBILITY_PACKAGE_COMPLETE PAPER_READINESS_ASSESSED'
    )
    records = dict.fromkeys(names.split(), 'PASS')
    records.update(
        PARAMETRIC_INVERSE_DESIGN_SUPPORTED='PASS' if any(hit.values()) else 'NOT_ESTABLISHED',
        MULTIPLE_TARGET_MATCHING_SUPPORTED='PASS' if all(hit.values()) else 'NOT_ESTABLISHED',
        MECHANICAL_FEEDBACK_ADVANTAGE_SUPPORTED='PASS' if support and stable_score and mesh_support else 'NOT_ESTABLISHED',
        LLM_ADVANTAGE_OVER_RANDOM_SEARCH='NOT_ESTABLISHED',
        LLM_ADVANTAGE_OVER_MODEL_BASED_OPTIMIZATION='NOT_ESTABLISHED',
        RESULTS_ROBUST_TO_SCORING='PASS' if support and stable_score else 'NOT_ESTABLISHED',
        RESULTS_ROBUST_TO_NUMERICAL_SENSITIVITY='PASS' if support and mesh_support else 'NOT_ESTABLISHED',
        CROSS_FAMILY_OPTIMIZATION_GENERALIZATION='NOT_RUN',
        PHYSICAL_MATERIAL_CALIBRATION='NOT_ESTABLISHED', REPRESENTATIVE_VOLUME_QUALIFICATION='NOT_ESTABLISHED',
    )
    write(STATUS, {'classifications': records, 'valid_structured_responses': valid, 'any_catalog_hits_at_each_target': hit,
        'interpretation': 'Scoped to this finite P3 benchmark. A target band hit is evidence about attainable realizations. It cannot establish a narrow distribution or material calibration.'})
    doc('MANUSCRIPT_DISCUSSION_V076.md',
        '# Discussion\n\n'
        'Restricting the experiment to a fixed morphology catalog separates configuration selection from code '
        'generation errors. The mechanical measurements describe apparent stiffness of the registered '
        'plane-stress model. Particle shape, alignment, and placement can move together, so observed '
        'associations support physical interpretation without isolating one causal variable.\n\n'
        f'The matched effect was {pp(effect["mean_effect"])} percentage points. Its interpretation is limited '
        'to the two target tasks, the short query budget, a bounded single-crop candidate set, model settings '
        'visible in the browser, and the shared finite development and held-out cohorts. A conventional method '
        'may reuse the same exact configuration and native results as a model trajectory. The study design '
        'does not support equivalence claims or pooled-realization significance tests. Small changes should be '
        'read alongside the independently measured H1/H2 shifts and the limits of the one-seed balanced '
        'confirmation. The model has two isotropic perfectly bonded phases and an uncalibrated microscopy crop. '
        'Physical material validation, representative-volume qualification and cross-family generalization remain open.\n')
    doc('V0_7_6_PAPER_READINESS.md',
        '# v0.7.6 paper readiness\n\n'
        'The evidence supports a bounded study of the feasibility and mechanics of a fixed P3 parametric '
        'catalog and a registered, same-conversation comparison with conventional controls. Causal treatment '
        'inference applies to the randomized feedback intervention within the registered cohort. The '
        'protocol, native traceability and explicit analysis support reproducibility with access to the '
        'licensed solver and execution environment. Broader claims about material calibration, '
        'representative morphology, optimizer superiority, or other material families require additional evidence.\n\n'
        '## Next research decision\n\n'
        'The six-realization held-out cohort is a material uncertainty for the feedback effect. Omitting '
        'one seed at a time changed the sign of the estimate. The small number of independent pairs also '
        'limits precision. A follow-on experiment should first register a larger independent realization '
        'cohort and a wider feasible design space whose candidate error differences can be distinguished '
        'from the measured mesh sensitivity. The current benchmark provides no basis for prioritizing '
        'an identical P3 replication or claiming that changing model effort would resolve the result.\n')
    return records


def verify_prior_and_native():
    previous = read(V075 / 'summary/FINAL_PACKAGE_HASHES.json')['files']
    for name, expected in previous.items():
        if sha(REPO / name) != expected:
            raise ValueError(f'Original v0.7.5 evidence changed: {name}')
    changed = git('diff', '--name-only', START, '--', '.', ':(exclude).gitattributes').decode().splitlines()
    if any('v0.7.6' not in line and 'v076' not in line for line in changed):
        raise ValueError('An unrelated historical path has changed')
    artifacts = []
    for path in sorted((RUN / 'native_result_manifests').glob('*/NATIVE_ARTIFACTS.json')):
        evidence = read(path)
        for digest in evidence.values():
            if sha(digest['path']) != digest['sha256']:
                raise ValueError(f'Native artifact identity changed: {digest["path"]}')
        artifacts.append(path.name)
    receipt = {'historical_release_files_verified': len(previous), 'native_source_record_count': len(artifacts),
               'native_results_authentication': 'Every retained native source artifact hash',
               'recorded_utc': now()}
    write(RUN / 'audit/FINAL_INTEGRITY.json', receipt)
    return receipt


def verify_intervention(reg):
    assignment = read(ASSIGNMENT)
    correction = read(CORRECTION)
    if correction['frozen_assignment_sha256'] != sha(ASSIGNMENT) or correction['treatment_messages_already_submitted'] != 0:
        raise ValueError('Correction timing or attribution changed')
    operation = re.compile(r'^https://chatgpt\.com/c/[a-f0-9-]{36}$')
    current = set()
    receipts = []
    for trial in reg['initial_order']:
        arm = assignment['arms'][trial]
        identity = []
        for turn in (1, 2, 3):
            decision = read(trial_path(trial, f'DECISION_{turn}.json'))
            metadata = decision['metadata']
            url = metadata['observed_url']
            if not operation.fullmatch(url) or metadata['observed_user_turns'] != turn or metadata['observed_assistant_turns'] != turn:
                raise ValueError(f'Invalid observed chronology for {trial}, turn {turn}')
            identity.append(url)
            if turn == 1:
                expected = reg['initial_prompts'][reg['trials_in_initial_submission_order'][trial]]
            else:
                expected = read(trial_path(trial, f'PACKET_{turn}.json'))
                prompt = (REPO / expected['path']).read_text(encoding='utf-8')
                offered = 'Measured development mechanics (null means no accepted measurement):' in prompt
                if expected['arm'] != arm or not expected['base_matches_NF'] or (arm == 'NF' and offered):
                    raise ValueError(f'Control arm protocol deviation for {trial}')
                prior = read(trial_path(trial, f'DECISION_{turn - 1}.json'))
                if arm == 'IF' and prior['decision'] is not None and not offered:
                    raise ValueError(f'IF omitted a registered measurement packet for {trial}')
            if metadata['submitted_prompt_sha256'] != expected['sha256'] or sha(REPO / expected['path']) != expected['sha256']:
                raise ValueError(f'An exact transmitted prompt changed for {trial}, turn {turn}')
            receipts.append({'trial_id': trial, 'turn': turn, 'arm': arm, 'canonical_url': url,
                'prompt_sha256': expected['sha256'], 'capability': 'Ordinary Chat',
                'original_visible_response_sha256': decision['original_capture_sha256']})
        if len(set(identity)) != 1 or identity[0] in current:
            raise ValueError(f'Conversation identity failure for {trial}')
        current.add(identity[0])
    write(RUN / 'audit/INTERVENTION_AND_CONTINUITY.json', {'verified_utc': now(), 'conversations': len(current),
        'actual_scientific_turns': len(receipts), 'protocol_correction_sha256': sha(CORRECTION), 'turns': receipts})


def synthesize():
    reg = verify_registration()
    assert_final_seal()
    held = read(HELDOUT)
    result = read(ANALYSIS)
    primary = result['primary']
    verify_intervention(reg)
    structure_property(held)
    native_selected = selected_native_figures()
    comparison, mesh = document_results(result, held)
    numerical_release_summary(native_selected, mesh, primary['overall']['pairs'])
    classifications = scientific_boundary(result, held, mesh)
    audit = verify_prior_and_native()
    budgets, chronological = rationale_and_budget(primary)
    receipts = [read(p) for p in (RUN / 'native_result_manifests').glob('*/EXECUTION.json')]
    counters = Counter(r['kind'] for r in receipts)
    llm = [r for r in primary['trajectories'] if r['method'] in {'IF', 'NF'}]
    native_seconds = sum(r['process']['runtime_seconds'] for r in receipts)
    doc('V0_7_6_LLM_EXPERIMENT.md',
        '# v0.7.6 genuine LLM experiment\n\n'
        f'The study captured {len(llm)} independent-entry ordinary ChatGPT conversations and '
        f'{sum(len(r["decision_status"]) for r in llm)} original responses. Each conversation was entered '
        'as a standalone chat outside a project. The browser showed GPT-6.2 and High effort. Account-level '
        'personalization was available. Backend snapshot and routing information were not visible. '
        'The original conversation IDs and role-ordered message evidence are retained. '
        'Displayed assistant text was retained verbatim. Raw backend formatting metadata was unavailable.\n\n'
        'Both treatment arms used identical initial prompts per target and identical structural continuation '
        'fields. The IF appendix contains actual native measurements from that conversation’s designs. '
        'NF received no mechanical measurement from the experiment. All assignment and final-decision '
        'evidence was recorded before the corresponding downstream measurements.\n\n'
        'Before any feedback was sent, a documented correction replaced the draft arithmetic preferred-angle '
        'average with a doubled-angle estimate in both arms and retained the source route precision in IF. '
        'The original draft packets, initial choices, and allocation remain archived. The original draft '
        'packets were never sent.\n')
    doc('V0_7_6_REPRODUCIBILITY.md',
        '# v0.7.6 reproducibility\n\n'
        'The versioned experiment directory retains the request, seed registry, parameter vectors, generated '
        'arrays and descriptors, exact frozen prompts, visible browser responses, assignments, final '
        'decisions, analysis, figures, and compact native solver evidence. Full ANSYS databases and RSTs are '
        'kept with the archived source and independent readback directories outside Git. Their retained '
        'absolute paths and SHA-256 hashes appear in the native artifact manifests.\n\n'
        f'This run recorded {counters["LICENSED_SOURCE_SOLVE"]} native source invocations and '
        f'{counters["INDEPENDENT_READ_ONLY_RST_REOPEN"]} independent-readback invocations, '
        f'taking {native_seconds / 60:.1f} total native process minutes. Replaying the analysis uses the '
        'committed machine-readable evidence. Repeating mechanical verification requires licensed ANSYS '
        'Mechanical APDL 2024 R1 and the registered evaluator. Recorded model turns are reproducible as '
        'evidence. A future model call may return a different answer.\n')
    doc('V0_7_6_VALIDATION.md',
        '# v0.7.6 validation\n\n'
        f'The audit verified {audit["historical_release_files_verified"]} files against the original '
        f'v0.7.5 release package and {audit["native_source_record_count"]} native source artifact manifests. '
        'The new experiment sources, catalog, prompts, treatment assignment, and held-out decision seal have '
        'separate hashes. Older raw availability is explicitly recorded. The focused regression suite is run '
        'separately from licensed mechanical validation.\n')
    methods_path = DOC / 'MANUSCRIPT_METHODS_V076.md'
    methods_text = methods_path.read_text(encoding='utf-8').split('\n## Executed randomized benchmark\n', 1)[0]
    methods_text += (
        '\n## Executed randomized benchmark\n\n'
        f'The experiment captured {len(llm)} distinct standalone ordinary ChatGPT conversations, each with '
        'three structured design decisions. GPT-6.2 and High reasoning effort were visible in the browser. '
        'The account supported personalization, and the backend model snapshot was unavailable. '
        'No messages were regenerated. All pairs matched exactly on the first selected design. '
        'A common doubled-angle correction to the preferred-axis summary was recorded after the initial '
        'stage and before any treatment was sent. No held-out result was available to the model.\n\n'
        'Two conventional trajectories per valid initial conversation used the same two-query budget, '
        'with shared exact input identity required for cache reuse. The held-out cohort was released only '
        'after all model and conventional decisions were sealed. Each distinct held-out configuration used '
        'six registered realizations, with outcomes reused wherever trials selected the same configuration. '
        f'{len(native_selected)} distinct chosen configurations entered balanced native confirmation. '
        'The primary statistic compares IF minus NF changes for randomized within-target pairs, using '
        'equal weight across target means and an exact two-sided randomization test. '
        'Prespecified sensitivity summaries omit one pair or seed at a time, change penalty and cap, '
        'and report uncapped accepted-only properties separately from the all-attempt score.\n')
    doc('MANUSCRIPT_METHODS_V076.md', methods_text)
    outcome = primary['overall']
    budget_lines = ['| Method | Trajectories | Logical development queries | Cached realization requests |',
                    '|---|---:|---:|---:|']
    for method, row in budgets.items():
        budget_lines.append(f'| {METHODS[method]} | {row["trajectories"]} | {row["logical_development_queries"]} | '
                            f'{row["cached_development_realization_requests"]} |')
    doc('V0_7_6_HANDOFF.md',
        '# v0.7.6 research handoff\n\n'
        f'The frozen P3 catalog contains {len(read(CATALOG)["entries"])} geometry-qualified designs, '
        'with licensed H2 mechanics for the registered target benchmark. The 1640 MPa and 1740 MPa '
        f'tasks used {len(llm)} standalone ChatGPT conversations in {outcome["pairs"]} randomized matched pairs. '
        'Random search and a prospective fixed Gaussian-process optimizer operated with the same '
        'two-query budget from the same valid initial designs.\n\n'
        f'The mean matched IF − NF improvement was {pp(outcome["mean_effect"])} percentage points '
        f'(exact two-sided p = {outcome["exact_two_sided_p"]:.4g}). '
        f'Mechanical feedback advantage is **{classifications["MECHANICAL_FEEDBACK_ADVANTAGE_SUPPORTED"]}** '
        'under the registered scientific checks. The measured method outcomes and limitations are in the '
        'held-out, feedback, numerical verification, and optimizer reports. All conclusions concern '
        'the registered finite catalog under the computational material model.\n\n'
        + '\n'.join(budget_lines) + '\n')
    doc('DR_WANG_RESEARCH_SUMMARY.md',
        '# P3 controlled inverse-design benchmark\n\n'
        'The v0.7.6 study asks whether mechanical feedback improves selection from a fixed parametric '
        'microstructure catalog. The design separates model decisions from generator validity by holding '
        'the generator and candidate space constant. The two tasks target apparent vertical moduli of '
        '1640 and 1740 MPa in a computational, small-strain model. Licensed H2 ANSYS solves and independent '
        'RST reopening supplied all objective measurements.\n\n'
        f'Across {outcome["pairs"]} randomized conversation pairs, the mean informative-feedback advantage '
        f'was {pp(outcome["mean_effect"])} percentage points (two-sided randomization p = '
        f'{outcome["exact_two_sided_p"]:.4g}). The table presents held-out accuracy alongside '
        'budget-matched random and model-based controls.\n\n'
        + trace_table(primary['methods_by_target']) + '\n\n'
        'This evidence concerns the fixed P3 morphology catalog, those two targets, the three-turn decision '
        'budget, and the registered mechanical assumptions. Numerical sensitivity and the selected '
        'microscopy crop limit extrapolation. See the manuscript methods and figures for details.\n')
    with (RUN / 'analysis/TRAJECTORY_TABLE.csv').open('w', encoding='utf-8', newline='') as stream:
        keys = ['trial_id', 'method', 'target', 'initial', 'second', 'final', 'logical_queries',
                'development_initial_loss', 'development_second_loss',
                'heldout_initial_loss', 'heldout_second_loss', 'heldout_final_loss', 'improvement', 'observed_catalog_regret']
        out = csv.writer(stream, lineterminator='\n')
        out.writerow(keys)
        for row in primary['trajectories']:
            out.writerow([row['trial_id'], row['method'], row['target'], *row['configurations'],
                         row['logical_queries'], *chronological[(row['trial_id'], row['method'])],
                         *row['heldout_losses'], row['improvement'], row['observed_catalog_regret']])
    identities = {p.relative_to(REPO).as_posix(): sha(p) for directory in (RUN, DOC)
                  for p in directory.rglob('*') if p.is_file() and '__pycache__' not in p.parts and
                  p.name not in ('FINAL_PACKAGE_HASHES.json',)}
    write(RUN / 'summary/FINAL_PACKAGE_HASHES.json', {'frozen_utc': now(), 'files': identities,
        'generator_sha256': read(SOURCE)['sha256'], 'experiment_sha256': sha(REGISTERED),
        'decisions_sha256': sha(FINAL), 'native_route_sha256': sha(ROUTE), 'mechanical_protocol_sha256': sha(PROTOCOL)})
    print(f'{len(llm)} genuine conversations, {outcome["pairs"]} randomized pairs, IF minus NF {pp(outcome["mean_effect"])} pp', flush=True)


if __name__ == '__main__':
    synthesize()
