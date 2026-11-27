"""Reproduce the historical F1_EXT_02 loss decomposition and source receipts."""
import ast
import csv
from difflib import unified_diff
from statistics import mean

from scripts.v078_heldout import RESULTS
from scripts.v078_sources import REPO, read, sha, write
from scripts.v078_structure import reference_labels, visible, withheld
from scripts.v079_protocol import OLD, RUN
from scripts.v078_cohort import COHORT

ROOT = RUN / 'f1_ext02_source_analysis'
PRIMARY = 'F1_EXT_02'
ORIGINAL = OLD / 'composition_conditioning/F1_composition_conditioned.py'
LLM = OLD / 'llm_adaptation'


def csv_write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as stream:
        out = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        out.writeheader()
        out.writerows(rows)


def strict(reference):
    return {k: v for k, v in reference.items() if k != 'void.largest_component_fraction'}


def inspect():
    field = read(COHORT)['sampled_fields'][PRIMARY]
    labels = reference_labels(field)
    targets = {'visible': visible(labels), 'withheld': withheld(labels)}
    structure = read(OLD / 'generalization_analysis/STRUCTURAL_ANALYSIS.json')
    retained = []
    summaries = {}
    sources = {}
    for case in read(RESULTS)['outcomes']:
        if case['field'] != PRIMARY:
            continue
        case_id = case['case_id']
        pathway = case_id.rsplit('_', 1)[-1] if case['condition'] == 'C' else case['condition']
        for observation in case['outcome']['rows']:
            if observation.get('relative_array_path'):
                assert sha(REPO / observation['relative_array_path']) == observation['array_sha256']
            for visibility, ref in targets.items():
                for name, reference in ref.items():
                    observed = observation.get(visibility, {}).get(name)
                    residual = observation.get(f'{visibility}_error', {}).get('errors_by_descriptor', {}).get(name)
                    retained.append({
                        'pathway': pathway, 'case': case_id, 'seed': observation['identity']['seed'],
                        'status': observation['status'], 'descriptor': name, 'reference': reference,
                        'generated': observed, 'signed_residual': observed - reference if observed is not None and reference is not None else None,
                        'normalized_error': residual, 'visibility': visibility if name != 'void.largest_component_fraction'
                        else 'shared_internal_guard_sensitivity',
                    })
        strict_rows = [row['strict_loss'] for row in structure['rows'] if row['case'] == case_id]
        summaries[pathway] = {'strict_loss': mean(strict_rows), 'status': case['outcome']['accepted'],
                              'attempted': case['outcome']['attempted'], 'representation': case['representation']}
    for trajectory in ('C1', 'C2'):
        name = f'V078_{PRIMARY}_{trajectory}'
        directory = LLM / name
        for rev in (0, 1):
            path = directory / f'generator_r{rev}.py'
            diff = unified_diff(ORIGINAL.read_text(encoding='utf-8').splitlines(keepends=True),
                                path.read_text(encoding='utf-8').splitlines(keepends=True),
                                fromfile=ORIGINAL.name, tofile=f'{trajectory}/{path.name}')
            output = ROOT / f'{trajectory}_r{rev}.diff'
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(''.join(diff), encoding='utf-8')
            parsed = ast.parse(path.read_text(encoding='utf-8'))
            receipt = OLD / 'conversation_capture' / name / f'TURN_{rev + 1}.json'
            sources[f'{trajectory}_r{rev}'] = {
                'path': path.relative_to(REPO).as_posix(), 'hash': sha(path),
                'capture_path': receipt.relative_to(REPO).as_posix(), 'capture_hash': sha(receipt),
                'functions': {x.name: [x.lineno, x.end_lineno] for x in parsed.body if isinstance(x, ast.FunctionDef)},
            }
    csv_write(ROOT / 'HISTORICAL_RESIDUALS.csv', retained)
    diagnostic = read(OLD / 'reproducibility/GENERATOR_WORK_DIAGNOSTICS.json')['internal_geometry_diagnostics']
    write(ROOT / 'HISTORICAL_RECONSTRUCTION.json', {
        'reference': field, 'target_descriptors': targets, 'selected_realizations': summaries,
        'C_definition': 'Equal mean of the two independently selected r1 trajectory-level means.',
        'authentic_sources': sources,
        'work': [row for row in diagnostic if row['field'] == PRIMARY],
    })


if __name__ == '__main__':
    inspect()
