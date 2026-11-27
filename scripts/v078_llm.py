"""Register, capture and evaluate original standalone ChatGPT generator adaptations."""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
from statistics import mean
import subprocess
import sys
from urllib.parse import urlparse

from scripts.v078_calibration import EXTENDED, MATCHED, PLAN, pick
from scripts.v078_sources import REPO, RUN, now, read, sha, write
from scripts.v078_structure import DECISIONS, FAILURE_CAP, PROTOCOL, RUNTIME_LIMIT, SEED_FILE, run_candidate, verify
from scripts.v078_transfer import LOCK, adapter_path


TRIALS = RUN / 'llm_adaptation'
CAPTURE = RUN / 'conversation_capture'
REGISTER = TRIALS / 'TRIALS_FROZEN.json'
CHAT_ID = re.compile(r'/c/([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})/?')
CODEBLOCK = re.compile(r'(?ms)^[ \t]*\x60{3}(?:python|py)?[ \t]*\n(.*?)^[ \t]*\x60{3}[ \t]*$')
ALLOWED_IMPORTS = {
    'numpy', 'numpy.random', 'scipy.ndimage', 'scipy.spatial', 'scipy.special',
    'scipy.spatial.distance', 'skimage.draw', 'skimage.measure',
    'math', 'collections', 'itertools', 'functools',
}
ALLOWED_FROM = ALLOWED_IMPORTS | {'scipy', 'skimage'}
DISALLOWED_ATTRIBUTES = {
    'ctypeslib', 'ctypes', 'memmap', 'load', 'save', 'savez', 'savez_compressed',
    'loadtxt', 'savetxt', 'fromfile', 'tofile', 'frombuffer', 'open', 'read', 'write',
    'urlopen', 'request', 'system', 'popen', 'seed', 'NpzFile', 'DataSource', 'f2py',
    'code', 'frame', 'getframe', 'gi_frame', 'cr_frame', 'ag_frame', 'f_locals', 'f_globals',
}
DISALLOWED_NAMES = {
    'open', 'eval', 'exec', 'compile', '__import__', 'getattr', 'setattr', 'vars', 'dir',
    'globals', 'locals', 'input', 'breakpoint', 'input', 'help', 'memoryview',
}


def rel(path):
    return path.relative_to(REPO).as_posix()


def audit(source):
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f'SYNTAX_ERROR_LINE_{error.lineno}']
    failures = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(item.name not in ALLOWED_IMPORTS for item in node.names):
            failures.append('UNAPPROVED_IMPORT')
        if isinstance(node, ast.ImportFrom) and (node.level or node.module not in ALLOWED_FROM or
            any(item.name == '*' or item.name in DISALLOWED_ATTRIBUTES or item.name.startswith('__') for item in node.names)):
            failures.append('UNAPPROVED_IMPORTED_MEMBER')
        if isinstance(node, ast.Attribute) and (node.attr.startswith('__') or node.attr in DISALLOWED_ATTRIBUTES):
            failures.append('PROHIBITED_EXTERNAL_OR_DYNAMIC_ATTRIBUTE')
        if isinstance(node, ast.Name) and (node.id in DISALLOWED_NAMES or node.id.startswith('__')):
            failures.append('PROHIBITED_EXTERNAL_OR_DYNAMIC_NAME')
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            failures.append('GLOBAL_MUTATION')
        if isinstance(node, ast.Constant) and isinstance(node.value, (bytes, str)) and len(node.value) > 1200:
            failures.append('LONG_EMBEDDED_PAYLOAD')
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.FunctionDef) and not node.decorator_list and all(
            not isinstance(n, ast.Call) for arg in (node.args, node.returns) if arg is not None for n in ast.walk(arg)
        ):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and len(list(ast.walk(node.value))) < 500:
            try:
                ast.literal_eval(node.value)
            except (ValueError, TypeError):
                pass
            else:
                continue
        failures.append('EXECUTABLE_OR_OVERSIZED_MODULE_SCOPE')
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'generate_microstructure']
    if len(functions) != 1 or [arg.arg for arg in functions[0].args.args] != ['seed', 'parameters']:
        failures.append('INTERFACE')
    if not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'default_rng'
               and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == 'seed' for n in ast.walk(tree)):
        failures.append('NO_LOCAL_DEFAULT_RNG_WITH_SEED')
    return sorted(set(failures))


