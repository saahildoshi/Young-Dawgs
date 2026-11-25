"""Preserve independent ordinary-ChatGPT decisions and exact matched feedback."""
import argparse
import cmath
import json
import math
from pathlib import Path
import re
import shutil
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.parse import urlsplit

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v076_catalog import CATALOG, metric_values
from scripts.v076_cohorts import CATALOG_TARGET_CHECK, FINAL, cohort
from scripts.v076_design import GP, match_allocate, trajectory
from scripts.v076_mechanics import PROTOCOL, ROUTE
from scripts.v076_protocol import RUN, SEEDS, TARGETS, now

REGISTERED = RUN / 'protocol/EXPERIMENT_FROZEN.json'
ASSIGNMENT = RUN / 'assignment/MATCHED_ASSIGNMENT_FROZEN.json'
PRE = RUN / 'assignment/PRETREATMENT_FROZEN.json'
PACKETS = RUN / 'feedback_packets'
TRIAL_ROOT = RUN / 'llm_trials'
CONVENTIONAL = RUN / 'conventional_optimizers/FINAL_DECISIONS.json'
CORRECTION = RUN / 'protocol/AXIAL_SUMMARY_CORRECTION.json'
SCHEMA = (
    'Return exactly one JSON object with these three keys: '
    '"configuration_id" (one allowed ID), "rationale" (one short scientific explanation), '
    'and "expected_direction" ("increase", "decrease", or "similar"). '
    'At turn 1 the expected direction is relative to D00. At later turns it is relative '
    'to your immediately preceding valid selection, or to D00 if that decision was invalid. '
    'Use an allowed catalog configuration as supplied. Do not call tools, simulate, ask questions, '
    'supply code, or give alternative selections.'
)
CONTINUATION = {
    2: 'Select one configuration for your second development evaluation. You may keep your first choice.',
    3: 'Commit to one final configuration. You may keep an earlier choice or select another allowed ID. '
       'There is no additional development query.',
}
STRUCTURAL_NAMES = ('complete_regions', 'diameter_mean_px', 'diameter_std_px', 'aspect',
    'aspect_p95', 'aspect_tail_gt3', 'vertical_alignment', 'axial_order', 'axis_degrees',
    'long_range_s2_difference', 'row_occupancy_max_16px', 'column_occupancy_max_16px',
    'gap_dilation_2px_largest', 'gap_run_x', 'gap_run_y', 'nn_mean_px', 'interface_density')
STRUCTURAL_DEFINITIONS = (
    'Structural measurements are descriptive. Aspect is area-weighted major/minor ratio, its p95 and '
    'area fraction above 3 summarize the tail. Positive vertical alignment favors the loading axis. '
    'Axial order near zero means weak preferred orientation. Image axes are 0 degrees horizontal and '
    '90 degrees vertical. Long-range S2 difference measures directional organization. '
    'Row and column occupancy are highest reinforcement fractions across 16-pixel strips. '
    'Gap dilation reports the largest joined fraction within the dilated reinforcement, and gap runs '
    'summarize directional spans with small gaps. Nearest-neighbor distance is in pixels. '
    'Interface density is per pixel. Particle counts refer to complete regions. Pixel measures have no '
    'physical scale calibration.'
)


def text_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path)
    path.write_text(content, encoding='utf-8', newline='\n')


def rel(path):
    return path.relative_to(REPO).as_posix()


def rounded(value):
    return round(value, 6) if value is not None else None


def compact_structures(rows):
    values = {}
    for key in STRUCTURAL_NAMES:
        observations = [row[key] for row in rows if row.get(key) is not None]
        values[key] = rounded(mean(observations)) if observations else None
    axes = [row['axial_order'] * cmath.exp(2j * math.radians(row['axis_degrees']))
            for row in rows if row.get('axis_degrees') is not None]
    resultant = sum(axes)
    values['axis_degrees'] = rounded(math.degrees(cmath.phase(resultant)) / 2 % 180) if abs(resultant) > 1e-8 else None
    return values


