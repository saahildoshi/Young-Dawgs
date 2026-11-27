"""Replay representative frozen geometries and their independent evaluator metrics."""
from __future__ import annotations

import numpy as np

from scripts.v078_structure import visible
from scripts.v079_hybrid import BASELINE, generate
from scripts.v077_geometry import load_generator
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, close, read


def replay():
    base = campaign(9) / 'mechanism_ablations'
    rows = read(base / 'ABLATION_OUTCOMES.json')['observations']
    selections = {('F1_EXT_02', method, seed)
                  for method in ('ORIGINAL', 'RANKED_VOID', 'COMBINED_6')
                  for seed in (11000, 11001)}
    out = []
    for row in rows:
        identity = (row['field'], row['method'], row['seed'])
        if identity not in selections:
            continue
        path = ROOT / row['array']
        frozen = np.load(path, allow_pickle=False)
        generated = generate(row['seed'], row['parameters'])
        assert generated.dtype == frozen.dtype and np.array_equal(frozen, generated), identity
        assert sha(path) == row['array_sha256'], identity
        if row['method'] == 'ORIGINAL':
            neutral = load_generator(BASELINE).generate_microstructure(row['seed'], row['parameters'])
            assert np.array_equal(neutral, generated), identity
        measured = visible(generated)
        for key, expected in row['visible'].items():
            if expected is None:
                assert measured[key] is None, (identity, key)
            else:
                close(measured[key], expected, 1e-10)
        out.append({'field':identity[0], 'method':identity[1], 'seed':identity[2],
                    'array_sha256':sha(path),'visible_match':True,'array_exact':True})
    assert len(out) == len(selections)
    return out


if __name__ == '__main__':
    import json

    print(json.dumps(replay(), indent=2))
