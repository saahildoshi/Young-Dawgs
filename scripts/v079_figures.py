"""Reproduce vector/PNG manuscript figures from observed compact data and arrays."""
import argparse
import csv
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

from scripts.v078_cohort import COHORT
from scripts.v078_heldout import RESULTS as HISTORICAL
from scripts.v078_sources import REPO, read
from scripts.v079_ablations import ROOT as ABLATIONS
from scripts.v079_calibration import ROOT as CALIBRATION
from scripts.v079_discovery import ROOT as HISTORICAL_ANALYSIS
from scripts.v079_model import RESULT as MODEL, DATA
from scripts.v079_native import FINAL, PICK, LOCK, STRUCTURE
from scripts.v079_protocol import RUN
from scripts.v079_sources import MANIFEST

ROOT = RUN / 'manuscript_figures'
PHASE = ListedColormap(['#e9e3d8', '#256779', '#5b243b'])
PALETTE = ['#244e65', '#15897c', '#d08b2b', '#aa5372', '#514b82', '#536a39', '#837962', '#a14e39']
METHODS = ('TRANSFER','R0_O0','R0_O1','R0_O2','R1_O0','R1_O1','R1_O2','DIRECT')


def save(fig, stem):
    ROOT.mkdir(parents=True, exist_ok=True)
    for ext in ['pdf', 'png']:
        fig.savefig(ROOT / f'{stem}.{ext}', dpi=190, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def categorical(ax, path, title):
    if path:
        ax.imshow(np.load(REPO / path, allow_pickle=False), cmap=PHASE, vmin=0, vmax=2, interpolation='nearest')
    else:
        ax.text(.5, .5, 'No eligible geometry', ha='center', transform=ax.transAxes)
    ax.set_title(title, fontsize=8)
    ax.set_axis_off()


def phase_key(fig):
    entries = [Patch(facecolor=color, label=phase) for color, phase in
               zip(PHASE.colors, ['Matrix', 'Transverse fiber', 'Void'], strict=True)]
    fig.legend(handles=entries, loc='outside lower center', ncol=3, frameon=False, fontsize=8)


def schematic():
    fig, ax = plt.subplots(figsize=(9, 2), layout='constrained')
    pieces = ['Captured LLM\nadaptations', 'Controlled\nmechanism ablations', 'Frozen stochastic\nrepresentations', 'Structural candidate\nselection', 'Native X/Y\nverification']
    for j, label in enumerate(pieces):
        ax.text(j, 0, label, ha='center', va='center', fontsize=9, color='#163746',
                bbox=dict(boxstyle='round,pad=.65', facecolor='#eef4f3', edgecolor='#2e6970'))
        if j:
            ax.annotate('', (j - .34, 0), (j - .66, 0), arrowprops={'arrowstyle': '->', 'color': '#536a68'})
    ax.set(xlim=(-.55, 4.55), ylim=(-.5, .5), title='Schematic | Discovery and prospective reconstruction workflow')
    ax.axis('off')
    save(fig, '01_workflow')


def historical():
    ref = read(COHORT)['sampled_fields']['F1_EXT_02']
    cases = [c for c in read(HISTORICAL)['outcomes'] if c['field'] == 'F1_EXT_02']
    fig, axes = plt.subplots(1, 6, figsize=(12, 2.25), layout='constrained')
    categorical(axes[0], ref['categorical_array_path'], 'Reference')
    for ax, case, label in zip(axes[1:], cases, ['Transfer','Matched','Extended','C1 r1','C2 r1'], strict=True):
        row = case['outcome']['rows'][0]
        categorical(ax, row.get('relative_array_path'), label)
    fig.suptitle('Discovery | F1_EXT_02 and historical seed 10200')
    phase_key(fig)
    save(fig, '02_historical_F1_EXT_02')

    with (HISTORICAL_ANALYSIS / 'HISTORICAL_RESIDUALS.csv').open(encoding='utf-8') as stream:
        records = list(csv.DictReader(stream))
    clusters = [('visible', 'Historical visible'), ('withheld', 'Historical strict withheld')]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), layout='constrained')
    labels = ['A','B','B_EXTENDED','C1','C2']
    for ax, (visibility, title) in zip(axes, clusters, strict=True):
        rows = [r for r in records if r['visibility'] == visibility and r['normalized_error']]
        names = sorted({r['descriptor'] for r in rows})
        matrix = [[mean(float(r['normalized_error']) for r in rows
                         if r['descriptor'] == d and r['pathway'] == condition) for condition in labels] for d in names]
        im = ax.imshow(matrix, cmap='cividis', vmin=0, vmax=3, aspect='auto')
        ax.set(xticks=range(len(labels)), xticklabels=labels, yticks=range(len(names)), yticklabels=names, title=title)
        ax.tick_params(labelsize=8)
        for i, line in enumerate(matrix):
            for j, value in enumerate(line):
                ax.text(j, i, f'{value:.2f}', ha='center', va='center', color='white' if value < 1.5 else 'black', fontsize=7)
    fig.colorbar(im, ax=list(axes), label='Mean normalized absolute residual')
    fig.suptitle('Discovery | F1_EXT_02 historical descriptor decomposition, eligible slots')
    save(fig, '03_descriptor_residuals')


