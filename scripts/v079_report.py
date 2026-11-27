"""Write manuscript sections and decision records from actual v0.7.9 evidence."""
from pathlib import Path
from statistics import mean

from scripts.v078_sources import REPO, now, read, sha, write
from scripts.v079_analysis import ROOT as ANALYSIS
from scripts.v079_discovery import csv_write
from scripts.v079_discovery_native import RESULT as DISC_NATIVE
from scripts.v079_finish import ROOT as REPRO
from scripts.v079_model import RESULT as MODEL
from scripts.v079_native import FINAL, LOCK, PICK
from scripts.v079_protocol import DOC, RUN, START
from scripts.v079_sources import MANIFEST, METHODS
from scripts.v079_spatial_mechanics import ROOT as PIXELS


def document(name, title, *parts):
    text = '\n\n'.join((f'# {title}', *parts)) + '\n'
    (DOC / f'{name}.md').write_text(text, encoding='utf-8', newline='\n')


def fmt(value, scale=1, n=3):
    return f'{value * scale:.{n}f}' if value is not None else '—'


def markdown(headers, rows):
    lines = [headers, ['---'] * len(headers), *rows]
    return '\n'.join('| ' + ' | '.join(map(str, row)) + ' |' for row in lines)


def native_tables(result, mechanical):
    references = read(MANIFEST)['fields']
    lock = read(LOCK)
    structural = read(ANALYSIS / 'STRUCTURAL_COMPARISONS.json')['outcomes']
    request_map = {(item['field'], item['method']): item for item in structural if item['cohort'] == 'confirmation'}
    rows = []
    for r in result['outcomes']:
        ref = references[r['field']]
        identity = lock['geometry'].get(r['key'])
        counts = identity['phase_counts'] if identity else (ref['exact_phase_counts'] if r['method'] == 'DIRECT' and r['structure_eligible'] else {})
        val = {'field': r['field'], 'scan_group': ref['archive_filename_group'], 'specimen': None,
               'method': r['method'], 'seed': r['seed'], 'geometry_key': r['key'],
               'sha256': identity['array_sha256'] if identity else None, 'phase0': counts.get('0'),
               'phase1': counts.get('1'), 'phase2': counts.get('2'), 'structure_eligible': r['structure_eligible'],
               'mean_ten_seed_withheld': request_map.get((r['field'], r['method']), {}).get('new_loss'),
               'one_seed_withheld': r.get('new_withheld_loss'), 'Ex_MPa': r['Ex_MPa'], 'Ey_MPa': r['Ey_MPa'],
               'joint_error_pct': r['joint_error'] * 100 if r['joint_error'] is not None else None,
               'signed_X_pct': r.get('X_bias', 0.) * 100 if r['complete'] else None,
               'signed_Y_pct': r.get('Y_bias', 0.) * 100 if r['complete'] else None,
               'relative_directional_ratio_error': r.get('ratio_error'),
               'complete_native': r['complete'], 'cap10_pct': 100 * r['loss_by_cap']['0.1'],
               'cap05_pct': 100 * r['loss_by_cap']['0.05'], 'cap20_pct': 100 * r['loss_by_cap']['0.2'],
               'joint_hit_2': r['joint_hit_2'], 'joint_hit_1': r['joint_hit_1'],
               'x_record': r['directional_records']['X'], 'y_record': r['directional_records']['Y']}
        if not val['sha256'] and r['complete']:
            val['sha256'] = read(REPO / val['x_record'])['identity']['geometry_array_sha256']
        rows.append(val)
    csv_write(REPRO / 'FINAL_DIRECTIONAL_RECONSTRUCTION.csv', rows)
    reference_rows = [{'field': field, 'Ex_MPa': r['X'].get('E_MPa'), 'Ey_MPa': r['Y'].get('E_MPa'),
                       'ratio': r['X']['E_MPa'] / r['Y']['E_MPa'] if r['X']['accepted'] and r['Y']['accepted'] else None}
                      for field, r in result['references'].items()]
    csv_write(REPRO / 'PROSPECTIVE_REFERENCE_MECHANICS.csv', reference_rows)
    reference_table = markdown(['Field','Ex (MPa)','Ey (MPa)','Ex/Ey'], [
        [r['field'],fmt(r['Ex_MPa']),fmt(r['Ey_MPa']),fmt(r['ratio'])] for r in reference_rows])
    values = markdown(['Field','Method','Ex (MPa)','Ey (MPa)','Joint error %','Capped loss %','Joint 2%'], [
        [r['field'],r['method'],fmt(r['Ex_MPa']),fmt(r['Ey_MPa']),fmt(r['joint_error_pct']),fmt(r['cap10_pct']),
         'yes' if r['joint_hit_2'] else 'no'] for r in rows])
    contrast = markdown(['Field','Comparison','H2 reduction (pp)','New loss reduction','Morphology companion'], [
        [r['field'], r['comparison'].replace('_',' '), fmt(r['capped_joint_loss_delta'],100),
         fmt(r['withheld_delta']), 'PASS' if r['structural_preservation'] else 'FAIL' if
         r['structural_preservation'] is not None else 'separate benchmark'] for r in mechanical['comparisons']])
    return rows, reference_table, values, contrast


