"""Recompute compact, anonymized manuscript comparisons."""
import argparse
from itertools import product
import json
from math import isclose
from pathlib import Path
from statistics import mean


def exact_test(pairs):
    observed = mean(pairs)
    scores = [mean(v * s for v, s in zip(pairs, signs, strict=True))
              for signs in product((-1, 1), repeat=len(pairs))]
    exceeds = sum(abs(value) >= abs(observed) - 1e-12 for value in scores)
    return observed, exceeds / len(scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plot', type=Path)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    source = here / 'AGGREGATE_RESULTS.json'
    if not source.is_file():
        source = here.parent / 'source_data' / 'AGGREGATE_RESULTS.json'
    d = json.loads(source.read_text(encoding='utf-8'))
    groups = {'v0.7.5': d['v075']['H1_main_0.1'],
              'v0.7.6': d['v076']['overall'], 'v0.7.7': d['v077']['overall']}
    for version, record in groups.items():
        effect, probability = exact_test(record['pairs'])
        assert isclose(effect, record['mean'], abs_tol=1e-12)
        assert isclose(probability, record['p'], abs_tol=1e-12)
        print(f'{version} {effect * 100:+.6f} percentage points, exact p={probability:.8f}')
    contrasts = d['v078']['contrasts']
    print('External structural contrast mean', d['v078']['mean'])
    print('External structural contrast omitting F1_EXT_02', d['v078']['omit_02'])
    assert isclose(mean(contrasts.values()), d['v078']['mean'], abs_tol=1e-12)
    assert isclose(mean(v for k,v in contrasts.items() if k != 'F1_EXT_02'),
                   d['v078']['omit_02'], abs_tol=1e-12)
    if args.plot is not None:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt

        figure, axes = plt.subplots(1, 3, figsize=(8, 3), layout='constrained')
        for axis, (version, record) in zip(axes, groups.items(), strict=True):
            y = [value * 100 for value in record['pairs']]
            axis.scatter(range(1, len(y)+1), y, color='#246479')
            axis.axhline(0, color='#777777', linewidth=.8)
            axis.axhline(mean(y), color='#a25070')
            axis.set(xlabel='Matched pair', ylabel='Paired effect (pp)', title=version)
        figure.savefig(args.plot, dpi=220)


if __name__ == '__main__':
    main()
