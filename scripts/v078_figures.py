"""Render paired field and native mechanics figures using sealed v0.7.8 evidence."""
import argparse

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.colors import ListedColormap
import numpy as np
from PIL import Image

from scripts.v078_cohort import COHORT
from scripts.v078_mechanics import RESULTS as NATIVE
from scripts.v078_reporting import ANALYSIS, METHODS, STRUCT
from scripts.v078_sources import REPO, RUN, read
from scripts.v078_structure import distributions, reference_labels


FIGURES = RUN / 'manuscript_figures'
COLORS = {'A': '#3978a3', 'B': '#c46531', 'C': '#138176', 'B_EXTENDED': '#83559e'}
LABELS = {'A': 'Transfer', 'B': 'Matched calibration', 'C': 'ChatGPT adaptation', 'B_EXTENDED': 'Extended calibration'}
PHASES = ListedColormap(['#ebe7df', '#137f75', '#241c26'])


def setup():
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.spines.top': False,
                         'axes.spines.right': False, 'pdf.fonttype': 42})


def save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / f'{name}.pdf', bbox_inches='tight', metadata={'CreationDate': None})
    fig.savefig(FIGURES / f'{name}.png', dpi=200, bbox_inches='tight')
    plt.close(fig)


def key(ax, height=-.22, conditions=METHODS):
    handles = [Line2D([0], [0], color=COLORS[c], marker='o', linewidth=1, label=LABELS[c]) for c in conditions]
    ax.legend(handles=handles, loc='upper center', bbox_to_anchor=(.5, height), ncols=min(len(handles), 4), frameon=False)


def plot_fields(values, y_label, name, percent=False, conditions=METHODS):
    fig, ax = plt.subplots(figsize=(8.2, 4.0), layout='constrained')
    fields = list(values)
    scale = 100 if percent else 1
    offsets = np.linspace(-.24, .24, len(conditions))
    for offset, c in zip(offsets, conditions):
        points = [(idx + offset, values[field][c] * scale)
                  for idx, field in enumerate(fields) if values[field].get(c) is not None]
        if points:
            ax.scatter(*zip(*points), s=52, color=COLORS[c], zorder=3)
    for idx, field in enumerate(fields):
        present = [(idx + offset, values[field][method] * scale) for offset, method in zip(offsets, conditions)
                   if values[field].get(method) is not None]
        if len(present) > 1:
            ax.plot(*zip(*present), color='#b2b8bd', zorder=1, linewidth=.9)
    ax.set(xticks=range(len(fields)), xticklabels=[field.replace('F1_EXT_', 'F1 ') for field in fields], ylabel=y_label)
    ax.grid(axis='y', color='#e4e8eb', linewidth=.7)
    key(ax, -.12, conditions)
    save(fig, name)


def setup_workflow():
    fig, ax = plt.subplots(figsize=(9.0, 2.6), layout='constrained')
    ax.set_axis_off()
    columns = [
        (.04, 'Authenticate fields\nand native labels'),
        (.28, 'Freeze composition,\nvisible descriptors,\nand held-out seeds'),
        (.53, 'Seal transfer and\ncalibrated modules'),
        (.77, 'Compare morphology,\nthen independent\nX/Y ANSYS response'),
    ]
    for i, (x, label) in enumerate(columns):
        ax.text(x, .5, label, va='center', ha='left', transform=ax.transAxes, color='#17384a',
                bbox=dict(boxstyle='round,pad=.55', edgecolor='#aec3cf', facecolor='#edf4f8'))
        if i < len(columns) - 1:
            dest = columns[i + 1][0]
            ax.annotate('', (dest - .023, .5), (x + .198, .5), xycoords='axes fraction',
                        arrowprops={'arrowstyle': '->', 'color': '#81949b', 'linewidth': 1.2})
    save(fig, '01_independent_validation_workflow')


def selected_input(rows, field, condition, first_seed, rep=None):
    for row in rows:
        if row['field'] == field and row['condition'] == condition and row['seed'] == first_seed:
            if rep is None or (row['trial'] and row['trial'].endswith(f'C{rep}')):
                return row
    raise ValueError(f'Missing registered comparison row for {field} {condition}')