def initial_text(target, catalog):
    header = 'ID, aspect scale, axial concentration, preferred axis degrees, placement field scale, '
    header += 'complete particle count, mean diameter px, mean aspect, vertical alignment, axial order, interface density'
    lines = [header]
    for name, item in sorted(catalog.items()):
        params = item['parameters']
        structural = item['morphology_means']
        # JSON catalog keys are sorted on disk, so the table explicitly orders the fields.
        values = [params[k] for k in ('aspect_scale', 'orientation_kappa', 'orientation_degrees', 'placement_field_scale')]
        values += [rounded(structural[k]) for k in ('complete_regions', 'diameter_mean_px', 'aspect',
                    'vertical_alignment', 'axial_order', 'interface_density')]
        lines.append(', '.join(map(str, [name, *values])))
    return (
        f'Choose a stochastic two-phase P3 microstructure configuration with apparent vertical modulus '
        f'close to {target} MPa. Target matching uses the mean all-attempt absolute relative error '
        'over the fixed evaluation cohort, capped at 10% per attempt, with failures scored at 10%. '
        'A realization hits the target when it is within plus or minus 2%. You have three design '
        'decisions including the final commitment, with two development queries before that final decision.\n\n'
        'The fixed generator creates a 256 x 256 categorical matrix with dispersed irregular particles '
        'and exactly 20,731 reinforcement pixels. It uses a microscopy-informed morphology with a '
        'provisionally identified reinforcement. Small-strain linear plane stress uses isotropic phases '
        'with matrix modulus 1000 MPa and reinforcement modulus 10000 MPa, both with Poisson ratio '
        '0.30. The interface is perfectly bonded. The square is compressed vertically to 0.5% '
        'engineering strain, top and bottom have prescribed vertical displacements and one horizontal '
        'degree of freedom is pinned. The sides are traction-free. The meshes use two-by-two elements '
        'per source pixel. These are computational assumptions.\n\n'
        'The aspect scale changes inclusion elongation. Zero axial concentration samples neutral '
        'orientations. One biases the axis toward the listed direction, where 0 is horizontal and '
        '90 vertical. The preferred axis is unused at zero concentration. The placement field scale '
        'changes the strength of a fixed spatial placement field. One is the parent amplitude. '
        'Every listed configuration passed the same geometric screening. The following structural '
        'means describe a separate calibration ensemble.\n'
        + '\n'.join(lines) + '\n\n' + SCHEMA
    )


def register(preflight):
    if REGISTERED.exists() or TRIAL_ROOT.exists():
        raise FileExistsError('Experimental registration already exists')
    observed = read(preflight)
    if not observed.get('ordinary_chatgpt') or not observed.get('verified_composer') or observed.get('study_outputs_seen'):
        raise ValueError('Genuine interface availability must be observed before registration')
    pairs = observed.get('pairs_per_target', 6)
    if pairs not in (4, 6) or (pairs == 4 and not observed.get('prospective_operational_limit')):
        raise ValueError('A smaller balanced cohort requires documented operational limits')
    check = read(CATALOG_TARGET_CHECK)
    if not check.get('configurations') or not read(ROUTE).get('route'):
        raise ValueError('Finish native qualification and target check before collecting responses')
    catalog = read(CATALOG)['entries']
    ids = [(f'V076_{target}{i:02d}', target) for i in range(1, 2 * pairs + 1) for target in sorted(TARGETS)]
    prompts = {}
    for target, value in TARGETS.items():
        location = PACKETS / f'INITIAL_{target}.txt'
        text_file(location, initial_text(value, catalog))
        prompts[target] = {'path': rel(location), 'sha256': sha(location)}
    template = PACKETS / 'CONTINUATION_SCHEMA.json'
    write(template, {'continuation': CONTINUATION, 'output': SCHEMA, 'common_structure_fields': STRUCTURAL_NAMES,
        'structure_definitions': STRUCTURAL_DEFINITIONS,
        'IF_appendix': ['accepted_native_H2_moduli_MPa', 'mean_modulus_MPa', 'sample_SD_MPa',
                        'signed_relative_error', 'absolute_relative_error', 'mean_loss',
                        'target_hit_counts', 'scalar_qualification_max_relative_difference'],
        'NF_appendix': None, 'invalid_policy': 'No valid mechanical query was executed.'})
    preflight_copy = RUN / 'protocol/ORDINARY_CHATGPT_PREFLIGHT.json'
    shutil.copyfile(preflight, preflight_copy)
    write(REGISTERED, {'registered_utc': now(), 'pairs_per_target': pairs, 'planned_responses': 12 * pairs,
        'trials_in_initial_submission_order': dict(ids), 'initial_order': [trial for trial, _ in ids],
        'initial_prompts': prompts, 'template_sha256': sha(template),
        'preflight_sha256': sha(preflight_copy), 'targets_MPa': TARGETS,
        'target_check_private_sha256': sha(CATALOG_TARGET_CHECK),
        'catalog_sha256': sha(CATALOG), 'qualified_route_sha256': sha(ROUTE),
        'sources': {f'scripts/{name}.py': sha(REPO / f'scripts/{name}.py') for name in
                    ('v076_trials', 'v076_design', 'v076_cohorts', 'v076_evaluation', 'v076_analysis')},
        'allocation_seed': read(PROTOCOL)['allocation_seed'],
        'matching': 'Exact initial ID in stable trial ID order, then adjacent pairs sorted by primary loss, decreasing feasibility, and trial ID.',
        'allocation': 'Within each stable pair, one PCG64 bit determines which trial is IF.',
        'score_cap': .10, 'query_budget': 2, 'decision_budget': 3,
        'GP': GP, 'conventional_start': 'Each valid initial LLM choice. Invalid starts excluded as unavailable; all assigned LLM trials remain.',
        'parse': 'Exactly one JSON object, with one optional enclosing bare or JSON code fence. Exact keys and allowed values required.',
        'analysis': {'primary': 'Equal-weight target-stratified IF minus NF within-pair improvement in held-out all-attempt capped loss.',
                     'caps': [.05, .10, .20], 'randomization': 'Exact enumeration of within-pair label swaps.',
                     'strict': 'Three original responses, matching context, no unregistered turns or regeneration.',
                     'catalog_optimum': 'Hindsight diagnostic, partial if any configuration not evaluated.',
                     'rationale_tags': ['alignment', 'elongation', 'dispersion', 'load_transfer', 'target_correction',
                                        'retaining_a_design', 'response_to_measurement', 'unsupported_claim']},
        'precision': {'historical_between_pair_SD_percentage_points': 2.849,
                      'overall_pairs': 2 * pairs,
                      'approx_95pct_half_width_percentage_points_if_historical_SD_transfers':
                          2.849 * (2.201 if pairs == 6 else 2.365) / (2 * pairs) ** .5,
                      'assumption': 'Planning scale only. Historical generator-writing SD may not transfer. No power or equivalence claim.'},
    })