def prompt_path(trial, turn):
    return TRIALS / trial / f'PROMPT_{turn}.txt'


def capture_path(trial, turn):
    return CAPTURE / trial / f'TURN_{turn}.json'


def source_path(trial, turn):
    return TRIALS / trial / f'generator_r{turn - 1}.py'


def eval_path(trial, turn):
    return TRIALS / trial / f'DEVELOPMENT_R{turn - 1}.json'


def register():
    if REGISTER.exists():
        raise FileExistsError('Genuine adaptation schedule already registered')
    protocol = verify()
    matched = read(MATCHED)
    adapter = adapter_path('F1')
    assert sha(adapter) == read(LOCK)['families']['F1']['sha256']
    source = adapter.read_text(encoding='utf-8')
    trials = {}
    for repetition in (1, 2):
        for field, inputs in protocol['selection_inputs'].items():
            trial = f'V078_{field}_C{repetition}'
            body = f"""Controlled stochastic microstructure reconstruction. Field {field}. Work from the numerical information below and the shared starting module. Return a complete Python module in one python code block.

Target is a native 256 x 256 finite transverse C/PEEK section. By label, 0 = matrix, 1 = carbon fiber cross-section, and 2 = void. The cross-section annotations use approximate circles for fiber and thresholding for void. Dimensions are in image pixels. We want a stochastic family of plausible new structures, with no learned or embedded target image representation.

Exact phase_counts: {json.dumps(inputs['counts'], sort_keys=True)}
Visible target descriptor values: {json.dumps(inputs['visible_target'], sort_keys=True)}
Visible normalization scales: {json.dumps(protocol['visible_scales'], sort_keys=True)}
Hard component rules: {json.dumps(inputs['hard_bounds'], sort_keys=True)}

Count connected regions using four neighbors. Complete regions exclude those touching the crop edge. Equivalent diameter is the same-area circle diameter. Nearest-neighbor distance uses complete component centroids. S2_x_minus_y_8 is the difference between finite unwrapped fiber-pair occupancy over horizontal and vertical pixel separation 8. The development loss averages absolute normalized errors over the defined target descriptors. The solid domain must be one edge-connected component spanning both axes. The evaluator checks spread across realizations.

Use generate_microstructure(seed, parameters). parameters will contain phase_counts with string phase IDs. Return an ndarray with dtype uint8, only native labels and the exact prescribed counts. Use a local np.random.default_rng(seed), deterministic replay, finite boundaries and genuine changes across seeds. Use bounded generation at most 12 packing candidates and 24 void field candidates, with at most 22,000 placement proposals per packing. Runtime per realization must be below 90 seconds. Allow NumPy, scipy.ndimage, scipy.spatial and scipy.special, skimage.draw and skimage.measure, math, collections, itertools and functools. Keep module scope limited to imports, literal constants and function definitions. Avoid tool use, files, network, APIs, system calls, subprocesses, embedded masks, external evaluation, mechanical modeling, execution at import or knowledge of evaluation seeds.

You may modify the generative representation and parameters. One scheduled structural feedback revision follows this first adaptation. Answer with only the full module in one code block.

Shared composition-conditioned starting module follows.

{source.rstrip()}"""
            path = prompt_path(trial, 1)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding='utf-8', newline='\n')
            trials[trial] = {'field': field, 'independent_repetition': repetition, 'initial_prompt_sha256': sha(path)}
    write(REGISTER, {
        'frozen_utc': now(), 'structural_protocol_sha256': sha(PROTOCOL), 'adaptation_code_sha256': sha(__file__),
        'adapter_source_sha256': sha(adapter), 'calibration_policy_sha256': sha(PLAN), 'matched_selections_sha256': sha(MATCHED),
        'trials': trials, 'dispatch_order': list(trials), 'planned_conversations': len(trials), 'planned_responses': 2 * len(trials),
        'opportunities_per_trajectory': 3, 'common_baseline': 'F00',
        'model_route': {'ordinary_chat': True, 'visible_model': 'GPT-6.2', 'visible_effort': 'High',
                        'standalone': True, 'account_settings_changed': False},
        'observed_preflight': 'On ChatGPT standalone home, Chat pressed, GPT-6.2 checked and High effort selected. One access-options notice appeared; usage menu displayed 70% 5-hour and 17% weekly remaining. Actual route and failures are recorded per turn.',
        'input_policy': 'Numeric visible descriptors and counts with original shared source. No microscopy image, target array, withheld result, seed identities or mechanical response is supplied.',
        'same_conversation': 'First adaptation and scheduled structural revision must be in the same original canonical /c/ thread.',
        'backend_context': 'Chat project excluded. Unobserved account context and backend checkpoint are not independently verifiable.',
        'stop_policy': 'No replacement chats, repair prompts or added turns. Retain invalid source and transport/execution failures.',
    })


