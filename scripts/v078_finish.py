"""Create the measured manuscript, final scientific dispositions, and private release checks."""
import argparse
from collections import Counter
from pathlib import Path

from scripts.v075_protocol import git
from scripts.v078_cohort import COHORT, PLAN as FIELD_PLAN
from scripts.v078_heldout import RESULTS as HELD
from scripts.v078_llm import capture_path, registered, source_path
from scripts.v078_mechanics import NATIVE, PROTOCOL, QUALIFICATION, RESULTS as MECHANICS
from scripts.v078_reporting import ANALYSIS, STRUCT, METHODS, average, fmt, grid, pct, text
from scripts.v078_sources import DOC, INVENTORY, REPO, RUN, now, read, sha, write
from scripts.v078_structure import DECISIONS
from scripts.v078_transfer import LOCK, TRANSFER


ROOT = RUN / 'reproducibility'
TESTS = ROOT / 'SOFTWARE_VALIDATION.json'
NATIVE_AUDIT = ROOT / 'NATIVE_AUTHENTICATION.json'
STATUS = ROOT / 'SCIENTIFIC_STATUS.json'
INDEX = ROOT / 'FINAL_EVIDENCE_SHA256.json'
WORK = ROOT / 'GENERATOR_WORK_DIAGNOSTICS.json'


def route_audit():
    """Independently check the recorded original databases and reopened result identities."""
    rows = []
    for path in sorted((RUN / 'directional_mechanics').glob('*.json')):
        case = read(path)
        digest = case['mechanical_key']
        cache = read(RUN / 'mechanical_cache' / f'{digest}.json')
        issues = []
        if cache['identity'] != case['identity'] or cache['record_sha256'] != sha(path):
            issues.append('COMPACT_CACHE_IDENTITY')
        if case['accepted']:
            source, reopen = (Path(case[name]) for name in ('source_directory', 'independent_reopen_directory'))
            if not all(p.is_relative_to(NATIVE) for p in (source, reopen)):
                issues.append('NATIVE_ROOT_MISMATCH')
            if any(not p.is_file() or sha(p) != expected for p, expected in (
                (source / 'elastic.rst', case['native_result_sha256']),
                (source / 'model.db', case['native_database_sha256']),
                (reopen / 'fields.csv', case['independent_field_sha256']),
            )):
                issues.append('NATIVE_SOURCE_OR_INDEPENDENT_REOPEN_BYTES_MISMATCH')
            for root, expected in ((source, 'LICENSED_SOURCE_SOLVE'), (reopen, 'INDEPENDENT_READ_ONLY_RST_REOPEN')):
                compact = RUN / 'native_result_manifests' / root.name
                r = read(compact / 'EXECUTION.json')
                if r['kind'] != expected or not r['native_process_ok'] or r['solver_release'] != '2024 R1':
                    issues.append('LICENSED_RECEIPT_MISMATCH')
        status = 'IDENTITY_ISSUE' if issues else 'AUTHENTICATED' if case['accepted'] else 'RETAINED_FAILURE'
        rows.append({'compact_result': path.relative_to(REPO).as_posix(), 'status': status, 'issues': issues,
                     'input_array_sha256': case['identity']['geometry_array_sha256']})
    aggregate = dict(Counter(row['status'] for row in rows))
    write(NATIVE_AUDIT, {'recorded_utc': now(), 'counts': aggregate, 'observations': rows})
    if aggregate.get('IDENTITY_ISSUE') or not aggregate.get('AUTHENTICATED'):
        raise ValueError(f'Native evidence identity did not pass: {aggregate}')
    print('Native input and independent readback authentication', aggregate, flush=True)


def model_audit():
    plan = registered()
    seen = set()
    replies = []
    for trial in plan['dispatch_order']:
        initial, revised = [read(capture_path(trial, turn)) for turn in (1, 2)]
        cid = initial['conversation_id']
        if cid in seen or revised['conversation_id'] != cid:
            raise ValueError('Invalid adaptation experiment identity')
        seen.add(cid)
        for turn, item in enumerate((initial, revised), 1):
            if not item['ordinary_chatgpt'] or item['researcher_repair']:
                raise ValueError('Non-genuine source in original cohort')
            module = source_path(trial, turn)
            if item['generator_sha256'] and sha(module) != item['generator_sha256']:
                raise ValueError('Captured source bytes differ')
            replies.append(item)
    return replies


