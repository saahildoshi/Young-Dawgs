"""Run conventional visible-descriptor calibration under matched and exhaustive budgets."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

from scripts.v077_geometry import stable_candidates
from scripts.v077_optimizers import features, posterior
from scripts.v078_sources import DOC, REPO, RUN, now, read, sha, write
from scripts.v078_structure import PROTOCOL, SHARED, run_candidate, verify
from scripts.v078_transfer import LOCK, adapter_path


PLAN = SHARED / 'CALIBRATION_POLICY_FROZEN.json'
MATCHED = SHARED / 'MATCHED_CONVENTIONAL_SELECTIONS_FROZEN.json'
EXTENDED = SHARED / 'EXTENDED_CONVENTIONAL_SELECTIONS_FROZEN.json'
QUALIFIED = SHARED / 'ADAPTER_QUALIFICATION.json'


def register():
    if PLAN.exists():
        raise FileExistsError('Conventional calibration already registered')
    verify()
    catalog = stable_candidates()
    write(PLAN, {
        'frozen_utc': now(), 'structural_protocol_sha256': sha(PROTOCOL),
        'source_sha256': sha(__file__), 'adapter_sha256': read(LOCK)['families']['F1']['sha256'],
        'common_start': 'F00', 'catalog': catalog, 'matched_total_opportunities': 3, 'extended_total_opportunities': len(catalog),
        'strategy': 'Fixed inherited five-feature squared-exponential GP, normalization visible loss / 20, lower-confidence-bound proposal.',
        'exploration_weights': [1.10, .75], 'proposal_ties': 'round acquisition to 12 decimals, then configuration ID',
        'extended_strategy': 'Exhaust all sixteen pre-existing catalog settings, reusing the first three observations.',
        'selection': 'Lowest all-attempt visible loss among eligible candidates, earliest evaluation wins ties. Preserve failed opportunities and fallbacks.',
        'budget_scope': 'One candidate has four external descriptive evaluations. Replays and internal generator proposals are separately accounted for.',
    })


def plan():
    state = read(PLAN)
    if sha(__file__) != state['source_sha256'] or sha(PROTOCOL) != state['structural_protocol_sha256']:
        raise ValueError('Frozen conventional calibration identity changed')
    return state


def selection(field, condition, cfg, params, details, case):
    src = adapter_path('F1')
    return {'field': field, 'condition': condition, 'representation': cfg, 'parameters': params,
            'source_sha256': sha(src), 'source_path': src.relative_to(REPO).as_posix(),
            'development_case': case, 'development_eligible': details['eligible'],
            'eligible_selection': details['eligible'] or condition == 'A',
            'development_visible_loss': details['visible_loss']}


def pick(ordered):
    eligible = [record for record in ordered if record['eligible']]
    return min(eligible, key=lambda item: item['visible_loss']) if eligible else None


def field_calibration(field, mode):
    start = perf_counter()
    state = plan()
    configs = state['catalog']
    counts = read(PROTOCOL)['selection_inputs'][field]['counts']

    def evaluate(cfg, partition='development'):
        parameters = configs[cfg] | {'phase_counts': counts}
        folder = RUN / 'development_geometry' / field / f'{partition}_{cfg}'
        details = run_candidate(adapter_path('F1'), parameters, field, folder, partition)
        print(f'{field} {cfg} {partition}: {details["accepted"]}/{details["attempted"]}; loss {details["visible_loss"]:.4f}', flush=True)
        return {'candidate': cfg, 'parameters': parameters, 'eligible': details['eligible'],
                'visible_loss': details['visible_loss'], 'summary_path': (folder / 'SUMMARY.json').relative_to(REPO).as_posix(),
                'summary_sha256': sha(folder / 'SUMMARY.json')}

    if mode == 'qualification':
        return field, evaluate('F00', 'qualification')
    if mode == 'matched':
        queries = [evaluate('F00')]
        points = features({cfg: {'parameters': value} for cfg, value in configs.items()})
        for weight in state['exploration_weights']:
            observations = {row['candidate']: {'loss': row['visible_loss'] / 20.} for row in queries}
            prediction = posterior(points, observations)
            rest = prediction.keys() - observations.keys()
            picked = min(rest, key=lambda c: (round(prediction[c][0] - weight * prediction[c][1], 12), c))
            queries.append(evaluate(picked))
    else:
        queries = read(MATCHED)['trajectories'][field]['evaluations'].copy()
        visited = {r['candidate'] for r in queries}
        for cfg in sorted(configs.keys() - visited):
            queries.append(evaluate(cfg))
    initial = queries[0]
    chosen = pick(queries)
    condition = 'B' if mode == 'matched' else 'B_EXTENDED'
    decision = (
        selection(field, condition, chosen['candidate'], chosen['parameters'], chosen, chosen['summary_path'])
        if chosen else {'field': field, 'condition': condition, 'eligible_selection': False,
                        'status': 'NO_ELIGIBLE_CANDIDATE'}
    )
    return field, {
        'queries': len(queries), 'evaluations': queries, 'selected': decision, 'elapsed_seconds': perf_counter() - start,
        'A': selection(field, 'A', 'F00', initial['parameters'], initial, initial['summary_path']),
    }


def execute(mode):
    destination = {'qualification': QUALIFIED, 'matched': MATCHED, 'extended': EXTENDED}[mode]
    if destination.exists():
        raise FileExistsError('Conventional stage already sealed')
    fields = verify()['selection_inputs']
    with ProcessPoolExecutor(max_workers=min(len(fields), 4)) as pool:
        results = dict(pool.map(field_calibration, fields, [mode] * len(fields)))
    write(destination, {'recorded_utc': now(), 'policy_sha256': sha(PLAN), 'trajectories': results})
    if mode == 'extended':
        lines = ['# Conventional structural parameter calibration', '',
                 'The matched comparison used the shared baseline and two GP-selected proposals. Extended calibration evaluated all sixteen inherited parameter settings. Selection used visible development losses and the registered feasibility rule.', '',
                 '| Field | A baseline loss | Matched B choice | Matched B loss | Extended B choice | Extended B loss |',
                 '| --- | ---: | --- | ---: | --- | ---: |']
        for ref, rows in read(MATCHED)['trajectories'].items():
            a = rows['A']['development_visible_loss']
            b, ext = rows['selected'], results[ref]['selected']
            fmt = lambda r: f"{r['development_visible_loss']:.4f}" if 'development_visible_loss' in r else 'Unavailable'
            lines.append(f"| {ref} | {a:.4f} | {b.get('representation', 'Unavailable')} | {fmt(b)} | {ext.get('representation', 'Unavailable')} | {fmt(ext)} |")
        lines.extend(('', 'All candidate attempts and failed outputs remain under the development partition. Model interactions, internal candidate generation and external descriptor opportunities have separate accounting.'))
        (DOC / 'V0_7_8_CONVENTIONAL_STRUCTURAL_CALIBRATION.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('register', 'qualification', 'matched', 'extended'))
    args = parser.parse_args()
    if args.mode == 'register':
        register()
    else:
        execute(args.mode)