def mechanisms():
    data = read(ABLATIONS / 'ABLATION_OUTCOMES.json')
    methods = ['ORIGINAL','RETARGET','RANGE_2','RANKED_FIBER','RANKED_VOID','COMBINED','C1_R1','C2_R1']
    field = 'F1_EXT_02'
    samples = {r['method']: r for r in data['observations'] if r['field'] == field and r['seed'] == 11000}
    fig, axes = plt.subplots(2, 4, figsize=(10, 5.3), layout='constrained')
    for ax, method in zip(axes.ravel(), methods, strict=True):
        categorical(ax, samples[method].get('array'), method.replace('_', ' '))
    fig.suptitle('Discovery | Isolated rank-placement mechanisms and authentic replays')
    phase_key(fig)
    save(fig, '04_mechanism_geometry')

    summary = data['summary'][field]
    arms = list(summary)
    index = np.arange(len(arms))
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 5.8), layout='constrained')
    for k, (ax, key, label) in enumerate(zip(axes, ['strict_loss','fiber_candidates_mean','generation_seconds_mean'],
                                           ['Strict loss','Outer fiber attempts','Seconds per slot'], strict=True)):
        ax.barh(index, [summary[m][key] for m in arms], color=PALETTE[k])
        ax.set(xlabel=label, yticks=index, yticklabels=arms if k == 0 else [''] * len(arms))
        ax.invert_yaxis()
    fig.suptitle('Discovery | F1_EXT_02 controlled geometry ablations')
    save(fig, '05_ablations_and_effort')

    fields = list(data['summary'])
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.5), layout='constrained')
    for idx, arm in enumerate(['ORIGINAL','RANKED_VOID','COMBINED']):
        values = [data['summary'][f][arm]['strict_loss'] for f in fields]
        passed = [data['summary'][f][arm]['valid'] / data['summary'][f][arm]['slots'] for f in fields]
        position = np.arange(len(fields)) + (idx - 1) * .22
        left.bar(position, values, .22, label=arm, color=PALETTE[idx])
        right.bar(position, passed, .22, color=PALETTE[idx])
    for ax in [left, right]:
        ax.set(xticks=range(4), xticklabels=[f[-2:] for f in fields], xlabel='F1 discovery field')
    left.set_ylabel('Strict all-attempt loss')
    right.set_ylabel('Eligible fraction')
    left.legend(frameon=False, fontsize=8)
    fig.suptitle('Discovery | Transfer of rank-based generation and packing limits')
    save(fig, '06_representation_transfer')


