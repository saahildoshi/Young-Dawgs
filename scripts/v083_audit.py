"""Recalculate v0.8.3 audit tables from immutable earlier research records."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean, stdev
import subprocess

import numpy as np

from metamaterial_eval.composites.microscopy import SCALES, describe as pilot_describe
from metamaterial_eval.simulation.composite_elastic import structured_mesh
from scripts import v078_structure as hist
from scripts import v079_descriptors as spatial
from scripts.v079_calibration import case_data, geometric_key
from scripts.v079_discovery import csv_write
from scripts.v079_model import predict
from scripts.v079_sources import DRAW, MANIFEST, METHODS
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, read, write
from scripts.v081_baseline import references
from scripts.v081_native import RUN as PRIOR
from scripts.v081_reanalysis import p3_failures
from scripts.v082_audit import catalog_pair_rows
from scripts.v082_benchmark import EXTERNAL_EXPOSED
from scripts.v082_native import RUN as PREVIOUS

OUT = ROOT/'experiments/pipeline_v0.8.3/run_001/audit'
EXCLUDED = 'void.largest_component_fraction'


def revision(path):
    return subprocess.check_output(['git', 'log', '--reverse', '--format=%H %aI', '--',
                                    path.relative_to(ROOT).as_posix()], cwd=ROOT, text=True).splitlines()[0]


def source(path):
    return {'source': path.relative_to(ROOT).as_posix(), 'sha256': sha(path)}


def chronology():
    protocol = campaign(8)/'protocol'
    stages = [
        (protocol/'STRUCTURAL_FROZEN.json', 'frozen_utc', 'Inclusive endpoint freezes all ten terms.'),
        (protocol/'STRICT_WITHHELD_ENDPOINT_ADDENDUM.json', 'registered_utc',
         'Guard exposure excludes one term before any held-out geometry or comparative scoring.'),
        (protocol/'FINAL_REPRESENTATIONS_FROZEN.json', 'frozen_utc', 'Final representations sealed.'),
        (protocol/'ANALYSIS_RULES_FROZEN.json', 'registered_utc', 'Strict nine-term primary and inclusive sensitivity.'),
        (campaign(8)/'generalization_analysis/STRUCTURAL_ANALYSIS.json', None, 'Held-out structural outcomes.'),
        (DRAW, 'registered_utc', 'Eligible source selection fixed before prospective fields were opened.'),
        (METHODS, 'frozen_utc', 'v0.7.9 distinct five-feature holdout and methods frozen.'),
        (MANIFEST, 'opened_utc', 'Previously unused prospective archive group opened.'),
        (PREVIOUS/'differentiable/METHOD_FROZEN.json', None, 'MCRpy-specific overlap-removal set retained separately.'),
    ]
    records = [{'record': path.name, 'utc': read(path).get(key), 'initial_git_record': revision(path),
                'meaning': note, **source(path)} for path, key, note in stages]
    assert records[0]['utc'] < records[1]['utc'] < records[2]['utc'] < records[3]['utc']
    assert records[5]['utc'] < records[6]['utc'] < records[7]['utc']
    prompts = sorted((campaign(8)/'llm_adaptation').glob('*/PROMPT_1.txt'))
    exposure = []
    for path in prompts:
        content = path.read_text(encoding='utf-8')
        feedback = path.with_name('PROMPT_2.txt')
        feedback_text = feedback.read_text(encoding='utf-8')
        assert 'areas.max() > 0.80 * target_void' in content
        assert EXCLUDED not in content and EXCLUDED not in feedback_text
        exposure.append({'trajectory': path.parent.name, 'component_cap': .8,
                         'direct_reference_descriptor_key': False, **source(path),
                         'revision_prompt_sha256': sha(feedback)})
    assert len(exposure) == 8
    historical = read(stages[4][0])
    terms = hist.WITHHELD_SCALES
    assert len(terms) == 10 and read(stages[1][0])['strict_primary_excludes'] == [EXCLUDED]
    write(OUT/'STRICT_ENDPOINT_CHRONOLOGY.json', {
        'timeline': records, 'starting_prompt_exposure': exposure,
        'heldout_first_git_record': revision(next((campaign(8)/'heldout_geometry').rglob('seed_10200.json'))),
        'strict': {k: v for k, v in terms.items() if k != EXCLUDED}, 'inclusive': terms,
        'B_minus_C_strict': historical['paired_effects']['B_minus_C'],
        'B_minus_C_inclusive': historical['sensitivity']['all_original_descriptors']['B_minus_C']})


def targets():
    groups = {
        'historical_visible': hist.VISIBLE_SCALES, 'historical_inclusive': hist.WITHHELD_SCALES,
        'historical_strict': {k: v for k, v in hist.WITHHELD_SCALES.items() if k != EXCLUDED},
        'enhanced_spatial': spatial.ENHANCED_SCALES, 'mechanically_motivated': spatial.MECHANICAL_SCALES,
        'prospective_holdout': spatial.WITHHELD_SCALES,
        'MCRpy_nonoverlap_F1': {k: v for k, v in hist.WITHHELD_SCALES.items()
                              if k not in (*EXTERNAL_EXPOSED, EXCLUDED)},
        'MCRpy_nonoverlap_P3': {k: SCALES['P3'][k] for k in ('nearest_neighbor_mean_px',
                                                             'nearest_neighbor_cv', 'matrix_lcc')},
    }
    csv_write(OUT/'DESCRIPTOR_GROUP_MEMBERSHIP.csv', [
        {'group': group, 'key': key, 'scale': scale}
        for group, terms in groups.items() for key, scale in terms.items()])
    study_fields = references()
    study_fields.update({key: hist.reference_labels(row) for key, row in read(MANIFEST)['fields'].items()})
    target_rows, gate_rows = [], []
    for field, labels in study_fields.items():
        counts = np.bincount(labels.ravel(), minlength=3)
        for phase, rule in hist.field_bounds(labels).items():
            i = {'fiber': 1, 'void': 2}[phase]
            if field == 'P3' and i == 2:
                continue
            native = 5 if field == 'P3' else i
            gate_rows.append({'field': field, 'role': phase, 'native_label': native,
                              'phase_count': int(counts[i]), 'native_count_0_or_1': int(counts[0]),
                              'reference_extent_px': hist.hard_geometry(labels)[f'{phase}.bbox_max'],
                              'reference_noise_fraction': hist.hard_geometry(labels)[f'{phase}.noise_fraction'],
                              **rule})
        if field == 'P3':
            terms = groups['MCRpy_nonoverlap_P3']
            values = pilot_describe(np.where(labels == 1, 5, 1).astype(np.uint8), 'P3')
            target_rows.extend({'field': field, 'group': 'MCRpy_nonoverlap_P3', 'key': k,
                                'scale': scale, 'target': values[k]} for k, scale in terms.items())
            continue
        actual = hist.visible(labels) | hist.withheld(labels) | spatial.describe(labels, include_withheld=True)
        for group, scales in groups.items():
            if group.endswith('P3'):
                continue
            target_rows.extend({'field': field, 'group': group, 'key': name, 'scale': scale,
                                'target': actual[name]} for name, scale in scales.items())
    csv_write(OUT/'REFERENCE_TARGETS_AND_SCALES.csv', target_rows)
    csv_write(OUT/'FIELD_GATE_CONSTANTS.csv', gate_rows)
    baseline = read(PRIOR/'protocol/REGISTRATION.json')['baseline']
    projection = ROOT/'scripts/v082_projection.py'
    write(OUT/'COMPARATOR_SPECIFICATIONS.json', {
        'discrete': baseline | {'phase_channels': {'P3_native': [1, 5], 'F1_native': [0, 1, 2]},
                              'target': 'Full reference at lags s*h on its 256 grid, with s=4,2,1; no downsampled raster',
                              'normalization': 'side*(side-lag) pairs, both axes. Mean over all registered channels and 10 axis-lag entries.',
                              'weight': 'inverse max(quota_fraction, .02)^2',
                              'annealer_multiplier': 'side^2/128'},
        'projection': source(projection) | {'cost': 'raw score[p]-raw score[q]',
                     'order': ['cost', 'row-major pixel index', 'donor phase', 'receiver phase'],
                     'scope': 'Direct from initial argmax surplus pixels to initially deficit phases. Optimum for two phases only.'}})


def exact_tail(values, tolerance):
    observed = abs(sum(values))
    return sum(abs(sum(x*s for x, s in zip(values, signs, strict=True))) >= observed - tolerance
               for signs in product((-1, 1), repeat=len(values))) / (2 ** len(values))


def statistics():
    counts, decomposition, p3 = p3_failures()
    pairs = p3 + catalog_pair_rows()
    csv_write(OUT/'MATCHED_PAIR_EFFECTS.csv', pairs)
    csv_write(OUT/'CAP_DECOMPOSITION.csv', decomposition)
    csv_write(OUT/'CONDITIONAL_AND_ASSIGNED_MEANS.csv', [
        r | {'assigned_observed_mean': r['uncapped_complete_mean']*r['complete']/r['total']} for r in counts])
    lever = []
    for cap in (.05, .10, .20):
        selected = [r for r in p3 if r['cap'] == cap and r['scope'] == 'main']
        effects = [r['paired_improvement'] for r in selected]
        six = next(r for r in selected if r['pair'] == 'PAIR_06')
        other = [r['paired_improvement'] for r in selected if r['pair'] != 'PAIR_06']
        observed = next(r for r in decomposition if r['cap'] == cap and r['scope'] == 'main')
        lever.append({'cap': cap, 'all_pairs_mean': mean(effects), 'all_pairs_tail': exact_tail(effects, 1e-15),
                      'PAIR_06_diff': six['paired_improvement'], 'PAIR_06_per_pair_weight': six['paired_improvement']/6,
                      'pairs_01_to_05_mean': mean(other), 'pairs_01_to_05_tail_descriptive': exact_tail(other, 1e-15),
                      'pairs_01_to_05_positive': sum(x > 0 for x in other),
                      'four_response_seed_count': observed['paired_complete_seed_slots'],
                      'four_response_seed_contrast': observed['paired_complete_IF_improvement'] -
                      observed['paired_complete_NF_improvement']})
    a = read(campaign(5)/'assignment/MATCHED_ASSIGNMENT_FROZEN.json')['pairs']
    b = read(campaign(5)/'assignment/PRETREATMENT_FROZEN.json')
    pretreatment = {r['trial_id']: r for r in b}
    checks = [{k: p[k] for k in ('pair_id', 'IF', 'NF')} |
              {f'{arm}_initial_{key}': pretreatment[p[arm]][key]
               for arm in ('IF', 'NF') for key in ('feasible', 'feasibility_rate')} for p in a]
    assert [r['pair_id'] for r in checks if r['NF_initial_feasibility_rate'] == 0] == ['PAIR_06']
    models = read(campaign(9)/'grouped_model_validation/GROUPED_MODEL_RESULTS.json')
    fold = [r['mean_joint_MAE'] for r in models['scores'] if r['endpoint'] == 'relative'
            and r['model'] == 'M2' and not r['omit_F1_EXT_02']]
    assert len(fold) == 4
    write(OUT/'STATISTICAL_INTERPRETATION.json', {
        'p3_code_revision': lever, 'pretreatment_assignment_overlay': checks,
        'M2_folds': fold, 'M2_group_equal_MAE_pp': 100 * mean(fold),
        'tie_examples': {'six_aligned': exact_tail([100, 90, 80, 70, 60, 1], 1e-12),
                         'six_with_mixed_signs': exact_tail([100, 90, 80, 70, 60, -1], 1e-12),
                         'five_exact_ties': exact_tail([.0022711001, 0, 0, 0, 0, 0], 1e-12)}})


def mechanism():
    raw = read(PRIOR/'multiseed_mechanism/NATIVE_RESULTS.json')['observations']
    reference_records = {r['field']: r for r in
                         read(campaign(8)/'generalization_analysis/COMPARATIVE_ANALYSIS.json')['reference_mechanics']}
    generation = read(campaign(9)/'mechanism_ablations/ABLATION_PLAN_FROZEN.json')
    adapter = next(p for p in generation['sources'] if p.endswith('/F1_composition_conditioned.py'))
    hybrid = 'scripts/v079_hybrid.py'
    fields = sorted(set(r['field'] for r in raw))
    output, stats, arm_stats = [], [], []
    for field in fields:
        subset = [r for r in raw if r['field'] == field and r['mesh'] == 'H2']
        if not subset:
            subset = [r for r in raw if r['field'] == field and r['mesh'] == 2]
        offset = []
        for seed in sorted(set(r['seed'] for r in subset)):
            n, a = sorted((r for r in subset if r['seed'] == seed), key=lambda r: r['arm'])
            assert n['arm'] == 'ORIGINAL' and a['arm'] == 'RANKED_VOID' and n['complete'] and a['complete']
            gain = n['joint_error'] - a['joint_error']
            capped = [r['loss_by_cap']['0.1'] for r in (n, a)]
            assert np.isclose(gain, capped[0]-capped[1], atol=1e-14)
            offset.append(gain)
            ref = reference_records[field]
            output.append({'field': field, 'seed': seed, 'gain': gain, 'mesh': 2,
                           'neutral_capped_joint_error': capped[0], 'ranked_capped_joint_error': capped[1],
                           'strict_gain': n['strict_loss']-a['strict_loss'],
                           'reference_X_record': ref['X_record'], 'reference_Y_record': ref['Y_record'],
                           'parent_generator_source': adapter, 'parent_generator_sha256': generation['sources'][adapter],
                           'branch_implementation': hybrid, 'branch_implementation_sha256': generation['sources'][hybrid]} |
                          {f'{kind}_{k}': r[k] for r, kind in ((n, 'neutral'), (a, 'ranked'))
                           for k in ('array', 'sha256', 'reference_Ex_MPa', 'reference_Ey_MPa', 'Ex_MPa',
                                     'Ey_MPa', 'X_error', 'Y_error', 'joint_error', 'strict_loss', 'joint_hit_2',
                                     'eligible', 'complete', 'native_compact', 'direction_status')})
        assert len(offset) == 4
        stats.append({'field': field, 'gain': mean(offset), 'sample_sd': stdev(offset)})
        for arm in ('ORIGINAL', 'RANKED_VOID'):
            records = [r for r in subset if r['arm'] == arm]
            arm_stats.append({'field': field, 'arm': arm, 'mesh': 2, 'n': len(records),
                              **{k: mean(r[k] for r in records)
                                 for k in ('Ex_MPa', 'Ey_MPa', 'joint_error', 'strict_loss')},
                              'capped_error_10pct': mean(r['loss_by_cap']['0.1'] for r in records)})
    csv_write(OUT/'WHOLE_GENERATOR_PER_SEED.csv', output)
    csv_write(OUT/'WHOLE_GENERATOR_ARM_MEANS.csv', arm_stats)
    pairs = read(PREVIOUS/'fixed_fiber/PAIR_GEOMETRY.json')
    gated = read(PRIOR/'fixed_fiber_counterfactuals/TOPOLOGY_GATED.json')['observations']
    native = read(PREVIOUS/'fixed_fiber/NATIVE_RESULTS.json')['observations']
    ledger = []
    for r in gated:
        matched = [k for k in native if (k['field'], k['seed']) == (r['field'], r['seed'])]
        by_arm = {k['arm']: k for k in matched}
        if by_arm:
            assert r['eligible'] and by_arm['FIXED_NEUTRAL']['fiber_sha256'] == r['anchor_sha256']
            n, a = (by_arm[k] for k in ('FIXED_NEUTRAL', 'FIXED_RANKED_GATED'))
            gain = n['joint_error'] - a['joint_error']
        else:
            gain = None
        ledger.append(r | {'native_pair_complete': len(matched) == 2, 'gain': gain,
                          'neutral_joint_error': by_arm.get('FIXED_NEUTRAL', {}).get('joint_error'),
                          'ranked_joint_error': by_arm.get('FIXED_RANKED_GATED', {}).get('joint_error')})
    assert len(ledger) == 8 and sum(r['eligible'] for r in ledger) == len(pairs['pairs']) == 3
    csv_write(OUT/'FIXED_FIBER_PAIR_LEDGER.csv', ledger)
    independent = read(PRIOR/'rng_stream_controls/GEOMETRY.json')['observations']
    csv_write(OUT/'INDEPENDENT_STREAM_BRANCH_OUTCOMES.csv', independent)
    csv_write(OUT/'HISTORICAL_MCRPY_NATIVE_DESIGNATIONS.csv',
              read(PREVIOUS/'differentiable_mechanics/NATIVE_COHORT.json')['observations'])
    write(OUT/'MECHANISM_AGGREGATES.json', {'whole_generator': stats,
          'fixed_fiber_gain': mean(r['gain'] for r in ledger if r['gain'] is not None),
          'fixed_fiber_sample_sd': stdev(r['gain'] for r in ledger if r['gain'] is not None),
          'independent_counts': [{'field': f, 'arm': a, 'assigned': len(rows),
                                  'generated': sum(bool(r.get('array')) for r in rows),
                                  'eligible': sum(r['eligible'] for r in rows)}
                                 for f in fields for a in sorted({r['arm'] for r in independent})
                                 if (rows := [r for r in independent if r['field'] == f and r['arm'] == a])]})


def fallback_features(model, differences):
    return [(key, val, fill, lo, hi, None if lo - 1e-10 <= x <= hi + 1e-10 else 'below' if x < lo else 'above')
            for key, fill, lo, hi in zip(model['features'], model['impute'], model['range_lo'], model['range_hi'], strict=True)
            for val in [differences[key]] for x in [val if val is not None else fill]]


def prospective():
    base = campaign(9)
    selected = read(base/'calibration_methods/confirmation/SELECTIONS_FROZEN.json')
    obs = read(base/'calibration_methods/confirmation/DEVELOPMENT_OBSERVATIONS.json')
    model = read(base/'grouped_model_validation/GROUPED_MODEL_RESULTS.json')['all_discovery_model']
    pools = read(METHODS)['candidate_pools']
    csv_write(OUT/'PROSPECTIVE_CANDIDATE_POOL.csv', [
        {'representation': rep, 'slot': i, 'primary': i < 16, **r['base'], **r['flags'], 'id': r['id']}
        for rep, candidates in pools.items() for i, r in enumerate(candidates)])
    annotated, causes, support = [], [], []
    for field, inputs in read(MANIFEST)['fields'].items():
        data, _ = case_data(inputs)
        ref = data['target'] | data['features']
        rows = [r for r in obs if r['field'] == field]
        for rep, candidates in selected['candidate_summaries'][field].items():
            best = min(r['O0'] for r in candidates if r['eligible'])
            winner = selected['selections'][field][rep+'_O2']['candidate']
            for c in candidates:
                shortlist = c['eligible'] and c['O0'] <= best + .15
                geometry_id = geometric_key({'base': c['base'], 'flags': c['flags']})
                cohort = [r for r in rows if r['method'] == geometry_id]
                assert len(cohort) == 4
                n_fallback = 0
                for r in cohort:
                    if not r['eligible']:
                        continue
                    actual = r['visible'] | r['geometry_features']
                    delta = {k: (0. if k.endswith('_fraction') else
                             actual[k] - ref[k] if actual[k] is not None and ref[k] is not None else None)
                             for k in model['features']}
                    flags = fallback_features(model, delta)
                    found = [flag for flag in flags if flag[-1] is not None]
                    _, outside = predict(model, delta)
                    assert [flag[0] for flag in found] == outside == r['outside_discovery']
                    n_fallback += bool(outside)
                    support.append({'field': field, 'representation': rep, 'candidate': c['candidate'],
                                    'seed': r['seed'], 'fallback': bool(outside), 'shortlisted': shortlist,
                                    'eligible_candidate': c['eligible'], 'winner': c['candidate'] == winner})
                    for key, val, fill, lo, hi, side in found:
                        causes.append(support[-1] | {'feature': key, 'relative_delta': val, 'impute': fill,
                                                     'low': lo, 'high': hi, 'side': side})
                assert n_fallback == c['outside_discovery_slots']
                annotated.append(c | {'field': field, 'representation': rep, 'O0_eligible_best': best,
                                     'O2_in_shortlist': shortlist, 'O2_selected': c['candidate'] == winner})
            shortlist_rows = [r for r in annotated if r['field'] == field and r['representation'] == rep and r['O2_in_shortlist']]
            assert min(shortlist_rows, key=lambda r: (r['O2'], r['candidate']))['candidate'] == winner
    csv_write(OUT/'PROSPECTIVE_SHORTLIST.csv', annotated)
    csv_write(OUT/'PROSPECTIVE_SLOT_SUPPORT.csv', support)
    csv_write(OUT/'PROSPECTIVE_FALLBACK_FEATURES.csv', causes)
    final = read(base/'generated_mechanics/RESULTS.json')['outcomes']
    assert len(final) == 15 and len({r['key'] for r in final}) == 6
    csv_write(OUT/'PROSPECTIVE_FINAL_LOGICAL_SLOTS.csv', final)
    write(OUT/'PROSPECTIVE_FALLBACK_SUMMARY.json', {
        'all_eligible_slot_causes': dict(Counter(r['field']+' '+r['representation']+' '+r['feature']
                                               for r in causes if r['eligible_candidate'])),
        'selected_slot_causes': [r for r in causes if r['winner']],
        'source_draw': source(DRAW), 'method_freeze': source(METHODS), 'field_manifest': source(MANIFEST)})


def early_native():
    arrays = {}
    for b in (campaign(0), campaign(1), campaign(2), campaign(3)):
        for path in sorted(b.rglob('*.npy')):
            value = np.load(path, allow_pickle=False)
            if value.ndim == 2 and value.dtype == np.uint8:
                arrays.setdefault(sha256(value.tobytes()).hexdigest(), (path, value))
    controls = {}
    for name in ('M0_matrix', 'M1_parallel', 'M1_series'):
        value = np.ones((32, 32), dtype=np.uint8)
        if name == 'M1_parallel':
            value[:, 16:] = 5
        if name == 'M1_series':
            value[:16, :] = 5
        controls[sha256(value.tobytes()).hexdigest()] = name, value
    rows = []
    meshes = {}
    mesh_source = ROOT/'metamaterial_eval/simulation/composite_elastic.py'
    for version in (1, 2, 3):
        root = campaign(version)
        for file in sorted((root/'native_result_manifests').glob('*/MODEL.json')):
            m = read(file)
            if m.get('kind') != 'LICENSED_SOURCE_SOLVE':
                continue
            if 'source_labels_sha256' not in m:
                continue
            package = file.parent
            manifest = root/'specimen_manifests'/f"{m['specimen_id']}.json"
            specimen = read(manifest) if manifest.is_file() else {}
            artifacts = read(package/'NATIVE_ARTIFACTS.json') if (package/'NATIVE_ARTIFACTS.json').exists() else {}
            identity = m['source_labels_sha256']
            known = arrays.get(identity) or controls.get(identity)
            path, value = known or (None, None)
            if specimen.get('source_array_path'):
                preferred = ROOT/specimen['source_array_path']
                if preferred.is_file() and sha256(np.load(preferred, allow_pickle=False).tobytes()).hexdigest() == identity:
                    path = preferred
            step = m['mesh_level']
            mesh_key = identity, step
            if known and mesh_key not in meshes:
                meshes[mesh_key] = structured_mesh(value, step)['mesh_id']
            exact_mesh = meshes.get(mesh_key) == m['mesh_id']
            deck = package/'input.inp'
            exact_deck = deck.exists() and sha(deck) == m['input_sha256']
            mesh, result = [artifacts.get(k, {}) for k in ('mesh.inp', 'elastic.rst')]
            original_mesh = bool(mesh.get('path') and Path(mesh['path']).is_file())
            original_result = bool(result.get('path') and Path(result['path']).is_file())
            original_mesh = original_mesh and sha(Path(mesh['path'])) == mesh['sha256']
            original_result = original_result and sha(Path(result['path'])) == result['sha256']
            rows.append({
                'version': f'v0.7.{version}', 'case': package.name, 'specimen': m['specimen_id'],
                'seed': specimen.get('seed'), 'mesh_level': step, 'mesh_id': m['mesh_id'],
                'source_array': path.relative_to(ROOT).as_posix() if isinstance(path, Path) else path,
                'source_label_hash': identity, 'source_array_kind': 'archived' if isinstance(path, Path)
                else 'analytical regeneration' if path else 'unresolved',
                'parameters_or_manifest': manifest.relative_to(ROOT).as_posix() if manifest.is_file() else None,
                'generator_fingerprint': specimen.get('generator_script_sha256'),
                'recreated_grid_fingerprint_matches': exact_mesh, 'mesh_source': source(mesh_source),
                'original_mesh_input_authenticated': original_mesh, 'input_mesh_sha256': m['mesh_input_sha256'],
                'APDL_source': deck.relative_to(ROOT).as_posix(), 'APDL_hash_matches': exact_deck,
                'properties': m['properties'], 'recorded_boundary': specimen.get('boundary_condition_id'),
                'compact_curve': (package/'curve.csv').exists(),
                'native_result_authenticated': original_result, 'native_result_sha256': result.get('sha256'),
                'independently_reexecuted_in_v083': False,
                'input_class': ('COMPLETE_ORIGINAL_INPUTS' if exact_deck and original_mesh and isinstance(path, Path)
                                else 'SUFFICIENT_FOR_MESH_REGENERATION' if exact_deck and exact_mesh
                                else 'PARTIAL_INPUTS' if deck.exists() else 'REQUIRED_INPUT_MISSING'),
            })
    csv_write(OUT/'EARLY_NATIVE_INPUTS.csv', rows)
    write(OUT/'EARLY_NATIVE_INPUT_SUMMARY.json', {
        'counts': dict(Counter(r['version'] + ' ' + r['input_class'] for r in rows)),
        'original_result_files_authenticated': sum(r['native_result_authenticated'] for r in rows),
        'source_solve_manifests_audited': len(rows),
        'mesh_identity_basis': 'Compare regenerated coordinate, element and phase content fingerprint; no licensed run.'})



def main():
    chronology()
    targets()
    statistics()
    mechanism()
    prospective()
    early_native()


if __name__ == '__main__':
    main()
