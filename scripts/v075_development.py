"""Report observed pretreatment evidence before the matched assignment."""
from math import ceil
from statistics import mean

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from PIL import Image

from scripts.v070_protocol import read, sha, write
from scripts.v073_analysis import csv_table
from scripts.v075_design import target_error
from scripts.v075_protocol import DOC, REFERENCE, REPO, RUN, TRIALS


def optional(path):
    return read(path) if path.is_file() else {}


def evidence():
    inventory, attempts, curves = [], [], []
    seeds_path = RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json'
    development = read(seeds_path)['development']
    sources = {seeds_path.relative_to(REPO).as_posix(): sha(seeds_path)}
    for trial in TRIALS:
        folder = RUN / 'llm_trials' / trial
        structure_path = RUN / 'structures' / trial / 'r0/development/SUMMARY.json'
        campaign_path = RUN / 'mechanical_campaigns' / f'{trial}_r0_development_H1.json'
        tracked = [folder / 'SUBMISSION_r0.json', folder / 'RECEIPT_r0.json',
                   structure_path, campaign_path]
        sub, receipt, structure, campaign = map(optional, tracked)
        for path in tracked:
            if path.is_file():
                sources[path.relative_to(REPO).as_posix()] = sha(path)
        accepted = []
        for case in campaign.get('cases', []):
            seed = case['seed']
            assert seed in development
            row = next(item for item in structure['rows'] if item['seed'] == seed)
            value = case['apparent_modulus_MPa']
            attempts.append({**case, 'generation_status': row['status'],
                'exact_composition': row.get('phase_counts') == {'1': 44805, '5': 20731},
                'deterministic': row.get('deterministic'), 'target_error': target_error(value)})
            if case['status'] != 'ACCEPTED_NATIVE_RESULT':
                assert value is None
                continue
            result_path = RUN / 'mechanical_response' / f'{trial}_r0_development_{seed}_H1_attempt001.json'
            result = read(result_path)
            assert result['accepted'] and all(result['checks'].values())
            assert result['effective_modulus_MPa'] == value
            assert result['native_result_sha256'] == case['native_RST_sha256']
            assert len(result['engineering_strains']) == len(result['nominal_stresses_MPa']) == 5
            sources[result_path.relative_to(REPO).as_posix()] = sha(result_path)
            accepted.append(value)
            for i, (strain, stress) in enumerate(zip(result['engineering_strains'],
                                                     result['nominal_stresses_MPa']), 1):
                curves.append({'trial_id': trial, 'seed': seed, 'checkpoint': i,
                    'engineering_compression': strain, 'nominal_compression_MPa': stress,
                    'native_RST_sha256': case['native_RST_sha256']})
        complete = len(campaign.get('cases', [])) == len(development)
        pending_code = folder / 'returned_code_r0.txt'
        if pending_code.is_file() and not receipt:
            capture_status = 'CODE_SAVED_RECEIPT_PENDING'
            sources[pending_code.relative_to(REPO).as_posix()] = sha(pending_code)
        else:
            capture_status = 'CAPTURE_VERIFIED' if receipt else ('SUBMITTED' if sub else 'UNSUBMITTED')
        inventory.append({'trial_id': trial, 'conversation_id': sub.get('conversation_id'),
            'chat_url': sub.get('chat_url'), 'capture_status': capture_status,
            'initial_script_sha256': receipt.get('code_sha256'),
            'initial_execution_success': structure.get('generated', 0) == len(development) if structure else None,
            'initial_feasibility_rate': structure['feasible'] / len(development) if structure else None,
            'initial_mean_modulus_MPa': mean(accepted) if accepted else None,
            'initial_mean_target_error': mean(map(target_error, accepted)) if accepted else None,
            'initial_mechanical_acceptance_count': len(accepted) if complete else None,
            'native_slots_recorded': len(campaign.get('cases', [])),
            'deterministic_diversity_pass': structure.get('fully_qualified_generator'),
            'target_hits': sum(target_error(value) <= .02 for value in accepted) if complete else None})
    return inventory, attempts, curves, sources


