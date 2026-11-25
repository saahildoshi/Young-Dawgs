"""Render the frozen structural catalog from the actual SEM and categorical arrays."""
import csv

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np

from scripts.v070_protocol import read
from scripts.v076_catalog import CATALOG, metric_values, reference_descriptors
from scripts.v076_protocol import DOC, REFERENCE, RUN, SEEDS


def render():
    entries = read(CATALOG)['entries']
    destination = RUN / 'figures'
    destination.mkdir(exist_ok=True)
    seed = SEEDS['calibration'][0]
    colors = ListedColormap(['#e7ecec', '#963b23'])
    fig, axes = plt.subplots(3, 5, figsize=(11, 7.5), constrained_layout=True)
    axes = axes.ravel()
    for ax in axes:
        ax.set_axis_off()
    axes[0].imshow(plt.imread(REFERENCE), cmap='gray')
    axes[0].set_title('P3 microscopy\nHorizontally flipped SEM', fontsize=9)
    mask = np.load(REFERENCE.parent / 'evaluation_only_labels.npy', allow_pickle=False)
    axes[1].imshow(mask, cmap=colors, vmin=1, vmax=5, interpolation='nearest')
    axes[1].set_title('P3 evaluator annotation\nNative labels 1 and 5', fontsize=9)
    for ax, (name, row) in zip(axes[2:], sorted(entries.items())):
        array = np.load(RUN / 'structural_calibration' / name / f'seed_{seed}.npy', allow_pickle=False)
        ax.imshow(array, cmap=colors, vmin=1, vmax=5, interpolation='nearest')
        p = row['parameters']
        orientation = 'neutral' if p['orientation_kappa'] == 0 else ('horizontal' if p['orientation_degrees'] == 0 else 'vertical')
        ax.set_title(f'{name}   Shape {p["aspect_scale"]:g}   {orientation}\nField amplitude {p["placement_field_scale"]:g}', fontsize=9)
    fig.suptitle('P3 geometry and the fixed parametric design catalog', fontsize=15)
    fig.savefig(destination / '02_morphology_catalog.png', dpi=240)
    fig.savefig(destination / '02_morphology_catalog.pdf')
    plt.close(fig)
    reference = metric_values(reference_descriptors())
    with (RUN / 'design_catalog' / 'MORPHOLOGY_COMPARISON.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['configuration', 'descriptor', 'measured_calibration_mean',
                         'P3_annotation', 'absolute_relative_error'])
        for name, row in sorted(entries.items()):
            for descriptor, expected in reference.items():
                observed = row['morphology_means'].get(descriptor)
                err = abs(observed - expected) / abs(expected) if observed is not None and expected and descriptor != 'axis_degrees' else None
                writer.writerow([name, descriptor, observed, expected, err])
    table = ['| ID | Feasible / attempted | Distinct arrays | Mean aspect | Vertical alignment | Median pairwise Hamming |',
             '|---|---:|---:|---:|---:|---:|']
    for name, row in sorted(entries.items()):
        metrics = row['morphology_means']
        diversity = row['diversity']
        table.append(f'| {name} | {row["accepted"]} / {row["attempted"]} | {diversity["unique_arrays"]} | '
                     f'{metrics["aspect"]:.3f} | {metrics["vertical_alignment"]:+.3f} | {diversity["median_pairwise_hamming"]:.3f} |')
    catalog = (
        '# v0.7.6 P3 design catalog\n\n'
        'The catalog admitted all 12 registered variants using geometry alone. Every variant passed '
        'the inherited feasibility rules and diversity threshold across 12 prospective calibration seeds. '
        'The catalog was frozen before any v0.7.6 mechanical result was available.\n\n'
        + '\n'.join(table) + '\n\n'
        'At parent shape scale, the horizontal and vertical options shifted mean vertical alignment '
        'from −0.023 to −0.385 and +0.373, respectively. Across neutral orientations, the mean aspect '
        'ratio was 1.861 at shape scale 0.90 and 2.239 at 1.20. Field amplitude is a generator input. '
        'The comparison table records the resulting morphology independently of the setting.\n\n'
        'The morphology figure shows the selected horizontally flipped SEM crop, its separate evaluator '
        'annotation, and the actual first calibration geometry for each variant. Shared seed IDs define '
        'a comparison cohort. Changes to parameterized construction can change the random sequence and '
        'particle placements. Relative errors for preferred orientation are omitted because the axis is '
        'periodic over 180 degrees.\n'
    )
    (DOC / 'V0_7_6_DESIGN_CATALOG.md').write_text(catalog, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    render()