def image_figures(source, structure):
    rows = structure['rows']
    first_seed = min(r['seed'] for r in rows)
    fig, axes = plt.subplots(2, len(source), figsize=(10.5, 5.6), layout='constrained', squeeze=False)
    for (field, manifest), (raw, lab) in zip(source.items(), axes.T):
        ref = reference_labels(manifest)
        with Image.open((REPO / manifest['categorical_array_path']).with_name('source_image.tif')) as original:
            raw.imshow(original)
        lab.imshow(ref, cmap=PHASES, vmin=0, vmax=2, interpolation='nearest')
        raw.set_title(field.replace('F1_EXT_', 'F1 '), fontsize=11)
        for a in (raw, lab):
            a.set_xticks([])
            a.set_yticks([])
    axes[0][0].set_ylabel('Original microscopy')
    axes[1][0].set_ylabel('Native labels')
    fig.supxlabel('Native labels shown in beige (matrix), teal (fiber), and dark violet (void).', fontsize=9)
    save(fig, '02_f1_original_fields_and_annotations')

    representations = [('A', None), ('B', None), ('C', 1), ('C', 2), ('B_EXTENDED', None)]
    fig, axes = plt.subplots(len(source), 1 + len(representations), figsize=(11.2, 8.0), layout='constrained')
    titles = ['Native labels', 'Transfer', 'Matched fit', 'ChatGPT 1', 'ChatGPT 2', 'Extended fit']
    for i, (field, manifest) in enumerate(source.items()):
        axes[i, 0].imshow(reference_labels(manifest), cmap=PHASES, vmin=0, vmax=2, interpolation='nearest')
        axes[i, 0].set_ylabel(field.replace('F1_EXT_', 'F1 '))
        for j, (condition, rep) in enumerate(representations, 1):
            row = selected_input(rows, field, condition, first_seed, rep)
            if row['geometry_path']:
                labels = np.load(REPO / row['geometry_path'], allow_pickle=False)
                axes[i, j].imshow(labels, cmap=PHASES, vmin=0, vmax=2, interpolation='nearest')
                if not row['accepted']:
                    axes[i, j].text(.5, .1, 'Ineligible', ha='center', transform=axes[i, j].transAxes,
                                   bbox={'facecolor': 'white', 'alpha': .86, 'edgecolor': 'none'})
            else:
                axes[i, j].text(.5, .5, 'Failed realization', ha='center', transform=axes[i, j].transAxes)
        for j, a in enumerate(axes[i]):
            if i == 0:
                a.set_title(titles[j], fontsize=10)
            a.set_xticks([])
            a.set_yticks([])
    fig.suptitle(f'First registered held-out seed ({first_seed})', fontsize=13)
    fig.supxlabel('Matrix (beige)   Fiber cross-sections (teal)   Void (dark violet)', fontsize=9)
    save(fig, '03_native_and_reconstructed_geometry')


def distribution_figure(source, structure):
    rows = structure['rows']
    fig, axes = plt.subplots(1, len(source), figsize=(13, 3.6), layout='constrained', sharey=True)
    first_seed = min(r['seed'] for r in rows)
    for (field, ref), ax in zip(source.items(), axes):
        sizes = distributions(reference_labels(ref))['fiber_diameter']
        values = [('Reference', sizes, '#182624')]
        for condition in ('A', 'B', 'C'):
            obj = selected_input(rows, field, condition, first_seed, 1 if condition == 'C' else None)
            if obj['geometry_path']:
                x = np.load(REPO / obj['geometry_path'], allow_pickle=False)
                values.append((LABELS[condition], distributions(x)['fiber_diameter'], COLORS[condition]))
        for name, data, color in values:
            if data:
                s = np.sort(data)
                ax.step(s, np.arange(1, len(s) + 1) / len(s), where='post', label=name, color=color, linewidth=1.45)
        ax.set(xlabel='Fiber-section equivalent diameter (px)', title=field.replace('F1_EXT_', 'F1 '))
        ax.tick_params(axis='x', rotation=0)
    axes[0].set_ylabel('Complete-region cumulative fraction')
    axes[-1].legend(frameon=False, fontsize=8)
    save(fig, '06_fiber_diameter_distributions')