def figures(attempts, curves, sources):
    if not curves:
        return []
    output = RUN / 'figures'
    output.mkdir(exist_ok=True)
    trials = list(dict.fromkeys(row['trial_id'] for row in curves))
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.3), layout='constrained')
    stiffness, response = axes
    stiffness.axhspan(1607.2, 1672.8, color='#35a182', alpha=.14, label='±2% target band')
    stiffness.axhline(1640, color='#247861', linestyle='--', linewidth=1.2, label='1640 MPa target')
    for i, trial in enumerate(trials):
        values = [row for row in attempts if row['trial_id'] == trial and row['apparent_modulus_MPa'] is not None]
        color = plt.cm.tab20(i)
        offsets = [-.17, 0, .17]
        stiffness.scatter([i + offsets[row['seed'] - 6100] for row in values],
                          [row['apparent_modulus_MPa'] for row in values], color=color, zorder=3)
        for j, row in enumerate(values):
            points = [p for p in curves if p['trial_id'] == trial and p['seed'] == row['seed']]
            response.plot([p['engineering_compression'] * 100 for p in points],
                          [p['nominal_compression_MPa'] for p in points], 'o-', color=color,
                          alpha=.70, markersize=2.7, linewidth=1.1, label=trial[-3:] if j == 0 else None)
    stiffness.set(xticks=range(len(trials)), xticklabels=[trial[-3:] for trial in trials],
                  ylabel='Apparent modulus (MPa)', title='Development stiffness by conversation')
    stiffness.legend(loc='best', fontsize=8)
    response.set(xlabel='Engineering compression (%)', ylabel='Nominal compressive stress (MPa)',
                 title='Five native ANSYS checkpoints')
    response.legend(fontsize=8, ncols=2)
    fig.suptitle('P3 initial generators · registered development seeds', fontsize=15)
    mechanics = output / 'P3_DEVELOPMENT_NATIVE.png'
    fig.savefig(mechanics, dpi=165, facecolor='white')
    plt.close(fig)

    paths = [(REFERENCE, 'P3 SEM tile\nHorizontally flipped')]
    paths.extend((RUN / 'structures' / trial / 'r0/development/seed_6100.png',
                  f'{trial[-3:]}  ·  seed 6100') for trial in trials)
    paths = [(path, label) for path, label in paths if path.is_file()]
    columns = min(4 if len(paths) > 5 else 5, len(paths))
    rows = ceil(len(paths) / columns)
    fig, axes = plt.subplots(rows, columns, squeeze=False, figsize=(2.45 * columns, 2.9 * rows),
                             layout='constrained')
    for axis in axes.flat:
        axis.axis('off')
    for axis, (path, label) in zip(axes.flat, paths):
        sources[path.relative_to(REPO).as_posix()] = sha(path)
        with Image.open(path) as source:
            axis.imshow(source, cmap='gray', interpolation='nearest')
        axis.set_title(label, fontsize=10)
    fig.suptitle('P3 microscopy and initial categorical outputs', fontsize=15)
    fig.legend(handles=[Patch(facecolor='#2b415f', label='Matrix, label 1'),
                        Patch(facecolor='#ebab38', label='Provisional reinforcement, label 5')],
               loc='outside lower center', ncols=2, frameon=False, fontsize=9)
    morphology = output / 'P3_DEVELOPMENT_STRUCTURE.png'
    fig.savefig(morphology, dpi=165, facecolor='white')
    plt.close(fig)
    return [mechanics, morphology]


def report():
    inventory, attempts, curves, sources = evidence()
    output = RUN / 'initial_development'
    for label, records in [('INITIAL_TRIAL_INVENTORY', inventory),
                           ('DEVELOPMENT_ATTEMPTS', attempts), ('DEVELOPMENT_NATIVE_CURVES', curves)]:
        write(output / f'{label}.json', records)
        csv_table(output / f'{label}.csv', records)
    panels = figures(attempts, curves, sources)
    write(output / 'PROVENANCE.json', {'sources': sources,
        'figures': {path.relative_to(REPO).as_posix(): sha(path) for path in panels}})
    accepted = sum(row['status'] == 'ACCEPTED_NATIVE_RESULT' for row in attempts)
    captures = sum(row['capture_status'] == 'CAPTURE_VERIFIED' for row in inventory)
    submitted = sum(bool(row['conversation_id']) for row in inventory)
    lines = ['# P3 initial development results', '',
        f'{submitted}/12 initial ordinary ChatGPT submissions are recorded. {captures}/12 initial '
        f'sources have verified receipts. ANSYS accepted {accepted}/{len(attempts)} recorded '
        'development slots.', '',
        'H1 evaluation uses seeds 6100–6102 and target 1640 MPa. The stiffness band runs from '
        '1607.2 to 1672.8 MPa. Each trial is one conversation. Its three outputs are nested '
        'development samples.', '',
        '| Trial | Capture | Feasible | Accepted | Mean modulus (MPa) | Mean absolute target error | Hits |',
        '| --- | --- | ---: | ---: | ---: | ---: | ---: |']
    def display(value, spec):
        return format(value, spec) if value is not None else '—'

    for row in inventory:
        lines.append(f"| {row['trial_id']} | {row['capture_status']} | "
            f"{display(row['initial_feasibility_rate'], '.0%')} | "
            f"{display(row['initial_mechanical_acceptance_count'], 'd')} | "
            f"{display(row['initial_mean_modulus_MPa'], '.2f')} | "
            f"{display(row['initial_mean_target_error'], '.2%')} | "
            f"{display(row['target_hits'], 'd')} |")
    lines.extend(['', 'The mean errors above use accepted development solves. These values inform '
        'matching once all 12 development evaluations are recorded. Treatment assignment and '
        'revision effects require their own evidence.', '',
        '[Trial inventory](../../experiments/pipeline_v0.7.5/run_001/initial_development/INITIAL_TRIAL_INVENTORY.csv) · '
        '[Development attempts](../../experiments/pipeline_v0.7.5/run_001/initial_development/DEVELOPMENT_ATTEMPTS.csv) · '
        '[Native curve data](../../experiments/pipeline_v0.7.5/run_001/initial_development/DEVELOPMENT_NATIVE_CURVES.csv)'])
    for path in panels:
        lines.extend(['', f'![{path.stem.replace("_", " ").title()}](../../{path.relative_to(REPO).as_posix()})'])
    (DOC / 'V0_7_5_DEVELOPMENT_RESULTS.md').write_text(
        '\n'.join(lines) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    report()
