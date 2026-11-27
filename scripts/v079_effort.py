"""Measure actual center attempts on source-preserving F1_EXT_02 replays."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from scripts.v077_geometry import load_generator
from scripts.v078_sources import REPO, array_sha, read, sha, write
from scripts.v079_ablations import ROOT, historical_llm
from scripts.v079_discovery import ORIGINAL, csv_write


def replay(row):
    method = row['method']
    trajectory = method[:2] if method.startswith('C') else None
    source, params = historical_llm(trajectory) if trajectory else (ORIGINAL, row['parameters'].copy())
    params.pop('mechanisms', None)
    generator = load_generator(source)
    if method.endswith('_6'):
        generator.MAX_CANDIDATES = 6
    file = generator.generate_microstructure.__code__.co_filename
    attempts = Counter()
    by_pack = []

    def collect(frame, event, _):
        if frame.f_code.co_filename != file:
            return
        name = frame.f_code.co_name
        if event == 'call':
            if name == '_pack_fibers':
                by_pack.append(Counter())
            if name == '_make_voids':
                attempts['void_builder_calls'] += 1
            if name == '_try_place':
                category = 'boundary' if frame.f_locals.get('require_edge') else 'template_checks'
                by_pack[-1][category] += 1
        if event == 'return' and name == '_pack_fibers':
            if trajectory == 'C1':
                loc = frame.f_locals
                by_pack[-1]['boundary'] += loc.get('proposals_used', 0)
                by_pack[-1]['interior'] += loc.get('proposal_index', -1) + 1
            elif trajectory is None:
                by_pack[-1]['padded_domain'] += frame.f_locals.get('k', -1) + 1

    try:
        sys.setprofile(collect)
        array = generator.generate_microstructure(row['seed'], params)
    finally:
        sys.setprofile(None)
    assert array_sha(array) == row['semantic_sha256']
    return {'field': row['field'], 'method': method, 'seed': row['seed'], 'source_sha256': sha(source),
            'source_path': source.relative_to(REPO).as_posix(), 'pack_calls': len(by_pack),
            'void_builder_calls': attempts['void_builder_calls'],
            'actual_center_proposals': sum(sum(v.values()) for v in by_pack), 'attempts_by_pack': [dict(v) for v in by_pack],
            'retained_array_sha256': row['array_sha256']}


def execute():
    source = ROOT / 'ABLATION_OUTCOMES.json'
    chosen = {'ORIGINAL', 'ORIGINAL_6', 'C1_R1', 'C2_R1', 'C1_R1_6', 'C2_R1_6'}
    rows = [row for row in read(source)['observations']
            if row['field'] == 'F1_EXT_02' and row['method'] in chosen and row['eligible']]
    with ProcessPoolExecutor(max_workers=4) as pool:
        output = list(pool.map(replay, rows, chunksize=1))
    destination = ROOT / 'CENTER_EFFORT_REPLAY.json'
    write(destination, {
        'source_sha256': sha(Path(__file__)), 'ablation_outcomes_sha256': sha(source),
        'qualification': 'Exact pixel replay for every record. Count terminal original loop index, C1 boundary plus interior loop indices, or C2 _try_place calls. These are called center proposals in all three implementations, with differing work per proposal.',
        'outcomes': output})
    csv_write(destination.with_suffix('.csv'), output)
    print('Center proposals profiled on', len(output), 'unchanged source replays.', flush=True)


if __name__ == '__main__':
    execute()