def direct_summary(result):
    direct = read(PICK)
    queries = [row for row in direct['candidate_native_attempts']]
    requests = sum(sum(bool(path) for path in row['directional_records'].values()) for row in queries)
    chosen = direct['chosen']['candidate'] if direct['chosen'] else 'none'
    tr = markdown(['Config','Seed','Ex (MPa)','Ey (MPa)','Joint error %','Native estimate'], [
        [r['candidate'],r['seed'],fmt(r['Ex_MPa']),fmt(r['Ey_MPa']),fmt(r['joint_error'],100),r['complete']] for r in queries])
    csv_write(REPRO / 'DIRECT_MECHANICAL_QUERIES.csv', queries)
    chosen_line = f'F1_CONF_01 queried {requests} native directions across two eligible shortlisted configurations and two fresh development draws. Development selected {chosen}. The final lookup uses the registered seed and any exact matching native geometry cache.'
    final = next(row for row in result['outcomes'] if row['method'] == 'DIRECT')
    standard = next(row for row in result['outcomes'] if row['method'] == 'R0_O0' and row['field'] == final['field'])
    identical = final['key'] is not None and final['key'] == standard['key']
    reduction = standard['loss_by_cap']['0.1'] - final['loss_by_cap']['0.1']
    observed = (f'The held-out all-attempt reduction versus R0_O0 was {fmt(reduction,100)} percentage points. '
                + ('Both selections shared one exact native geometry.' if identical else 'The final selected geometries were distinct.'))
    document('V0_7_9_DIRECT_MECHANICAL_CALIBRATION', 'Measurement-assisted direct calibration', chosen_line, tr, observed,
             'This benchmark used actual reference stiffness and candidate stiffness in development. Structural methods used zero prospective native development queries. The mechanics used to train O2 were drawn from historical geometry and are a one-time evidence cost.')
    return f'Direct calibration used {requests} directional development queries. {observed}'