def verify_registration():
    registration = read(REGISTERED)
    if registration['catalog_sha256'] != sha(CATALOG) or registration['qualified_route_sha256'] != sha(ROUTE):
        raise ValueError('Frozen catalog or native route changed')
    digests = dict(registration['sources'])
    if CORRECTION.exists():
        correction = read(CORRECTION)
        path = 'scripts/v076_trials.py'
        if correction['experiment_sha256'] != sha(REGISTERED) or correction['original_source_sha256'] != digests[path]:
            raise ValueError('Documented axial correction does not reference the original source')
        digests[path] = correction['corrected_source_sha256']
    for name, digest in digests.items():
        if sha(REPO / name) != digest:
            raise ValueError(f'Frozen experiment logic changed: {name}')
    return registration


def parse_decision(body, allowed):
    stripped = body.strip()
    fence = re.fullmatch(r'\x60{3}(?:json)?\s*\n([\s\S]*?)\n\x60{3}', stripped, re.IGNORECASE)
    if fence:
        stripped = fence[1].strip()

    def reject_duplicate_keys(pairs):
        entries = dict(pairs)
        if len(pairs) != len(entries):
            raise ValueError('DUPLICATE_FIELD')
        return entries

    try:
        value = json.loads(stripped, object_pairs_hook=reject_duplicate_keys)
    except (ValueError, TypeError):
        return None, 'INVALID_JSON'
    if not isinstance(value, dict) or set(value) != {'configuration_id', 'rationale', 'expected_direction'}:
        return None, 'INVALID_FIELDS'
    if not all(isinstance(v, str) and v.strip() for v in value.values()):
        return None, 'INVALID_FIELD_VALUES'
    if value['configuration_id'] not in allowed:
        return None, 'UNKNOWN_CONFIGURATION'
    if value['expected_direction'] not in {'increase', 'decrease', 'similar'}:
        return None, 'INVALID_DIRECTION'
    competitors = (set(re.findall(r'\bD\d{2}\b', value['rationale'])) & set(allowed)) - {value['configuration_id']}
    if competitors and re.search(r'\bor\s+D\d{2}\b|\balternative(?:ly)?\s+D\d{2}\b',
                                 value['rationale'], re.I):
        return None, 'AMBIGUOUS_SELECTION'
    return value, 'VALID'