def native_figures(result, data):
    merged = result['merged_attempts']
    fig, axes = plt.subplots(1, 2, figsize=(9.1, 4.2), layout='constrained')
    for axis, ax in zip(('X', 'Y'), axes):
        cloud = [v['modulus_MPa'][axis] for v in merged if v['modulus_MPa'][axis]]
        anchor = [v['reference_modulus_MPa'][axis] for v in merged if v['reference_modulus_MPa'][axis]]
        if cloud and anchor:
            lower, upper = min(cloud + anchor) * .98, max(cloud + anchor) * 1.02
            ax.plot([lower, upper], [lower, upper], color='#909da2', linewidth=1, linestyle='--')
        for condition in ('A', 'B', 'C'):
            points = [(v['reference_modulus_MPa'][axis], v['modulus_MPa'][axis]) for v in merged
                      if v['condition'] == condition and v['modulus_MPa'][axis] and v['reference_modulus_MPa'][axis]]
            if points:
                ax.scatter(*zip(*points), color=COLORS[condition], alpha=.64, s=26, label=LABELS[condition])
        ax.set(xlabel=f'Reference E{axis.lower()} (MPa)', ylabel=f'Reconstructed E{axis.lower()} (MPa)')
    axes[1].legend(frameon=False, fontsize=8, loc='upper left')
    save(fig, '07_native_directional_moduli')

    plot_fields(result['field_mechanical'], 'Joint apparent-modulus loss (%)', '08_joint_mechanical_reconstruction',
                percent=True, conditions=('A', 'B', 'C'))
    fig, ax = plt.subplots(figsize=(7.1, 4.4), layout='constrained')
    for condition in ('A', 'B', 'C'):
        pts = [(r['strict_loss'], 100 * r['joint_error']) for r in merged
               if r['condition'] == condition and r['complete'] and r['strict_loss'] is not None]
        if pts:
            ax.scatter(*zip(*pts), color=COLORS[condition], s=28, alpha=.55, label=LABELS[condition])
    ax.set(xlabel='Strict withheld descriptor loss', ylabel='Uncapped joint modulus error (%)')
    ax.legend(frameon=False)
    ax.grid(color='#edf0f2', linewidth=.7)
    save(fig, '09_structural_and_mechanical_fidelity')

    associations = sorted((key, v['rho']) for key, v in result['association'].items() if v['rho'] is not None)
    associations.sort(key=lambda row: row[1])
    fig, ax = plt.subplots(figsize=(8.1, 4.8), layout='constrained')
    ys = np.arange(len(associations))
    vals = [v for _, v in associations]
    names = [label.replace('_', ' ').replace('.', ' / ') for label, _ in associations]
    ax.hlines(ys, 0, vals, color='#8caca8', linewidth=2)
    ax.scatter(vals, ys, color='#137f75', s=30, zorder=3)
    ax.set(yticks=ys, yticklabels=names, xlabel='Field-centered exploratory Spearman ρ', xlim=(-1, 1))
    ax.axvline(0, color='#a1abb1', linewidth=.8)
    save(fig, '10_descriptor_associations')

    fig, axes = plt.subplots(1, 2, figsize=(9.8, 4.0), layout='constrained')
    grouped = sorted({(m['field'], m['role']) for m in result['mesh']})
    palette = plt.get_cmap('tab10')
    for n, (field, role) in enumerate(grouped):
        series = [r for r in result['mesh'] if r['field'] == field and r['role'] == role and r['axis'] == 'Y']
        modulus = [r for r in series if r['modulus']]
        error = [r for r in series if r['same_mesh_error'] is not None]
        leg = f"{field.replace('F1_EXT_', 'F1 ')} {role}"
        axes[0].plot([r['level'] for r in modulus], [r['modulus'] for r in modulus], 'o-', color=palette(n), label=leg)
        if role != 'REF':
            axes[1].plot([r['level'] for r in error], [100 * r['same_mesh_error'] for r in error], 'o-', color=palette(n))
    for ax, name in zip(axes, ('Apparent Ey (MPa)', 'Same-mesh joint error (%)')):
        ax.set(xticks=[1, 2, 3], xticklabels=['H1', 'H2', 'H3'], ylabel=name)
    axes[0].legend(loc='best', fontsize=8, frameon=False)
    save(fig, '11_geometry_matched_mesh_verification')

    fig, axes = plt.subplots(1, 3, figsize=(13.4, 4.0), layout='constrained')
    for n, (f, role) in enumerate(grouped):
        series = [r for r in result['mesh'] if r['field'] == f and r['role'] == role and r['axis'] == 'Y' and r['phase']]
        for ax, key_ in zip(axes[:2], ('matrix_Q95', 'fiber_energy')):
            ax.plot([r['level'] for r in series], [r[key_] for r in series], 'o-', color=palette(n),
                    label=f"{f.replace('F1_EXT_', 'F1 ')} {role}")
    for ax, label in zip(axes[:2], ('Matrix Q95 / nominal stress', 'Fiber elastic-energy share')):
        ax.set(xticks=[1, 2, 3], xticklabels=['H1', 'H2', 'H3'], ylabel=label)
    for case in data['full_curves']:
        for axis, record in case['directional_native_records'].items():
            if record['accepted']:
                axes[2].plot([100 * e for e in record['engineering_strains']], record['nominal_MPa'], 'o-',
                             label=f"{case['role']} {axis}")
    axes[2].set(xlabel='Applied compressive strain (%)', ylabel='Nominal compressive stress (MPa)')
    axes[2].legend(frameon=False, fontsize=8)
    save(fig, '12_phase_stress_energy_and_native_curves')