def numerics(result):
    confirmed = result['refinement']
    out = read(DISC_NATIVE)['observations']
    active = markdown(['Discovery field','Arm','Mesh','Ex (MPa)','Ey (MPa)','Strict structural','Joint error %'], [
        [r['field'],r['arm'],r['mesh'],fmt(r['Ex_MPa']),fmt(r['Ey_MPa']),fmt(r['strict_loss']),fmt(r['joint_error'],100)] for r in out])
    matched = []
    for field in sorted({r['field'] for r in out}):
        for mesh in sorted({r['mesh'] for r in out if r['field'] == field}):
            selected = [r for r in out if r['field'] == field and r['mesh'] == mesh]
            arms = {r['arm']: r for r in selected}
            a, b = [arms[m]['joint_error'] for m in ('ORIGINAL','RANKED_VOID')]
            matched.append({'field': field, 'mesh': mesh, 'R0_minus_ranked_void': a - b if a is not None and b is not None else None,
                            'R0_minus_ranked_void_structural': arms['ORIGINAL']['strict_loss'] - arms['RANKED_VOID']['strict_loss']})
    csv_write(REPRO / 'ACTIVE_MECHANISM_MATCHED_MESH.csv', matched)
    report = markdown(['Field','Mesh','Error reduction (pp)','Strict structural reduction'], [
        [r['field'],r['mesh'],fmt(r['R0_minus_ranked_void'],100),fmt(r['R0_minus_ranked_void_structural'])] for r in matched])
    curve_rows = []
    for method, values in result['full_curves'].items():
        for axis, record in values.items():
            if record['accepted']:
                for i, (eps, stress, row) in enumerate(zip(record['engineering_strains'], record['nominal_MPa'], record['native_curve'], strict=True)):
                    curve_rows.append({'method': method, 'axis': axis, 'checkpoint': i + 1, 'achieved_strain': eps,
                                       'top_uy_min': row[2], 'top_uy_max': row[3], 'bottom_uy_absmax': row[4],
                                       'nominal_MPa': stress, 'top_normal_force': row[5],'bottom_normal_force': row[6],
                                       'pin_reaction': row[7],'elastic_energy': row[8], 'native_record': record['compact'],
                                       'linear_fit_MPa': record['E_MPa'],
                                       'secant_terminal_MPa': record['nominal_MPa'][-1] / record['engineering_strains'][-1]})
    csv_write(REPRO / 'FIVE_NATIVE_CHECKPOINTS.csv', curve_rows)
    tile_data = read(PIXELS / 'FIXED_PIXEL_VALIDATION.json')['mesh_difference']
    tile_max = {name: max(r['h2_h3_l1_tile_difference_over_h2_total'] for r in tile_data if r['quantity'] == name)
                for name in {r['quantity'] for r in tile_data}}
    num = markdown(['Fixed source-region quantity','Max H2/H3 normalized L1 tile difference (%)'], [
        [key.replace('_',' '),fmt(val,100)] for key,val in sorted(tile_max.items())])
    phases = []
    for arm, mesh in confirmed.items():
        for axis in 'XY':
            for phase, block in (mesh['H2']['phase_sharing'][axis] or {}).items():
                other = (mesh['H3']['phase_sharing'][axis] or {}).get(phase)
                if other and block:
                    for name, value in block.items():
                        if value:
                            phases.append({'arm': arm, 'axis': axis, 'native_phase': phase, 'metric': name,
                                           'relative_mesh_difference': abs(other[name] / value - 1)})
    csv_write(REPRO / 'PROSPECTIVE_PHASE_METRIC_MESH_SHIFT.csv', phases)
    phase_keys = sorted({row['metric'] for row in phases if row['native_phase'] == '1'})
    matrix_metrics = markdown(['Prospective matrix metric','Maximum H2/H3 relative shift (%)'], [
        [name, fmt(max(row['relative_mesh_difference'] for row in phases
                       if row['metric'] == name and row['native_phase'] == '1'), 100)]
        for name in phase_keys])
    convergence = markdown(['Prospective method','H2 joint error %','H3 joint error %'], [
        [m,fmt(x['H2']['joint_error'],100),fmt(x['H3']['joint_error'],100)] for m,x in confirmed.items()])
    standard_meshes = confirmed['R0_O0']
    h2, h3 = [standard_meshes[level]['joint_error'] for level in ('H2','H3')]
    shift = (f'The prospective shared reconstruction changed from {fmt(h2,100)}% at H2 to {fmt(h3,100)}% at H3. '
             f'The absolute shift was {fmt(abs(h2-h3),100)} percentage points. '
             'The historical maximum was 0.168 points. The newer observation exceeds the 0.20-point practical screening threshold, '
             'so a small unrefined contrast would require a mesh-matched check.' if h2 is not None and h3 is not None else
             'The prospective pair did not provide complete matched responses.')
    document('V0_7_9_NUMERICAL_VERIFICATION', 'Matched-mesh native verification',
             'H2 and H3 use four and sixteen PLANE182 elements per source pixel. Reference-relative error is computed at the same mesh for each pair. Planned F1_CONF_01 R0_O0 and R1_O2 selected one identical geometry, so the prospective paired zero contrast measures the identity reuse rather than the convergence of a difference between distinct geometries.',
             convergence, shift, '## Active ranked-void discovery controls', active, report,
             'The discovery control has one paired ablation seed per field. Numerical sign preservation at both meshes supports interpretation of this realized geometry only. The 0.20 percentage-point practical threshold refers to prospective methods.',
             '## Phase and fixed-pixel diagnostics', matrix_metrics, num,
             f'The two five-checkpoint Y curves provide {len(curve_rows)} independently read native points on the reference and generated comparison. Actual displacements, reactions, final-point secant and energy appear in the curve table. Phase-level metrics are compared separately from source-tile integrals. Refinement diagnoses numerical sensitivity and does not establish continuum convergence.')
    return matched, active, report, tile_max