def models():
    values = read(MODEL)['scores']
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.8), layout='constrained')
    for axis, endpoint, label, scale in zip(axes, ['absolute','relative'], ['MPa','percentage points'], [1,100], strict=True):
        selected = [r for r in values if not r['omit_F1_EXT_02'] and r['endpoint'] == endpoint]
        groups = sorted({r['group'] for r in selected})
        method = ['M0','M1','M2','M3','M4']
        for j, group in enumerate(groups):
            metric = [next(r['mean_joint_MAE'] for r in selected if r['model'] == m and r['group'] == group) * scale for m in method]
            axis.scatter(np.arange(5), metric, label=group, color=PALETTE[j], s=25)
        axis.set(xticks=range(5), xticklabels=method, ylabel=f'Joint MAE ({label})', title=endpoint.capitalize())
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle('Discovery | Leave-one-scan-group-out prediction')
    save(fig, '07_grouped_modeling')


def confirmation_geometry():
    fields = read(MANIFEST)['fields']
    fig, axes = plt.subplots(len(fields), 2, figsize=(5.4, 5.3), squeeze=False, layout='constrained')
    for (ax, am), (field, row) in zip(axes, fields.items(), strict=True):
        image_path = (REPO / row['categorical_array_path']).with_name('source_image.tif')
        with Image.open(image_path) as image:
            ax.imshow(np.array(image))
        ax.set_title(f'{field} microscopy', fontsize=8)
        ax.axis('off')
        categorical(am, row['categorical_array_path'], f'{field} native annotation')
    fig.suptitle('Prospective | Two archive fields, one scan group, specimen unknown')
    phase_key(fig)
    save(fig, '08_confirmation_cohort')
    scores = read(STRUCTURE)['observations']
    fig, axes = plt.subplots(len(fields), len(METHODS) - 1, figsize=(13, 4), squeeze=False, layout='constrained')
    for row_ax, field in zip(axes, fields, strict=True):
        for ax, label in zip(row_ax, METHODS[:-1], strict=True):
            item = next(r for r in scores if r['field'] == field and r['method'] == label and r['seed'] == 11500)
            categorical(ax, item.get('array'), f'{field[-2:]} {label}')
    fig.suptitle('Prospective | All structural methods at native evaluation seed 11500')
    phase_key(fig)
    save(fig, '09_reconstruction_methods')