def reliability_figure(structure):
    rows = structure['rows']
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.9), layout='constrained')
    for idx, method in enumerate(METHODS):
        group = { (r['run_key'], r['seed']): r for r in rows if r['condition'] == method}
        elapsed = [r['runtime_seconds'] for r in group.values() if r['runtime_seconds'] is not None]
        if group:
            axes[0].bar(idx, sum(r['accepted'] for r in group.values()) / len(group), color=COLORS[method])
        if elapsed:
            axes[1].boxplot(elapsed, positions=[idx], widths=.5, patch_artist=True,
                            boxprops={'facecolor': COLORS[method], 'alpha': .76}, medianprops={'color': 'black'})
    for ax in axes:
        ax.set(xticks=range(len(METHODS)), xticklabels=['A', 'B', 'C', 'B extended'])
    axes[0].set(ylabel='Eligible fraction of distinct generator-seed inputs', ylim=(0, 1.06))
    axes[1].set(ylabel='Single-generation runtime (s)')
    save(fig, '13_reliability_and_generation_runtime')


def cross_family_figure():
    fig, ax = plt.subplots(figsize=(8.4, 2.6), layout='constrained')
    ax.set_axis_off()
    value = ax.table(cellText=[
        ['P3 Ni–WC', '0', 'Historical replay reproduced', 'Primary study on hold'],
        ['F1 C/PEEK', '4 native fields', 'Historical replay reproduced', 'F1 field-level evidence'],
    ], colLabels=['Material family', 'External field cohort', 'Composition conditioning', 'Study scope'],
        loc='center', colWidths=[.19, .22, .31, .28], cellLoc='center')
    value.auto_set_font_size(False)
    value.set_fontsize(9.5)
    value.scale(1.0, 2.0)
    for (row, _), cell in value.get_celld().items():
        cell.set_edgecolor('#e2e8eb')
        cell.set_facecolor('#e3eef3' if row == 0 else '#ffffff')
    save(fig, '14_cross_family_evidence_coverage')


def main(stage):
    setup()
    source = read(COHORT)['sampled_fields']
    structure = read(STRUCT)
    if stage == 'structural':
        setup_workflow()
        image_figures(source, structure)
        plot_fields(structure['field_visible'], 'Visible descriptor loss', '04_visible_structural_reconstruction')
        plot_fields(structure['field_strict'], 'Strict withheld descriptor loss', '05_withheld_structural_reconstruction')
        distribution_figure(source, structure)
        reliability_figure(structure)
        cross_family_figure()
    else:
        native_figures(read(ANALYSIS), read(NATIVE))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage', choices=('structural', 'native'))
    main(cli.parse_args().stage)