def conversation_id(url):
    part = urlsplit(url)
    match = re.fullmatch(r'/c/([a-f0-9-]{36})/?', part.path)
    if part.scheme != 'https' or part.netloc != 'chatgpt.com' or not match:
        raise ValueError('An observed ordinary ChatGPT standalone conversation URL is required')
    return match[1]


def trial_path(trial, name):
    if not re.fullmatch(r'V076_[AB]\d\d', trial):
        raise ValueError('Unknown trial ID')
    return TRIAL_ROOT / trial / name


def prompt_info(registration, trial, turn):
    target = registration['trials_in_initial_submission_order'][trial]
    if turn == 1:
        return registration['initial_prompts'][target]
    return read(trial_path(trial, f'PACKET_{turn}.json'))


def capture(trial, turn, capture_file, evidence_file, meta_file):
    registration = verify_registration()
    if FINAL.exists():
        raise ValueError('All decisions are frozen')
    expected = prompt_info(registration, trial, turn)
    meta = read(meta_file)
    identity = conversation_id(meta['observed_url'])
    if not meta['ordinary_chatgpt'] or meta['response_pending'] or meta['regenerated']:
        raise ValueError('Expected a finished original ordinary ChatGPT response')
    if meta['observed_user_turns'] != turn or meta['observed_assistant_turns'] != turn:
        raise ValueError('Observed chronology differs from the registered scientific turns')
    if turn > 1 and identity != read(trial_path(trial, 'DECISION_1.json'))['conversation_id']:
        raise ValueError('Continuation belongs to another conversation')
    if turn == 1:
        other = [read(path)['conversation_id'] for path in TRIAL_ROOT.glob('*/DECISION_1.json')]
        if identity in other:
            raise ValueError('Duplicate conversation identity')
    if sha(REPO / expected['path']) != expected['sha256'] or meta['submitted_prompt_sha256'] != expected['sha256']:
        raise ValueError('The exact submitted prompt differs from its frozen identity')
    decision_path = trial_path(trial, f'DECISION_{turn}.json')
    raw = trial_path(trial, f'RESPONSE_{turn}.txt')
    observed = trial_path(trial, f'OBSERVED_{turn}.txt')
    if any(path.exists() for path in (decision_path, raw, observed)):
        raise FileExistsError('Original capture already exists')
    decision, disposition = parse_decision(capture_file.read_text(encoding='utf-8-sig'), read(CATALOG)['entries'])
    raw.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(capture_file, raw)
    shutil.copyfile(evidence_file, observed)
    write(decision_path, {'trial_id': trial, 'turn': turn, 'decision': decision, 'status': disposition,
        'conversation_id': identity, 'original_capture_sha256': sha(raw), 'observed_evidence_sha256': sha(observed),
        'metadata': meta, 'recorded_utc': now(), 'researcher_repaired': False})
    print(trial, turn, disposition, decision['configuration_id'] if decision else None, flush=True)


def capture_batch(batch_file):
    """Ingest exact displayed messages and their separately observed browser metadata."""
    registration = verify_registration()
    records = read(batch_file)
    with TemporaryDirectory() as temp:
        staging = Path(temp)
        for item in records:
            trial, turn = item['trial'], item['turn']
            paths = [staging / name for name in ('response.txt', 'chronology.txt', 'metadata.json')]
            submission = prompt_info(registration, trial, turn)
            expected = (REPO / submission['path']).read_text(encoding='utf-8')
            if item['submitted_text'] != expected:
                raise ValueError(f'Browser submission text differs from frozen input: {trial}, {turn}')
            paths[0].write_bytes(item['response_text'].encode('utf-8'))
            paths[1].write_bytes(item['ui_evidence'].encode('utf-8'))
            write(paths[2], {**item['metadata'], 'submitted_prompt_sha256': submission['sha256']})
            capture(trial, turn, *paths)


def selected(trial, turn):
    record = read(trial_path(trial, f'DECISION_{turn}.json'))
    if record['original_capture_sha256'] != sha(trial_path(trial, f'RESPONSE_{turn}.txt')) or (
            record['observed_evidence_sha256'] != sha(trial_path(trial, f'OBSERVED_{turn}.txt'))):
        raise ValueError('Captured original evidence changed')
    return record['decision']['configuration_id'] if record['decision'] else None


def query(trial, turn, configuration):
    if turn not in (1, 2) or FINAL.exists():
        raise ValueError('Development query budget exhausted')
    report = trial_path(trial, f'PRIVATE_QUERY_{turn}.json')
    if report.exists():
        result = read(report)
        if result['configuration_id'] != configuration:
            raise ValueError('Previously queried design changed')
        return result
    result = cohort(configuration, 'development', 'logical_development_query')
    result['logical_queries'] = int(configuration is not None)
    write(report, result)
    return result