def mechanics():
    result = read(FINAL)
    rows = result['outcomes']
    fields = list(result['references'])
    fig, axes = plt.subplots(1, len(fields), figsize=(10.5, 4.2), squeeze=False, layout='constrained')
    for ax, field in zip(axes.ravel(), fields, strict=True):
        values = [r for r in rows if r['field'] == field and r['complete']]
        refs = result['references'][field]
        ax.axvline(refs['X']['E_MPa'], color='#777777', linestyle='--', lw=.8)
        ax.axhline(refs['Y']['E_MPa'], color='#777777', linestyle='--', lw=.8)
        for row in values:
            m = METHODS.index(row['method'])
            ax.scatter(row['Ex_MPa'], row['Ey_MPa'], label=row['method'], color=PALETTE[m], s=58 - 4 * m,
                       marker=['o','s','^','v','D','P','x','+'][m])
        ax.set(xlabel='Apparent Ex (MPa)', ylabel='Apparent Ey (MPa)', title=field)
        ax.legend(frameon=False, fontsize=7)
    fig.suptitle('Prospective | H2 directional response at seed 11500')
    save(fig, '10_native_stiffness')

    d = read(DATA)['rows']
    ref = {r['field']: r for r in d if r['representation'] == 'REF'}
    fig, (a,b) = plt.subplots(1, 2, figsize=(10, 4), layout='constrained')
    for j, f in enumerate(ref):
        cohort = [r for r in d if r['field'] == f and r['strict_loss'] is not None]
        err = [50 * sum(abs(r['properties'][u] / ref[f]['properties'][u] - 1) for u in 'XY') for r in cohort]
        a.scatter([r['strict_loss'] for r in cohort], err, label=f, color=PALETTE[j], s=18)
    for j, field in enumerate(fields):
        cohort = [r for r in rows if r['field'] == field and r['complete'] and r['new_withheld_loss'] is not None]
        b.scatter([r['new_withheld_loss'] for r in cohort], [100 * r['joint_error'] for r in cohort],
                  label=field, color=PALETTE[j], s=25)
    for ax, title in [(a,'Discovery archive'),(b,'Prospective archive')]:
        ax.set(xlabel='Independent structural loss', ylabel='Joint directional error (%)', title=title)
        ax.legend(frameon=False, fontsize=7)
    save(fig,'11_structure_mechanics')

    direct = read(PICK)
    field = fields[0]
    selected = [r for r in rows if r['field'] == field]
    fig, (a,b) = plt.subplots(1, 2, figsize=(10, 4.05), layout='constrained')
    names = [r['method'] for r in selected]
    idx = np.arange(len(names))
    a.bar(idx, [100 * r['loss_by_cap']['0.1'] for r in selected], color=PALETTE[:len(names)])
    b.bar(idx, [sum(sum(bool(x) for x in item['directional_records'].values())
                    for item in direct['candidate_native_attempts']) if m == 'DIRECT' else 0 for m in names],
          color=PALETTE[:len(names)])
    for axis, label in [(a,'Held-out capped joint loss (%)'),(b,'Directional development queries')]:
        axis.set(xticks=idx, xticklabels=names, ylabel=label)
        axis.tick_params(axis='x', labelrotation=42)
    fig.suptitle(f'Prospective | {field}, direct calibration uses native target data')
    save(fig,'12_direct_benchmark')

    fig, (a,b) = plt.subplots(1, 2, figsize=(9, 3.7), layout='constrained')
    for i, (method, meshes) in enumerate(result['refinement'].items()):
        loss = [100 * meshes[h]['joint_error'] if meshes[h]['joint_error'] is not None else np.nan for h in ('H2','H3')]
        a.plot(['H2','H3'], loss, marker='o', color=PALETTE[i], label=method)
        for axis, style in [('X','-'),('Y','--')]:
            vals = [meshes[h][f'E{axis.lower()}_MPa'] for h in ('H2','H3')]
            b.plot(['H2','H3'], vals, style, marker='.', color=PALETTE[i], label=f'{method} {axis}')
    a.set_ylabel('Same-mesh joint loss (%)')
    b.set_ylabel('Apparent modulus (MPa)')
    for ax in (a,b):
        ax.legend(frameon=False, fontsize=7)
    fig.suptitle('Prospective | Identical-array numerical refinement')
    save(fig,'13_paired_refinement')

    fig, (a,b) = plt.subplots(1, 2, figsize=(9.5, 3.7), layout='constrained')
    for j, (method, mesh) in enumerate(result['refinement'].items()):
        for i, axis in enumerate('XY'):
            obs = mesh['H2']['phase_sharing'][axis]
            if obs:
                loc = j + (i - .5) * .28
                a.bar(loc, obs['2']['elastic_energy_share'], .26, color=PALETTE[i], label=axis if j == 0 else None)
                b.bar(loc, obs['1']['relative_Q95'], .26, color=PALETTE[i], label=axis if j == 0 else None)
    for axis, label in [(a,'Fiber elastic energy share'),(b,'Matrix von Mises Q95 / nominal stress')]:
        axis.set(xticks=range(len(result['refinement'])), xticklabels=list(result['refinement']), ylabel=label)
        axis.legend(frameon=False)
    fig.suptitle('Prospective | Native element-associated stress and energy')
    save(fig,'14_phase_stress_and_energy')

    fig, ax = plt.subplots(figsize=(6.1, 4.1), layout='constrained')
    for i, (method, by_direction) in enumerate(result['full_curves'].items()):
        for direction, observation in by_direction.items():
            if observation['accepted']:
                ax.plot(100 * np.asarray(observation['engineering_strains']), observation['nominal_MPa'],
                        marker=['o','s','^'][i], color=PALETTE[i], label=f'{method} {direction}')
    ax.set(xlabel='Achieved compressive strain (%)', ylabel='Nominal compressive stress (MPa)',
           title='Prospective | Five licensed H2 checkpoints')
    ax.legend(frameon=False)
    save(fig, '16_native_stress_strain')


def main():
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['discovery','confirmation','all'])
    stage = parser.parse_args().stage
    if stage in ('discovery', 'all'):
        schematic()
        historical()
        mechanisms()
        models()
    if stage in ('confirmation', 'all'):
        confirmation_geometry()
        mechanics()


if __name__ == '__main__':
    main()