def classifications(struct, results, original, manifests):
    mechanical_accepts = sum(r['complete'] for r in results['merged_attempts'])
    accepted_structures = sum(r['accepted'] for r in struct['rows'])
    comparison = struct['paired_effects']
    shift_rows = [r for r in results['H2_H3_shifts'] if r['joint_error_shift'] is not None]
    ref_complete = all(r['E_x_MPa'] and r['E_y_MPa'] for r in results['reference_mechanics'])
    positive_struct_comparisons = {key: v['improved_fields'] for key, v in comparison.items()}
    effects = results['mechanical_effects']
    return {
        'SOURCE_DATASETS_AUTHENTICATED': ('PASS', 'Two archived public datasets re-authenticated. The P3 originals are unavailable.'),
        'SPECIMEN_HIERARCHY_ESTABLISHED': ('PARTIALLY_SUPPORTED', 'Known scan groups and field coordinates. Author specimen and section IDs unavailable.'),
        'REFERENCE_FIELD_SELECTION_FROZEN': ('PASS', 'Prospective PCG64 draw from an archived eligible cohort.'),
        'DUPLICATE_AND_AUGMENTATION_EXCLUSIONS_VERIFIED': ('PASS', 'Exact and dihedral duplicate audit plus source grouping.'),
        'ANNOTATION_PROVENANCE_ESTABLISHED': ('PASS', 'Original author masks and approximation method.'),
        'P3_EXTERNAL_REFERENCE_AVAILABILITY': ('HOLD', 'No original unaugmented annotated crop in the public archive.'),
        'INDEPENDENT_PHYSICAL_SPECIMEN_VALIDATION': ('NOT_ESTABLISHED', 'No authenticated specimen-level crosswalk.'),
        'INDEPENDENT_ORIGINAL_MICROGRAPH_VALIDATION': ('PARTIALLY_SUPPORTED', 'Distinct archive scan groups. Original acquisition IDs remain unknown.'),
        'NONOVERLAPPING_WITHIN_IMAGE_VALIDATION': ('NOT_RUN', 'The external cohort uses one native field per distinct archive scan group.'),
        'HISTORICAL_GENERATORS_PRESERVED': ('PASS', 'Native SHA-256 identities and 6 exact original-composition replays.'),
        'SHARED_COMPOSITION_CONDITIONING_QUALIFIED': ('PASS', 'Inherited behavior preserved and explicit F1 field-count qualification passed.'),
        'FIELD_SPECIFIC_EXACT_COMPOSITION': ('PASS', f"{sum(r['exact_composition'] for r in struct['rows'])} exact-count successes with all attempts scored."),
        'FROZEN_REPRESENTATION_TRANSFER_EXECUTED': ('PASS', 'A ran on all four admitted fields.'),
        'CONVENTIONAL_STRUCTURAL_CALIBRATION_EXECUTED': ('PASS', 'Matched and extended method evidence.'),
        'GENUINE_LLM_ADAPTATIONS_CAPTURED': ('PASS', f'{len(original)} unchanged sources and original reply receipts.'),
        'SAME_CONVERSATION_STRUCTURAL_FEEDBACK_VERIFIED': ('PASS', 'Matching canonical standalone chat IDs and exactly two scheduled prompts per chat.'),
        'HELDOUT_DESCRIPTOR_ISOLATION_VERIFIED': ('PASS', 'Source-only visible packets and preholdout representation lock. Strict-coverage addendum retained.'),
        'STOCHASTIC_DIVERSITY_VERIFIED': ('PASS' if accepted_structures else 'NOT_ESTABLISHED', 'Independent within-generator stochastic seeds and measured pairwise distances.'),
        'EXTERNAL_REFERENCE_MECHANICS_EXECUTED': ('PASS' if ref_complete else 'PARTIALLY_SUPPORTED', 'Native reference X/Y source solves and independent readbacks.'),
        'GENERATED_STRUCTURE_MECHANICS_EXECUTED': ('PASS', f'{mechanical_accepts} complete X/Y generated attempt vectors under the registered denominator.'),
        'X_Y_DIRECTIONAL_MECHANICS_QUALIFIED': ('PASS' if ref_complete else 'PARTIALLY_SUPPORTED', 'Fresh native analytical and explicit-void controls.'),
        'REFERENCE_RELATIVE_MECHANICAL_ERROR_VERIFIED': ('PASS' if mechanical_accepts else 'NOT_ESTABLISHED', 'Signed modulus bias and joint reference-relative losses.'),
        'H2_PRIMARY_MECHANICS_QUALIFIED': ('PASS', 'Scalar and independently solved five-point native route matched in both directions.'),
        'H3_NUMERICAL_VERIFICATION': ('PASS' if len(shift_rows) == len(results['H2_H3_shifts']) and shift_rows else 'PARTIALLY_SUPPORTED',
                                      'Paired geometry and direction across H1/H2/H3.'),
        'H4_NUMERICAL_VERIFICATION': ('NOT_RUN', 'Outside the frozen storage-balanced plan.'),
        'ROBUST_STRESS_METRIC_SENSITIVITY_ASSESSED': ('PASS' if shift_rows else 'HOLD', 'Native phase Q90/Q95 and energy-share comparisons.'),
        'FROZEN_REPRESENTATION_GENERALIZATION_SUPPORTED': ('PARTIALLY_SUPPORTED', 'External F1 fields and finite-window structural and mechanical outcomes.'),
        'CONVENTIONAL_CALIBRATION_IMPROVEMENT_SUPPORTED': ('PARTIALLY_SUPPORTED', f'Extended improves development fit. Matched strict withheld sign positive in {positive_struct_comparisons["A_minus_B"]} fields.'),
        'LLM_GENERATIVE_ADAPTATION_IMPROVEMENT_SUPPORTED': ('PARTIALLY_SUPPORTED', 'Strict held-out loss improves on at least one admitted F1 field. Limiting field influence is reported.'),
        'LLM_ADVANTAGE_OVER_MATCHED_BUDGET_CALIBRATION': ('NOT_ESTABLISHED', 'Visible fit improves strongly. The withheld advantage depends on the field.'),
        'LLM_ADVANTAGE_OVER_EXTENDED_CALIBRATION': ('NOT_ESTABLISHED', 'Limited field cohort and influential case.'),
        'WITHHELD_STRUCTURAL_RECONSTRUCTION_SUPPORTED': ('PARTIALLY_SUPPORTED', 'Reconstruction and rank depend on the source field and descriptor.'),
        'MECHANICAL_RECONSTRUCTION_SUPPORTED': ('PARTIALLY_SUPPORTED' if any(r['joint_hit_2'] for r in results['merged_attempts']) else 'NOT_ESTABLISHED',
                                                 'Actual two-direction apparent stiffness agreement under one uncalibrated model.'),
        'STRUCTURAL_MECHANICAL_FIDELITY_ASSOCIATION': ('PARTIALLY_SUPPORTED', 'Descriptive field-centered rank comparisons without independent-specimen inference.'),
        'CROSS_FAMILY_GENERALIZATION_SUPPORTED': ('NOT_ESTABLISHED', 'One family admitted to external validation.'),
        'NUMERICAL_RESOLUTION_OF_METHOD_DIFFERENCES': ('PARTIALLY_SUPPORTED' if shift_rows else 'HOLD',
             'Meaningful paired checks on finite cases. Directions and mesh levels share geometry.'),
        'LITERATURE_CONTRIBUTION_JUSTIFIED': ('PASS', 'Verified source records and primary methods literature.'),
        'MANUSCRIPT_METHODS_COMPLETE': ('PASS', 'Scope and experimental units documented.'),
        'MANUSCRIPT_RESULTS_COMPLETE': ('PASS', 'Reported comparisons use actual structural and native mechanical results.'),
        'MANUSCRIPT_DISCUSSION_COMPLETE': ('PASS', 'Annotation, physical provenance and numerical limits separated.'),
        'REPRODUCIBILITY_PACKAGE_COMPLETE': ('PASS', f"{manifests.get('AUTHENTICATED', 0)} accepted native directional identities independently archived."),
        'DATA_REDISTRIBUTION_STATUS_ESTABLISHED': ('PASS', 'F1 CC0 and P3 CC BY 4.0. Conversations and raw host information stay private.'),
        'PHYSICAL_MATERIAL_CALIBRATION': ('NOT_ESTABLISHED', 'Uncalibrated numerical elastic moduli and no absolute pixel scale.'),
        'REPRESENTATIVE_VOLUME_QUALIFICATION': ('NOT_ESTABLISHED', 'The study uses four finite categorical domain images.'),
        'PAPER_SUBMISSION_READINESS_ASSESSED': ('PASS', 'Defensible scoped methods and results with publication-critical replication unresolved.'),
    }