def allocate():
    registration = verify_registration()
    if PRE.exists() or ASSIGNMENT.exists():
        raise FileExistsError('Pretreatment data or assignment already frozen')
    chosen = {trial: selected(trial, 1) for trial in registration['initial_order']}
    results = {}
    for trial, cfg in chosen.items():
        target = registration['trials_in_initial_submission_order'][trial]
        outcome = query(trial, 1, cfg)
        results[trial] = {'target': target, 'configuration_id': cfg,
            'loss': outcome['scores'][target]['0.1']['mean_loss'], 'structural_feasible': outcome['structural_feasible'],
            'decision_sha256': sha(trial_path(trial, 'DECISION_1.json')),
            'private_query_sha256': sha(trial_path(trial, 'PRIVATE_QUERY_1.json'))}
    write(PRE, results)
    pairs = match_allocate(results, TARGETS, registration['allocation_seed'])
    arms = {pair[arm]: arm for pair in pairs for arm in ('IF', 'NF')}
    write(ASSIGNMENT, {'frozen_utc': now(), 'pretreatment_sha256': sha(PRE),
                       'pairs': pairs, 'arms': arms})


def packet_text(target, turn, arm, result, parameters, structural_rows, route_diagnostics):
    configuration = result['configuration_id']
    intro = f'Continue your same design task. The target remains {TARGETS[target]} MPa under the original model and objective.'
    if configuration is None:
        body = 'No valid mechanical query was executed. Use the original catalog for your next decision.'
    else:
        structural = {'configuration_id': configuration, 'parameters': parameters,
            'geometry_attempts': len(result['attempts']), 'structurally_feasible': result['structural_feasible'],
            'exact_composition_count': result['exact_composition'],
            'measured_geometry_means': compact_structures(structural_rows)}
        body = 'Development geometry from your choice:\n' + json.dumps(structural, indent=2, sort_keys=True)
        body += '\n' + STRUCTURAL_DEFINITIONS
    if arm == 'IF' and configuration is not None:
        score = result['scores'][target]['0.1']
        table = {'accepted_native_H2_moduli_MPa': [rounded(r['apparent_modulus_MPa']) for r in result['attempts']],
            'accepted': score['accepted'], 'mean_modulus_MPa': rounded(score['mean_MPa']),
            'sample_SD_MPa': rounded(score['sample_SD_MPa']), 'mean_loss': rounded(score['mean_loss']),
            'signed_relative_error': list(map(rounded, score['signed_relative_error'])),
            'absolute_relative_error': list(map(rounded, score['absolute_relative_error'])),
            'target_hit_counts': score['hits'],
            'scalar_qualification_max_relative_difference': route_diagnostics}
        body += '\n\nMeasured development mechanics (null means no accepted measurement):\n'
        body += json.dumps(table, indent=2, sort_keys=True)
    return '\n\n'.join((intro, body, CONTINUATION[turn], SCHEMA))


def prepare_packet(trial, turn):
    registration = verify_registration()
    if turn not in CONTINUATION or FINAL.exists():
        raise ValueError('No remaining registered continuation')
    template = PACKETS / 'CONTINUATION_SCHEMA.json'
    if sha(template) != registration['template_sha256']:
        raise ValueError('Continuation schema changed')
    target = registration['trials_in_initial_submission_order'][trial]
    assignment = read(ASSIGNMENT)
    if assignment['pretreatment_sha256'] != sha(PRE):
        raise ValueError('Pretreatment data changed')
    arm = assignment['arms'][trial]
    previous = turn - 1
    configuration = selected(trial, previous)
    result = query(trial, previous, configuration)
    catalog = read(CATALOG)['entries']
    geometry_dir = RUN / 'development_mechanics/geometry'
    geometry = (read(geometry_dir / configuration / f'seed_{seed}.json') for seed in SEEDS['development']) if configuration else ()
    structures = [metric_values(row) for row in geometry if row.get('array_sha256')]
    differences = [row['relative_difference'] for row in read(ROUTE)['comparisons'].values()
                   if row['relative_difference'] is not None]
    diagnostics = max(differences) if differences else None
    path = trial_path(trial, f'PROMPT_{turn}.txt')
    received = packet_text(target, turn, arm, result, catalog[configuration]['parameters'] if configuration else None,
                           structures, diagnostics)
    nf = packet_text(target, turn, 'NF', result, catalog[configuration]['parameters'] if configuration else None,
                     structures, diagnostics)
    # Shared text is verified exactly, after removing the documented IF appendix.
    visible = re.sub(r'\n\nMeasured development mechanics \(null means no accepted measurement\):\n[\s\S]*?(?=\n\n(?:Select|Commit))', '', received)
    if visible != nf or any(str(seed) in re.findall(r'\b\d{4}\b', received) for seed in SEEDS['heldout']):
        raise ValueError('Unexpected information in continuation')
    text_file(path, received)
    write(trial_path(trial, f'PACKET_{turn}.json'), {'arm': arm, 'trial': trial, 'turn': turn,
        'path': rel(path), 'sha256': sha(path), 'base_matches_NF': True,
        'query_sha256': sha(trial_path(trial, f'PRIVATE_QUERY_{previous}.json'))})