def registered():
    plan = read(REGISTER)
    if sha(PROTOCOL) != plan['structural_protocol_sha256'] or sha(__file__) != plan['adaptation_code_sha256']:
        raise ValueError('Frozen adaptation identity changed')
    return plan


def prompts(turn):
    plan = registered()
    records = []
    for trial in plan['dispatch_order']:
        if capture_path(trial, turn).exists() or not prompt_path(trial, turn).exists():
            continue
        path = prompt_path(trial, turn)
        prior = read(capture_path(trial, 1)) if turn == 2 else None
        packet = read(TRIALS / trial / 'FEEDBACK_PACKET.json') if turn == 2 else None
        expected = packet['prompt_sha256'] if packet else plan['trials'][trial]['initial_prompt_sha256']
        if sha(path) != expected:
            raise ValueError('Scheduled prompt changed')
        records.append({'trial': trial, 'turn': turn, 'prompt': path.read_text(encoding='utf-8'), 'prompt_sha256': expected,
                        'original_observed_url': prior['observed_url'] if prior else None,
                        'previous_assistant_markdown_sha256': prior['response_sha256'] if prior else None,
                        'previous_prompt': prior['visible_prompt_text'] if prior else None})
    return records


def capture(records):
    plan = registered()
    # Validate all identities before writing a batch.
    existing = {read(p)['conversation_id']: p.parent.name for p in CAPTURE.glob('*/TURN_1.json')}
    batch_turns = set()
    checked = []
    for record in records:
        trial, turn = record['trial'], record['turn']
        if trial not in plan['trials'] or turn not in (1, 2) or capture_path(trial, turn).exists() or (trial, turn) in batch_turns:
            raise ValueError('Unknown or previously captured scientific turn')
        batch_turns.add((trial, turn))
        packet = prompt_path(trial, turn)
        canonical = packet.read_text(encoding='utf-8')
        history, route = record['history_user_count'], record['history_assistant_count']
        if record['pending'] or record['regenerated'] or history != turn or route != turn:
            raise ValueError('Unexpected scientific turn count or unsettled response')
        observed = urlparse(record['observed_url'])
        chat = CHAT_ID.fullmatch(observed.path)
        if observed.scheme != 'https' or observed.hostname != 'chatgpt.com' or not chat:
            raise ValueError('Observed chat is outside registered ordinary standalone route')
        conversation_id = chat.group(1)
        if turn == 1 and conversation_id in existing and existing[conversation_id] != trial:
            raise ValueError('Initial conversation ID already used')
        existing[conversation_id] = trial
        if turn == 2 and read(capture_path(trial, 1))['conversation_id'] != conversation_id:
            raise ValueError('Same original conversation required for revision')
        if record['visible_prompt_text'] != canonical or record['submitted_prompt_sha256'] != sha(packet):
            raise ValueError('Posted prompt differs from registered bytes')
        if record['visible_model'] != plan['model_route']['visible_model'] or record['visible_effort'] != plan['model_route']['visible_effort']:
            raise ValueError('Model or effort differs from registered route')
        result = record['assistant_markdown']
        if not isinstance(result, str) or not result.strip():
            raise ValueError('Original assistant markup missing')
        blocks = CODEBLOCK.findall(result.replace('\r\n', '\n'))
        code = blocks[0] if len(blocks) == 1 else None
        failures = audit(code) if code else ['NOT_EXACTLY_ONE_COMPLETE_PYTHON_CODE_BLOCK']
        checked.append((trial, turn, record | {'conversation_id': conversation_id, 'response_sha256': hashlib.sha256(
            result.encode('utf-8')).hexdigest(), 'ordinary_chatgpt': True}, code, failures))
    for trial, turn, record, code, failures in checked:
        output = source_path(trial, turn)
        if code is not None:
            output.write_text(code, encoding='utf-8', newline='\n')
        write(capture_path(trial, turn), record | {'generator_sha256': sha(output) if code else None,
                                                  'static_audit_failures': failures, 'researcher_repair': False})
    print(f'Captured {len(checked)} original ordinary ChatGPT responses', flush=True)