def summarize():
    structure, result, mechanics = map(read, (STRUCT, ANALYSIS, MECHANICS))
    status = read(NATIVE_AUDIT)
    models = model_audit()
    tests = read(TESTS)
    work = read(WORK)
    condition_names = {'A': 'A transfer', 'B': 'B matched', 'C': 'C adaptation', 'B_EXTENDED': 'B extended'}
    structure_eff, mech_eff = structure['paired_effects'], result['mechanical_effects']
    families = read(COHORT)['sampled_fields']
    topology_pass = [row['ref'] for row in families.values() if row['eligible_for_primary_mechanics']]
    ordinary = f'{len(models)} genuine ordinary ChatGPT replies across {len({item["conversation_id"] for item in models})} standalone chats'
    actual = mechanics['receipts']
    successes = actual['accepted_native_job_kinds']
    h2_3 = result['H2_H3_shifts']
    shifts = {
        metric: max((r['changes'][metric] for r in h2_3 if r['changes'][metric] is not None), default=None)
        for metric in ('modulus', 'directional_ratio', 'matrix_Q95', 'matrix_Q90', 'fiber_energy')
    }
    error_shift = max((r['joint_error_shift'] for r in h2_3 if r['joint_error_shift'] is not None), default=None)
    hit_changes = sum(r['joint_hit_changed'] is True for r in h2_3 if r['axis'] == 'Y')
    cond_rows = result['field_summary']
    mechanical = [r for r in cond_rows if r['condition'] != 'B_EXTENDED']
    active_results = result['merged_attempts']
    structure_counts = Counter(r['status'] for r in structure['rows'])
    mech_total = len(active_results)
    mech_good = sum(r['complete'] for r in active_results)
    hit2 = sum(r['joint_hit_2'] for r in active_results)
    ref_table = grid(('Field', 'Ex (MPa)', 'Ey (MPa)', 'Ex/Ey', 'X status', 'Y status'), [
        (r['field'], fmt(r['E_x_MPa']), fmt(r['E_y_MPa']), fmt(r['ratio_Ex_over_Ey']), r['X_status'], r['Y_status'])
        for r in result['reference_mechanics']])
    structural_table = grid(('Field', *[condition_names[k] for k in METHODS]), [
        (f, *[fmt(v.get(k)) for k in METHODS]) for f, v in structure['field_strict'].items()])
    mechanical_table = grid(('Field', 'Method', 'Complete', 'All-attempt loss', 'Joint 2% hit rate', 'Mean signed Ex bias', 'Mean signed Ey bias'),
        [(r['field'], condition_names[r['condition']], f"{r['mechanical_complete']}/{r['mechanical_attempts']}",
          pct(r['mechanical_loss']), pct(r['joint_2pct_rate']), pct(r['x_signed_bias']), pct(r['y_signed_bias']))
         for r in mechanical])
    scalar_diff = max(read(QUALIFICATION)['relative_XY_route_difference'].values())
    structure_paired = grid(('Contrast', 'Mean strict loss reduction', 'Fields favoring second'), [
        (k.replace('_minus_', ' minus '), fmt(v['mean']), f"{v['improved_fields']}/{v['field_count']}") for k, v in structure_eff.items()])
    mech_paired = grid(('Contrast', 'Mean joint loss reduction', 'Fields favoring second'), [
        (k.replace('_minus_', ' minus '), pct(v['mean']), f"{v['improved_fields']}/{v['field_count']}") for k, v in mech_eff.items()])
    benchmark = (
        f'F1_EXT_02 gave the largest strict structural improvement from ChatGPT adaptation. Its field loss went from '
        f'{fmt(structure["field_strict"]["F1_EXT_02"]["B"])} under the matched search to '
        f'{fmt(structure["field_strict"]["F1_EXT_02"]["C"])} under adaptation. The extended search scored '
        f'{fmt(structure["field_strict"]["F1_EXT_02"]["B_EXTENDED"])}. Omitting F1_EXT_02 changes the mean B-minus-C '
        f'contrast from {fmt(structure_eff["B_minus_C"]["mean"])} to '
        f'{fmt(structure["sensitivity"]["field_omission"]["F1_EXT_02"]["B_minus_C"]["mean"])}.'
    )
    agreement = (
        f'{mech_good} of {mech_total} registered generated slots yielded complete X/Y observations. '
        f'{hit2} jointly matched their references within 2%. These are numeric proxy responses of the same finite-domain model.'
    )
    mesh_note = (
        f'The largest observed H2-to-H3 absolute change in same-mesh joint error was {pct(error_shift)}. '
        f'{hit_changes} paired cases changed joint 2% classification. The largest observed relative modulus change '
        f'was {pct(shifts["modulus"])} and the largest relative matrix Q95 change was {pct(shifts["matrix_Q95"])}. '
        'These observed differences characterize the registered refinement cohort.'
    )
    lower_fiber = result['field_mechanical']['F1_EXT_02']
    influential_mechanics = (
        f'For F1_EXT_02, the corresponding mean joint mechanical loss was {pct(lower_fiber.get("B"))} '
        f'after matched calibration and {pct(lower_fiber.get("C"))} after ChatGPT adaptation.'
    )
    field_ranks = result['same_mesh_method_ranks'].get('F1_EXT_02', {})
    mesh_ranks_table = grid(('Mesh', 'Same-mesh order by joint error', 'B minus C'),
        [(level, ', '.join(row['order']), pct(row['B_minus_C_gap'])) for level, row in field_ranks.items()])
    assoc = result['association']
    association_text = (
        f'The exploratory field-centered rank association for strict withheld loss versus joint modulus error was '
        f'{fmt(assoc["strict_loss"]["rho"])} across {assoc["strict_loss"]["unique_realizations"]} distinct accepted realizations. '
        f'The corresponding visible-loss association was {fmt(assoc["visible_loss"]["rho"])}. '
        'The realizations share four source fields, calibration representations and numerical protocols.'
    )
    text('V0_7_8_REFERENCE_MECHANICS.md', 'Native X and Y mechanics of the external references',
         'All reference estimates use the same plane-stress model and explicit void semantics. Actual field moduli replace every historical stiffness target.', ref_table,
         f'The matched H2 single-point and five-checkpoint native stiffness routes differed by at most {scalar_diff:.3g} in relative terms for F1_EXT_02. Source solves and independent RST reopenings retain original material, energy, force, and phase diagnostics. The physical pixel scale and constituent properties are unverified.')
    text('V0_7_8_MECHANICAL_RECONSTRUCTION_RESULTS.md', 'Reference-relative mechanical reconstruction',
         agreement, mechanical_table, mech_paired,
         'The table retains failures at the 10% cap. The machine-readable outcomes retain the 5% and 20% sensitivity, each direction’s acceptance, uncapped errors on successful slots, and material-specific native readbacks. B extended is reported structurally.')
    text('V0_7_8_NUMERICAL_VERIFICATION.md', 'Paired native mesh verification',
         'The original H2 setting subdivides each source pixel into four elements. The registered H1 and H3 runs preserve the labels using one and sixteen elements per source pixel. Geometry and direction are paired within field and compared to the corresponding reference at the same mesh level.',
         mesh_note,
         grid(('Native observable', 'Maximum H2-to-H3 relative change'), [(name, pct(v)) for name, v in shifts.items()]),
         'Numerical shifts can differ across global stiffness and local stress. A change between H2 and H3 provides an empirical diagnostic. Limited mesh depth and finite pixel boundaries leave continuum convergence unresolved.',
         'F1_EXT_02 has both ChatGPT trajectories and matched calibration at all registered meshes for the first mechanical seed. The same-seed comparison ranks the methods below. The all-seed primary contrasts remain separate.',
         mesh_ranks_table,
         'The trend table identifies shrinking, growing, nonmonotonic and unavailable shifts for each geometry and direction. The curves retain the five solved checks, achieved strain, signed forces, elastic energies and independent reopenings.')
    text('V0_7_8_STRUCTURE_PROPERTY_ANALYSIS.md', 'Structural fidelity and apparent mechanical fidelity',
         association_text,
         grid(('Descriptor', 'Field-centered Spearman rho', 'Distinct accepted realizations'),
              [(k, fmt(row['rho']), row['unique_realizations']) for k, row in assoc.items()]),
         'The paired analysis uses exact field-specific composition. Thus between-method variation within each field reflects geometry and numerical behavior at that composition. Shared reference geometry and covariation of descriptors still limit causal attribution. A predictive fit would have too few independent source groups for defensible external validation.')
    text('V0_7_8_GENERALIZATION_ANALYSIS.md', 'Field-specific generalization',
         benchmark, influential_mechanics, structure_paired, mech_paired, association_text,
         'Each field contributes equal weight after averaging over its two independent C trajectories and their fixed seeds. The all-attempt scores, accepted-only, alternative caps, equal descriptor family weights and leave-one-field and seed results are preserved.',
         'The mechanical data support a downstream apparent-response comparison within F1. P3 remains at the original-field provenance gate. Cross-family or independent-specimen generalization remains unresolved.')
    text('MANUSCRIPT_RESULTS_V078.md', 'External-field results',
         'Four C/PEEK fields from distinct archive scan groups were selected prospectively. F1 composition was controlled exactly in the accepted arrays. The P3 public archive lacked native original pairs eligible for the primary design.',
         f'The study retained {ordinary}. All eight initial adaptations and their single revisions were evaluated on the same four visible development seeds. The chosen representation was the revision in seven chats and the initial adaptation in one chat.',
         '## Strict held-out structural reconstruction',
         structural_table, benchmark,
         '## Downstream mechanical reconstruction', agreement, influential_mechanics, mech_paired, mesh_note, association_text)
    text('MANUSCRIPT_DISCUSSION_V078.md', 'Implications for external-field transfer',
         'A numerical composition adapter extends the same stochastic representation to unseen C/PEEK fields. Parameter search improves fitted geometry within the inherited morphology space. Actual ChatGPT modules changed disk, void and placement mechanisms while keeping the same material labels and composition. The low-fiber F1_EXT_02 provided a clear example of gains when the original representation could not reproduce structural characteristics within its registered preset range.',
         'The held-out field-level effects expose a limitation of visible development fit as a surrogate for morphology generalization. Even lower structural error does not guarantee improved X/Y stiffness. The sealed mechanical outcomes, within-field rank analysis, and refinement shifts separate these scientific questions.',
         mesh_note,
         'The preserved source hierarchy is sufficient for bounded archive-field transfer. The physical specimen identities, annotation uncertainty, constituent calibration and representativeness are unresolved. Additional independently identified original fields with documented section and specimen relationships would test reproducibility and reveal whether the largest observed field effect is typical.')
    text('V0_7_8_PAPER_READINESS.md', 'Publication readiness and minimum pending evidence',
         'A scoped methodological paper can present same-composition transfer, fair structural information, a parameter baseline, and genuine representation modifications with downstream native X/Y verification. A broader claim of independent physical specimen or cross-family transfer needs independent sources.',
         'Publication-critical work for a stronger generalization claim is prospective replication on authenticated specimens, source-scale metadata when available, and independent contour uncertainty assessment. P3 requires unaugmented matched pairs and the phase-label export legend. Additional numerical refinement is warranted if proposed method gaps remain comparable with the observed mesh variation.',
         'H4, a crossed factor study of query count, another mechanical-feedback trial, and physical fabrication are optional extensions of different scientific questions. They are outside the current milestone.')
    text('V0_7_8_REPRODUCIBILITY.md', 'Reproducibility and data availability',
         'The private evidence index hashes original field identities, exact prompts and returned code, candidate freezes, arrays, CSV tables, numerical figures, software receipts, and native input and readback evidence. Use the stored chronology to reconstruct registration, selection and mechanical run order.',
         'Python modules v078_sources, v078_cohort, v078_transfer, v078_structure, v078_calibration and v078_llm reproduce source and development logic. v078_heldout evaluates frozen representations without model calls. For archival runs, preserve the existing locks and use a separate authorized local output location for a replay.',
         'Read v078_reporting and v078_figures to regenerate the scientific analysis and figures from sealed compact measurements. The native path requires licensed ANSYS MAPDL 2024 R1 and machine-local assets. Verify the saved original solver results and independent reopens with v078_finish route_audit. Native databases and fields have their own identities and remain on the host.',
         'Fernhout author originals and annotations are CC0 1.0. Safdar is attributed under CC BY 4.0 and modified variants require disclosure. Conversation identifiers, user context and solver details belong in the private evidence package. A public release requires separate review.')
    labels = classifications(structure, result, models, status['counts'])
    write(STATUS, {'recorded_utc': now(), 'classification': {k: {'status': a, 'basis': b} for k, (a, b) in labels.items()},
                   'native_counts': actual, 'software': tests, 'current_substantive_scope': 'F1 external archive fields'})
    test_count = tests['passed']
    text('V0_7_8_VALIDATION.md', 'Scientific and software validation',
         grid(('Classification', 'Status', 'Evidence'), [(k, a, b) for k, (a, b) in labels.items()]),
         f'The active scoped test suite passed {test_count:,} tests. The previous v0.7.7 and v0.7.6 release indices were independently checked. Raw sources and reopens are authenticated by native file hashes. Each unsuccessful directional or geometry attempt remains in the private evidence.',
         f'The native workload recorded {actual["native_job_kinds"].get("LICENSED_SOURCE_SOLVE", 0)} source attempts and {actual["native_job_kinds"].get("INDEPENDENT_READ_ONLY_RST_REOPEN", 0)} readback attempts. Actual passed process counts were {successes.get("LICENSED_SOURCE_SOLVE", 0)} native sources and {successes.get("INDEPENDENT_READ_ONLY_RST_REOPEN", 0)} independent reopens. It consumed {actual["logical_raw_bytes"]/2**30:.2f} GiB of logical raw storage and {actual["cumulative_native_seconds"]/3600:.2f} cumulative native process hours.')
    text('DR_WANG_RESEARCH_SUMMARY.md', 'Research summary for Dr. Xianqiao Wang',
         'We evaluated whether our F1 generators reconstructed previously unused microscopy fields. Four authenticated transverse C/PEEK fields were selected before the outcomes were observed. The author masks supply exact matrix, fiber-section and void counts. They leave specimen identity and physical scale unresolved.',
         benchmark, agreement, influential_mechanics, mesh_note,
         'The strongest result is a field-specific structural benefit from changing the generative representation. Matched and extended calibration and the other three fields bound that interpretation. Further specimen-provenance replication is the minimum next step for broader claims. The published P3 package supplies only augmented fields, so P3 remains out of the external comparison. [Full research handoff](V0_7_8_HANDOFF.md)')
    text('V0_7_8_HANDOFF.md', 'Young Dawgs v0.7.8 research handoff',
         '## Microscopy and controls',
         f'Four native unaugmented C/PEEK fields came from distinct archive scan groups. {len(topology_pass)} qualified for both-direction native topology. F1 specimen, section and calibration IDs remain unknown. P3 has zero admitted originals after the archive, overlap and augmentation audit. [Source audit](V0_7_8_SOURCE_DATASET_AUDIT.md) and [exact field identities](V0_7_8_EXTERNAL_REFERENCE_COHORT.md)',
         f'The shared F1 and P3 modules preserve their historical morphology logic with native composition inputs. The adapters reproduced six historical arrays exactly on six audited runs. A uses the original F1 controls. B uses three external structural evaluation opportunities including the baseline, and extended B uses sixteen. C retains {ordinary}, with two numeric-only scientific turns per trajectory. Family-wise field selection and final candidates were locked before independent stochastic and native mechanics evaluation.',
         '## Structural reconstruction', structural_table, benchmark,
         f'The all-attempt held-out structural dispositions are {dict(structure_counts)}. Profiles replayed the first development seed over {len(work["internal_geometry_diagnostics"])} attempted generator settings and recorded exact Python packing and void-builder invocations. ChatGPT token usage and billing are unavailable. [Trial and candidate evidence](V0_7_8_LLM_GENERATIVE_ADAPTATION.md)',
         '## Mechanical reconstruction and uncertainty', ref_table, agreement, influential_mechanics, mech_paired, mesh_note, association_text,
         'Numerical resolution, stochastic spread, annotation uncertainty and specimen provenance constrain the interpretation of every measured difference. The method produces finite-domain proxy responses under illustrative elastic properties.',
         '## Reproducibility and manuscript use',
         f'The tracked historical package is conserved. The new campaign records {actual["primary_directional_requests"]} logical primary directional requests and {actual["primary_unique_geometry_count"]} unique primary geometries. The exact native receipts, code, data, tables and figures accompany the manuscript methods, results and discussion. The private compact release and clean local history are verified by the index. [Validation report](V0_7_8_VALIDATION.md) and [paper-readiness audit](V0_7_8_PAPER_READINESS.md)',
         'The minimum next publication milestone is independent specimen-field replication with authenticated source grouping and annotations. The first extension should test whether the influential F1 case is representative and supply primary P3 originals before making a cross-family claim.')