def conventional():
    registration = verify_registration()
    if CONVENTIONAL.exists() or FINAL.exists():
        raise FileExistsError('Conventional decisions already frozen')
    initial = {trial: selected(trial, 1) for trial in registration['initial_order']}
    outputs = []
    for trial, configuration in initial.items():
        if configuration is None:
            continue
        target = registration['trials_in_initial_submission_order'][trial]
        for method in ('random', 'model_based'):
            queries = []
            start = perf_counter()

            def fetch(name):
                if len(queries) >= 2:
                    raise RuntimeError('Conventional query budget exhausted')
                outcome = cohort(name, 'development', 'logical_development_query')
                queries.append(outcome)
                return outcome['scores'][target]['0.1']['mean_loss']

            decision = trajectory(method, configuration, trial, fetch)
            decision.update(target=target, development_queries=queries, elapsed_with_queries_seconds=perf_counter() - start)
            outputs.append(decision)
            write(CONVENTIONAL.with_name('IN_PROGRESS.json'), outputs)
    write(CONVENTIONAL, {'frozen_utc': now(), 'trials': outputs,
        'unavailable_starts': [trial for trial, cfg in initial.items() if cfg is None]})
    interim = CONVENTIONAL.with_name('IN_PROGRESS.json')
    if interim.exists():
        interim.unlink()


def freeze():
    registration = verify_registration()
    if FINAL.exists():
        raise FileExistsError('Final decisions already frozen')
    dispositions = []
    files = [REGISTERED, ASSIGNMENT, CONVENTIONAL, PRE]
    if CORRECTION.exists():
        files.append(CORRECTION)
    for trial in registration['initial_order']:
        for turn in (1, 2, 3):
            paths = [
                trial_path(trial, f'DECISION_{turn}.json'), trial_path(trial, f'RESPONSE_{turn}.txt'),
                trial_path(trial, f'OBSERVED_{turn}.txt')]
            if turn > 1:
                paths.extend([trial_path(trial, f'PACKET_{turn}.json'), trial_path(trial, f'PROMPT_{turn}.txt')])
            if turn < 3:
                paths.append(trial_path(trial, f'PRIVATE_QUERY_{turn}.json'))
            files.extend(paths)
            dispositions.append({'trial': trial, 'turn': turn, 'configuration_id': selected(trial, turn)})
    write(FINAL, {'frozen_utc': now(), 'catalog_sha256': sha(CATALOG),
                  'decision_files': {rel(path): sha(path) for path in files},
                  'llm_decisions': dispositions})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='job', required=True)
    commands.add_parser('register').add_argument('preflight', type=Path)
    cap = commands.add_parser('capture')
    cap.add_argument('trial')
    cap.add_argument('turn', type=int, choices=(1, 2, 3))
    for name in ('response', 'evidence', 'meta'):
        cap.add_argument(name, type=Path)
    commands.add_parser('capture-batch').add_argument('batch_file', type=Path)
    pkt = commands.add_parser('packet')
    pkt.add_argument('trial')
    pkt.add_argument('turn', type=int, choices=(2, 3))
    for action in ('allocate', 'conventional', 'freeze'):
        commands.add_parser(action)
    args = vars(parser.parse_args())
    action = args.pop('job')
    if action == 'capture':
        capture(args['trial'], args['turn'], args['response'], args['evidence'], args['meta'])
    elif action == 'packet':
        prepare_packet(**args)
    else:
        globals()[action.replace('-', '_')](**args)