def feedback(trial, row):
    path = eval_path(trial, 1)
    packet = {
        'phase_and_geometry_eligible': row['accepted'], 'development_realizations_attempted': row['attempted'],
        'mean_visible_loss_including_failures': row['visible_loss'],
        'observed_visible_values': {
            key: mean(v) if (v := [x['visible'][key] for x in row['rows']
                                   if x.get('visible', {}).get(key) is not None]) else None
            for key in read(PROTOCOL)['visible_scales']
        },
        'observed_native_counts': [r['observed_counts'] for r in row['rows'] if 'observed_counts' in r],
        'generation_seconds': [r['generator_seconds'] for r in row['rows'] if 'generator_seconds' in r],
        'failure_messages': [r['failures'] for r in row['rows'] if r['failures']],
    }
    text = (
        'Registered structural feedback for your immediately preceding generator. Use only this actual structural '
        'development evidence, the original visible targets, and the same interface and constraints. Return the complete '
        'revised module in one python code block. This is the single scheduled revision.\n\n'
        + json.dumps(packet, indent=2, sort_keys=True)
    )
    body = prompt_path(trial, 2)
    body.write_text(text, encoding='utf-8', newline='\n')
    write(TRIALS / trial / 'FEEDBACK_PACKET.json', {'development_record_sha256': sha(path), 'prompt_sha256': sha(body),
                                                   'computed_utc': now(), 'data': packet})


def evaluate_one(trial, turn, protocol):
    output = eval_path(trial, turn)
    if output.exists():
        result = read(output)
        if turn == 1 and not prompt_path(trial, 2).exists():
            feedback(trial, result)
        return
    receipt = read(capture_path(trial, turn))
    base = read(MATCHED)['trajectories'][protocol['trials'][trial]['field']]['A']
    params = {'phase_counts': base['parameters']['phase_counts']}
    source = source_path(trial, turn)
    result_dir = TRIALS / trial / f'development_geometry_r{turn - 1}'
    errors = receipt['static_audit_failures']
    log = output.with_suffix('.log')
    if not errors:
        if sha(source) != receipt['generator_sha256'] or audit(source.read_text(encoding='utf-8')):
            raise ValueError('Observed module no longer matches its audit')
        timeout = len(read(SEED_FILE)['development']) * (2 * RUNTIME_LIMIT + 10.) + 20.
        with log.open('w', encoding='utf-8') as handle:
            cmd = [sys.executable, '-m', 'scripts.v078_llm', 'worker', trial, str(turn)]
            try:
                worker = subprocess.run(cmd, cwd=REPO, timeout=timeout, stdout=handle, stderr=subprocess.STDOUT, check=False)
            except subprocess.TimeoutExpired:
                errors = ['BOUNDED_MODULE_TIMEOUT']
            else:
                if worker.returncode or not (result_dir / 'SUMMARY.json').is_file():
                    errors = [f'WORKER_FAILED_{worker.returncode}']
    seeds = read(SEED_FILE)['development']
    if errors:
        retained = [read(result_dir / f'seed_{seed}.json') for seed in seeds if (result_dir / f'seed_{seed}.json').is_file()]
        rows = retained + [{'status': 'FAILED', 'visible_loss': FAILURE_CAP, 'failures': errors}
                           for _ in range(len(seeds) - len(retained))]
        result = {'eligible': False, 'accepted': sum(r['status'] == 'ELIGIBLE' for r in retained),
                  'attempted': len(seeds), 'visible_loss': mean(row['visible_loss'] for row in rows),
                  'rows': rows, 'failure': errors}
    else:
        result = read(result_dir / 'SUMMARY.json')
    result.update(parameters=params, receipt_sha256=sha(capture_path(trial, turn)),
                  candidate=f'r{turn - 1}', generator_sha256=receipt['generator_sha256'])
    write(output, result)
    if turn == 1:
        feedback(trial, result)
    print(trial, turn, result['accepted'], result['visible_loss'], flush=True)