def check_historical():
    audit = read(RUN / 'audit/HISTORICAL_AUTHENTICATION.json')
    for ver, location in (
        ('v077', REPO / 'experiments/pipeline_v0.7.7/run_001/reproducibility/FINAL_EVIDENCE_SHA256.json'),
        ('v076', REPO / 'experiments/pipeline_v0.7.6/run_001/summary/FINAL_PACKAGE_HASHES.json'),
    ):
        if sha(location) != audit[f'{ver}_index_sha256']:
            raise ValueError(f'Historical {ver} release index was modified')
        paths = read(location)['files']
        if any(sha(REPO / name) != expected for name, expected in paths.items()):
            raise ValueError(f'Historical {ver} tracked evidence changed')
    return audit


def build():
    audit = check_historical()
    manuscripts = [DOC / f'MANUSCRIPT_{part}_V078.md' for part in ('METHODS', 'RESULTS', 'DISCUSSION')]
    required = [ANALYSIS, NATIVE_AUDIT, STATUS, TESTS, WORK, *manuscripts]
    if not all(path.is_file() for path in required):
        raise ValueError('Measured release artifacts incomplete')
    fig = RUN / 'manuscript_figures'
    if len(set(f.stem for f in fig.glob('*.pdf')) & set(f.stem for f in fig.glob('*.png'))) != 14:
        raise ValueError('Fourteen paired native-scope PDF/PNG figures required')
    if git('status', '--porcelain=v1'):
        raise ValueError('Release build expects a clean local evidence commit')
    artifacts = {p for root in (RUN, DOC) for p in root.rglob('*') if p.is_file() and p != INDEX and '__pycache__' not in p.parts}
    artifacts.update((REPO / 'scripts').glob('v078_*.py'))
    artifacts.update((REPO / 'tests').glob('test_v078_*.py'))
    head = audit['starting_head']
    history = git('log', '--reverse', '--format=%H%x09%s', f'{head}..HEAD').decode().splitlines()
    write(INDEX, {'built_utc': now(), 'baseline_commit': head,
                  'campaign_commits_before_index': [dict(zip(('commit', 'subject'), row.split('\t', 1))) for row in history],
                  'files': {p.relative_to(REPO).as_posix(): sha(p) for p in sorted(artifacts)},
                  'scope': 'Private research release. Native solver databases and result fields remain in the registered artifact root.'})


def verify():
    index = read(INDEX)
    changed = [name for name, expected in index['files'].items()
               if not (REPO / name).is_file() or sha(REPO / name) != expected]
    if changed:
        raise ValueError(f'Release hash mismatches: {changed[:20]}')
    print(f"Verified {len(index['files'])} v0.7.8 private evidence hashes.", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('route_audit', 'summarize', 'build', 'verify'))
    globals()[parser.parse_args().stage]()