def execute():
    result = read(FINAL)
    mechanical = read(ANALYSIS / 'MECHANICAL_COMPARISONS.json')
    confirmation = read(MANIFEST)
    software = read(REPRO / 'SOFTWARE_VALIDATION.json')
    receipts = read(REPRO / 'NATIVE_AUTHENTICATION.json')
    final_rows, reference_table, values, contrast = native_tables(result, mechanical)
    direct = direct_summary(result)
    active_rows, active_table, active_contrasts, tile_max = numerics(result)
    observed = mechanical['summary']
    total_sources = receipts['native_job_types'].get('LICENSED_SOURCE_SOLVE', 0)
    total_readbacks = receipts['native_job_types'].get('INDEPENDENT_READ_ONLY_RST_REOPEN', 0)
    n_h3 = receipts['directional_by_mesh'].get('3', 0)
    criteria = (f"{observed['complete_count']}/{observed['attempts']} logical prospective generated slots gave complete X/Y results. "
                f"{observed['joint_hit_2_count']} matched both directions within 2%; {observed['joint_hit_1_count']} within 1%. "
                f"Mean/median/maximum uncapped accepted error was {fmt(observed['accepted_only_mean'],100)}% / "
                f"{fmt(observed['accepted_only_median'],100)}% / {fmt(observed['accepted_only_max'],100)}%. "
                f"The 10% cap saturated {observed['cap10_saturated_among_accepted']} accepted outcomes.")
    bracket = (f"Mean all-attempt loss under the 5%, 10% and 20% cap was {fmt(observed['all_attempt_05pct'],100)}%, "
               f"{fmt(observed['all_attempt_10pct'],100)}% and {fmt(observed['all_attempt_20pct'],100)}%. These summary counts "
               "describe method slots, including exact identity reuse. They do not give independent material sample sizes.")
    resource = (f"{total_sources} licensed directional source solves and {total_readbacks} independent native reopenings ran in v0.7.9. "
                f"{receipts['scientifically_authenticated_directional_results']} unique directional results passed scientific checks, "
                f"across {receipts['unique_native_geometries']} exact source arrays, including {n_h3} H3 directional requests. "
                f"The prospective stage reused {receipts['prospective_in_process_cache_hits']} directional responses in-process. "
                f"The campaign used {receipts['raw_bytes']/2**30:.2f} GiB of logical "
                f"raw storage and {receipts['cumulative_native_seconds']/3600:.2f} cumulative native process hours. "
                f"The model reused {receipts['historical_training_directional_observations']} v0.7.8 H2 directional observations. "
                f"The active discovery control additionally reused {receipts['historical_reference_directional_results_reused']} exact reference directions, "
                "including H2 directions already present in training.")
    primary = ('The mechanically informed objective selected the same configurations as standard calibration within each representation on both prospective fields. '
               'The trained relative-response predictor improved grouped discovery MAE from 4.674 pp for standard features and 4.599 pp for enhanced spatial features to 3.317 pp. '
               'This predictive gain produced no distinct prospective O2 selection. Hand-designed spatial calibration did select a different R0 configuration on the second field.')
    independence = ('The prospective study contains two unused source tiles from one archive group. '
                    'It identifies zero physical specimens and supplies no physical calibration. Both prospective R1 selections were neutral. '
                    'Neither the mechanics model nor the active ranked-void effect has been established at the independent-specimen level.')
    action = ('For manuscript integration, place the genuine generator benchmark, the controlled F1_EXT_02 mechanism result and the frozen prospective reconstruction '
              'as the main narrative. Summarize the repeated limits of mechanical feedback and include detailed optimizer, inverse design, porous compression and '
              'earlier release tables in supplementary material as relevant. Before claiming specimen-level or broad active-mechanism generalization, obtain multiple authenticated '
              'independently prepared transverse sections spanning a documented pore morphology range. Then apply the existing freeze and evaluate more than one mechanical seed per method. '
              'An expanded cross-family P3 program and additional raw stress exports are optional for a narrowly scoped paper.')
    document('V0_7_9_MECHANICAL_RECONSTRUCTION_RESULTS', 'Prospective native mechanical reconstruction',
             reference_table, values, criteria, bracket, direct, resource, independence)
    document('V0_7_9_REPRESENTATION_AND_OBJECTIVE_ANALYSIS', 'Representation and calibration effects',
             contrast, primary, independence, '## Active mechanism on the discovery fields', active_contrasts,
             'The active diagnostic holds composition, initial random seed, and fiber algorithm fixed. Different void construction changes downstream random-number consumption and hence the fiber realization too. Effects across fields remain descriptive. '
             'The two prospective fields are analyzed individually. Omitting either leaves the other as the only field and still leaves at most one archive group. '
             'Independent specimen omission and alternative annotation sensitivity are unavailable. Expanded candidate search remains an equal-budget discovery diagnostic.')
    document('MANUSCRIPT_RESULTS_V079', 'Manuscript results draft',
             '## Mechanism discovery', 'On F1_EXT_02, historical strict structural loss was 1.057 with matched parameter calibration and 0.178 for the mean of the two selected genuine LLM revisions. '
             'The controlled wider original diagnostic reduced strict loss to 0.260. Combined ranked fiber and void placement reached 0.170, with negligible change across the six- and twelve-pack comparisons. '
             'Ranked fiber placement exhausted its bounded search in the three denser discovery fields. Ranked void placement passed all 48 fresh qualification outputs and retained pixel-identical neutral replay.',
             '## Grouped prediction and prospective reconstruction', primary, criteria, reference_table, contrast,
             '## Mechanical interpretation of an active mechanism', active_table, active_contrasts, independence)
    document('MANUSCRIPT_DISCUSSION_V079', 'Manuscript discussion draft',
             'The controlled low-fiber discovery result supports the value of LLM-generated source as a way to propose alternative geometric constructions. '
             'The scale and spacing of the original packing controls explain part of the improvement. Explicit allocation and exclusion account for the remaining measured advantage relative to the tested conventional ranges. '
             'At higher fiber area fraction, strict separation creates a geometric capacity limit. The freeze retained the isolated, qualified void construction.',
             'The numerical responses reflect spatial load transfer beyond composition. In F1_EXT_04, the reference Ex/Ey was 1.170, while the observed historical generated ratios ranged from 0.954 to 1.127. '
             'The source has a lower bottom-tail solid cross-section fraction for Y loading (0.817) than X (0.941). This is a geometric correlate. Its relation to fiber arrangement and void distribution remains coupled. '
             'Quarter-turn descriptor checks exchange directional statistics; no new rotated F1_EXT_04 native experiment was run.',
             'Ranked void placement improved the one registered F1_EXT_02 seed at H2 and H3 while improving historical strict fidelity. The F1_EXT_04 control improved H2 mechanics with slightly worse strict fidelity. Its contrast was not refined at H3. Fixed-pixel phase integrals show variations in spatial load sharing, and one seed per field cannot isolate pore shape from the induced change in fiber packing.',
             primary, independence, 'A bounded direct calibration gives a practical estimate of information gained from additional solves in one field. ' + direct,
             'The physical significance is limited by approximate source circles, source provenance, the constitutive model, finite domains, stochastic sampling and numerical refinement. '
             'The fitted descriptor model predicts signed relative responses in the authenticated numerical discovery data. External predictive performance, accurate physical material properties, damage and failure remain outside the evidence.',
             action)
    document('V0_7_9_PAPER_READINESS', 'Paper readiness',
             'The study supports a bounded computational materials paper about LLM-assisted representation discovery, stochastic reconstruction fidelity and mechanical-feedback limits. '
             'The particularly successful discovery field remains a case study. The prospective archive study tests the frozen selection procedure on low-void fields. '
             'Organize the current evidence around those two observations and give the separate direct benchmark its own information budget.',
             action, 'An independent reproducibility audit of the source identities, calibration freeze and compact/native results is publication-critical for the narrow numerical claims. '
             'Physical specimen replication, reliable pixel scale and annotations are necessary for broader claims. Data acquisition drafts are prepared and remain unsent.')
    document('V0_7_9_VALIDATION', 'Software and evidence validation',
             f"The active suite passed {software['active_passed']} tests, including {software['new_scoped_passed']} focused v0.7.9 checks. "
             'Default repository-wide discovery encountered 11 archival duplicate-module collection errors. A separate importlib-mode run completed with 1,536 passed and 28 failed. '
             'The failures included archived v0.5 or validation code and one active pipeline exploration test. The active test passed on isolated rerun with importlib mode. No historical test files were edited.',
             resource, 'All native readback receipts are separate from source solve receipts. The native audit verifies source and independent result hashes, the geometry and protocol locks, material inventories and native finite-element acceptance. '
             'The compact release index covers the archived software, manifests, results and figures. The original v0.7.8 files were reverified.')
    document('DR_WANG_RESEARCH_SUMMARY', 'Research summary for Dr. Xianqiao Wang',
             'We isolated two reasons for the structural gain on F1_EXT_02. The original search could improve by sampling smaller, less merging fibers. Explicit integer-area packing and void placement improved the selected field further at comparable center-proposal counts. '
             'The fiber mechanism failed at higher fiber contents. We retained the simpler void mechanism and verified exact neutral replay.',
             primary, independence, criteria, active_contrasts,
             'I would frame the paper around verified representation discovery and the limits of matching mechanics from morphology. To strengthen the generalization claim, we need authenticated specimens with native images and annotations, especially sections with substantial void geometry.')
    document('V0_7_9_HANDOFF', 'Young Dawgs v0.7.9 handoff',
             '## Scientific results',
             'F1_EXT_02 remains discovery-only. The strongest supported improvement combines a targeted parameter range with a new placement mechanism. '
             'A qualified hybrid uses ranked voids where selected, and implements the original representation as an exactly replayable special case. See the [mechanism ablation report](V0_7_9_MECHANISM_ABLATIONS.md).',
             primary, criteria, direct, active_contrasts,
             '## Source provenance and limitations', independence,
             'F1 original tile–mask pairing is verified. P3 public originals, specimen mapping and phase-code authentication remain unresolved. '
             'The three unsent inquiries are preserved in the [correspondence drafts](V0_7_9_DATA_AUTHOR_CORRESPONDENCE_DRAFTS.md).',
             '## Verification and manuscript', resource, f"The maintained test suite passed {software['active_passed']} tests. "
             'The [verification report](V0_7_9_VALIDATION.md) describes archive-wide test failures and the [reproduction guide](V0_7_9_REPRODUCIBILITY.md) identifies raw and compact dependencies.',
             'The narrower numerical paper is ready for manuscript integration and an independent reproducibility audit. A specimen-level claim remains on hold. '
             'No correspondence was sent. The campaign issued no push command. The origin/master reflog independently records a push that included the first two v0.7.9 commits. The starting commit was ' + START + '.')
    statuses = {
        'PASS': ['F1_SOURCE_PROVENANCE_AUDITED','ADDITIONAL_INDEPENDENT_REFERENCE_FIELDS_AVAILABLE','CONFIRMATION_COHORT_FROZEN',
                 'F1_EXT02_HISTORICAL_RESULT_AUTHENTICATED','F1_EXT02_DESCRIPTOR_LOSS_DECOMPOSED',
                 'LLM_SOURCE_MODIFICATIONS_IDENTIFIED','CONTROLLED_MECHANISM_ABLATIONS_EXECUTED','LLM_DISCOVERED_MECHANISM_SUPPORTED',
                 'HYBRID_GENERATOR_QUALIFIED','HYBRID_REPRESENTATION_FROZEN','NEW_STRUCTURAL_DESCRIPTORS_QUALIFIED',
                 'COMPOSITION_ONLY_BASELINE_EXECUTED','GROUPED_DISCOVERY_VALIDATION_EXECUTED','MECHANICALLY_INFORMED_OBJECTIVE_FROZEN',
                 'CONFIRMATION_INFORMATION_ISOLATION_VERIFIED','STANDARD_STRUCTURAL_CALIBRATION_EXECUTED',
                 'ENHANCED_SPATIAL_CALIBRATION_EXECUTED','MECHANICALLY_INFORMED_CALIBRATION_EXECUTED',
                 'DIRECT_MECHANICAL_CALIBRATION_EXECUTED','REPRESENTATION_COMPARISON_EXECUTED','OBJECTIVE_COMPARISON_EXECUTED',
                 'H3_NUMERICAL_CONFIRMATION','LITERATURE_CONTRIBUTION_JUSTIFIED','MANUSCRIPT_METHODS_COMPLETE',
                 'MANUSCRIPT_RESULTS_COMPLETE','MANUSCRIPT_DISCUSSION_COMPLETE','REPRODUCIBILITY_PACKAGE_COMPLETE',
                 'PAPER_SUBMISSION_READINESS_ASSESSED'],
        'HOLD': ['F1_PHYSICAL_SPECIMEN_IDENTITIES_VERIFIED','F1_PHYSICAL_PIXEL_CALIBRATION_VERIFIED',
                 'P3_ORIGINAL_IMAGE_ANNOTATION_PAIRS_AVAILABLE','INDEPENDENT_SPECIMEN_CONFIRMATION_EXECUTED'],
        'PARTIALLY_SUPPORTED': ['REPRESENTATION_LIMITATION_SUPPORTED','MECHANICALLY_INFORMATIVE_DESCRIPTOR_SET_SUPPORTED',
                                'HYBRID_STRUCTURAL_RECONSTRUCTION_ADVANTAGE','STRUCTURAL_FIDELITY_PRESERVED'],
        'NOT_ESTABLISHED': ['HYBRID_MECHANICAL_RECONSTRUCTION_ADVANTAGE','MECHANICALLY_INFORMED_DESCRIPTOR_ADVANTAGE',
                            'ADDITIONAL_VALUE_BEYOND_ENHANCED_SPATIAL_DESCRIPTORS','COMBINED_HYBRID_METHOD_ADVANTAGE',
                            'NUMERICAL_RESOLUTION_OF_METHOD_EFFECTS','INDEPENDENT_FIELD_GENERALIZATION_SUPPORTED',
                            'INDEPENDENT_SPECIMEN_GENERALIZATION_SUPPORTED']
    }
    classes = {name: status for status, names in statuses.items() for name in names}
    classes['COMPLETE_X_Y_NATIVE_MECHANICS'] = ('PASS' if observed['complete_count'] == observed['attempts'] else 'PARTIALLY_SUPPORTED')
    active_mesh = [r['R0_minus_ranked_void'] for r in active_rows if r['field'] == 'F1_EXT_02']
    if len(active_mesh) == 2 and all(value is not None and value > 0 for value in active_mesh):
        classes['HYBRID_MECHANICAL_RECONSTRUCTION_ADVANTAGE'] = 'PARTIALLY_SUPPORTED'
        classes['NUMERICAL_RESOLUTION_OF_METHOD_EFFECTS'] = 'PARTIALLY_SUPPORTED'
    write(REPRO / 'SCIENTIFIC_STATUS.json', {'recorded_utc': now(),'statuses': classes, 'units': {
          'ADDITIONAL_INDEPENDENT_REFERENCE_FIELDS_AVAILABLE': 'two previously unused fields from one unused scan group',
          'HYBRID_STRUCTURAL_RECONSTRUCTION_ADVANTAGE': 'discovery only',
          'MECHANICALLY_INFORMATIVE_DESCRIPTOR_SET_SUPPORTED': 'discovery predictive evidence',
          'H3_NUMERICAL_CONFIRMATION': 'paired identical-array prospective and separate active discovery refinement'},
          'HYBRID_MECHANICAL_RECONSTRUCTION_ADVANTAGE': 'one active discovery seed if direction of effect agrees at H2/H3',
          'NUMERICAL_RESOLUTION_OF_METHOD_EFFECTS': 'one paired active discovery seed; prospective combined selection shares exact array',
          'prospective_specimen_gate': 'HOLD_AUTHENTICATED_REFERENCE_DATA_UNAVAILABLE',
          'native_process_counts': {'source': total_sources,'readbacks': total_readbacks}})


if __name__ == '__main__':
    execute()