def evaluate(turn):
    plan = registered()
    trials = [trial for trial in plan['dispatch_order'] if capture_path(trial, turn).exists()]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda trial: evaluate_one(trial, turn, plan), trials))


def worker(trial, turn):
    plan = registered()
    field = plan['trials'][trial]['field']
    src = source_path(trial, turn)
    rcpt = read(capture_path(trial, turn))
    if rcpt['static_audit_failures'] or sha(src) != rcpt['generator_sha256']:
        raise ValueError('Captured code failed the frozen execution audit')
    params = {'phase_counts': read(PROTOCOL)['selection_inputs'][field]['counts']}
    out = TRIALS / trial / f'development_geometry_r{turn - 1}'
    run_candidate(src, params, field, out, 'development')


def seal():
    if DECISIONS.exists():
        raise FileExistsError('Representation decisions already sealed')
    plan = registered()
    matches = read(MATCHED)['trajectories']
    ext = read(EXTENDED)['trajectories']
    final = []
    sources = {rel(p): sha(p) for p in (MATCHED, EXTENDED, REGISTER, PROTOCOL, SEED_FILE)}
    for field, item in matches.items():
        final.extend((item['A'], item['selected'], ext[field]['selected']))
    for trial in plan['dispatch_order']:
        field = plan['trials'][trial]['field']
        baseline = matches[field]['A']
        candidates = [{'candidate': 'F00', 'eligible': baseline['development_eligible'],
                       'visible_loss': baseline['development_visible_loss']}]
        for turn in (1, 2):
            path = eval_path(trial, turn)
            capture_file = capture_path(trial, turn)
            item = read(path)
            if item['receipt_sha256'] != sha(capture_file):
                raise ValueError('Developer evaluation receipt differs from original')
            sources[rel(path)] = sha(path)
            sources[rel(capture_file)] = sha(capture_file)
            candidates.append(item)
        picked = pick(candidates)
        if picked is None:
            row = {'field': field, 'condition': 'C', 'eligible_selection': False, 'status': 'NO_ELIGIBLE_CANDIDATE'}
        elif picked['candidate'] == 'F00':
            row = baseline | {'condition': 'C', 'status': 'BASELINE_RETAINED'}
        else:
            turn = 1 if picked['candidate'] == 'r0' else 2
            path = source_path(trial, turn)
            if sha(path) != picked['generator_sha256']:
                raise ValueError('Candidate differs from captured source')
            row = {'field': field, 'condition': 'C', 'eligible_selection': True, 'representation': picked['candidate'],
                   'source_sha256': sha(path), 'source_path': rel(path), 'parameters': picked['parameters'],
                   'development_visible_loss': picked['visible_loss'], 'status': 'ADAPTED_CANDIDATE_SELECTED'}
        final.append(row | {'trial': trial, 'opportunities': [r['candidate'] for r in candidates]})
    write(DECISIONS, {'frozen_utc': now(), 'structural_protocol_sha256': sha(PROTOCOL), 'decision_inputs': sources,
                      'selections': final, 'selection_blinding': 'Visible development outcomes only.'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('register', 'evaluate', 'worker', 'seal'))
    parser.add_argument('part', nargs='?')
    parser.add_argument('turn', nargs='?', type=int)
    args = parser.parse_args()
    if args.stage == 'evaluate':
        evaluate(int(args.part))
    elif args.stage == 'worker':
        worker(args.part, args.turn)
    else:
        globals()[args.stage]()
