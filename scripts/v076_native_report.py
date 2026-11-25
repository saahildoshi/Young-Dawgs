"""Build qualification and numerical figures from accepted native data."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
import numpy as np

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v076_cohorts import CATALOG_TARGET_CHECK
from scripts.v076_evaluation import REFINEMENT
from scripts.v076_mechanics import PROTOCOL, ROUTE
from scripts.v076_protocol import DOC, RUN

FIG = RUN / 'figures'
PALETTE = ['#263c59', '#a5432c', '#197564', '#886b37']


def figure(fig, name):
    for extension in ('png', 'pdf'):
        fig.savefig(FIG / f'{name}.{extension}', dpi=220, bbox_inches='tight')
    plt.close(fig)


def doc(name, content):
    (DOC / name).write_text(content, encoding='utf-8', newline='\n')


def full_outputs(route):
    responses = {}
    for label, row in route['comparisons'].items():
        key = row['mechanical_keys']['full']
        cache = read(RUN / 'mechanical_cache' / f'{key}.json')
        response_file = REPO / cache['native_result']
        if sha(response_file) != cache['native_record_sha256']:
            raise ValueError('Qualification response changed')
        record = read(response_file)
        source = Path(record['source_directory'])
        post = Path(record['independent_readback_directory'])
        for path, expected in ((source / 'elastic.rst', record['native_result_sha256']),
                               (source / 'model.db', record['native_database_sha256']),
                               (post / 'fields.csv', record['native_fields_sha256'])):
            if sha(path) != expected:
                raise ValueError(f'Altered archived native artifact: {path}')
        responses[label] = record
    return responses


def qualification():
    route = read(ROUTE)
    if route['protocol_sha256'] != sha(PROTOCOL) or not route['route']:
        raise ValueError('Mechanical qualification missing')
    maximum = max(r['relative_difference'] for r in route['comparisons'].values()
                  if r['relative_difference'] is not None)
    lines = ['| Configuration | Five-point slope (MPa) | One-point secant (MPa) | Relative difference |',
             '|---|---:|---:|---:|']
    for label, value in route['comparisons'].items():
        lines.append(f'| {value["configuration"]} ({label.replace("_", " ")}) | '
                     f'{value["full_MPa"]:.6f} | {value["scalar_MPa"]:.6f} | {value["relative_difference"]:.3g} |')
    doc('V0_7_6_MECHANICAL_EVALUATOR_QUALIFICATION.md',
        '# v0.7.6 native H2 evaluator qualification\n\n'
        f'The licensed ANSYS Mechanical APDL 2024 R1 qualification selected the **{route["route"]}** route. '
        f'The maximum relative difference across the four prospective H2 comparisons was {maximum:.3g}. '
        f'The registered tolerance was {route["tolerance"]:.2%}. Across {route["historical_controls"]} '
        'inherited accepted response records, the maximum historical secant-to-slope relative difference was '
        f'{route["historical_maximum_secant_vs_slope_relative"]:.3g}.\n\n'
        + '\n'.join(lines) + '\n\n'
        'Each row represents a separately licensed five-checkpoint solve and a separate licensed 0.5% '
        'solve on the same categorical geometry. Independent read-only RST reopening reproduced the '
        'actual exports. The qualification checks include phase assignments, fixed plane-stress settings, '
        'native mesh identity, prescribed displacements, signed reaction balance, and energy consistency. '
        'The primary one-point result is the measured secant to zero. The field figures use the separately '
        'solved five-checkpoint cases. The comparison checks reduction to one equilibrium point within this '
        'linear model. Mesh discretization is assessed separately.\n')
    return route


def native_figure(route):
    responses = full_outputs(route)
    order = [name for name in ('baseline', 'horizontal', 'vertical', 'shape_or_dispersion') if name in responses]
    n = len(order)
    fig = plt.figure(figsize=(12, 7.2), layout='constrained')
    grid = fig.add_gridspec(2, n, height_ratios=[1, 1.25])
    curve = fig.add_subplot(grid[0, :2])
    share = fig.add_subplot(grid[0, 2:])
    field_data = []
    for key in order:
        record = responses[key]
        post = Path(record['independent_readback_directory'])
        fields = np.loadtxt(post / 'fields.csv', delimiter=',', usecols=(3, 5))
        nx = int(round(len(fields) ** .5))
        field_data.append(fields[:, 0].reshape(nx, nx))
    combined = np.concatenate([x.ravel() for x in field_data])
    vmin, vmax = np.percentile(combined, [1, 99])
    maps = []
    plotting_data = {}
    for index, key in enumerate(order):
        color = PALETTE[index]
        record = responses[key]
        config = route['comparisons'][key]['configuration']
        strain = np.asarray(record['engineering_strains'])
        curve.plot(100 * strain, record['nominal_stresses_MPa'], 'o-', lw=1, ms=4, color=color, label=config)
        phase = record['phase_results']
        matrix, reinf = [phase[str(phase_id)]['elastic_energy_fraction'] for phase_id in (1, 2)]
        share.barh(index, matrix, color='#8e9bac')
        share.barh(index, reinf, left=matrix, color='#a5432c')
        ax = fig.add_subplot(grid[1, index])
        maps.append(ax)
        im = ax.imshow(field_data[index], cmap='RdBu_r', vmin=vmin, vmax=vmax,
                       origin='lower', extent=(0, 1, 0, 1))
        ax.set_title(config + ' · ' + key.replace('_', ' '), fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
        plotting_data[key] = {'configuration': config, 'strain': strain.tolist(),
            'nominal_stress_MPa': record['nominal_stresses_MPa'], 'phase_results': phase,
            'native_fields_sha256': record['native_fields_sha256'],
            'native_database_sha256': record['native_database_sha256'],
            'fields_path': str(Path(record['independent_readback_directory']) / 'fields.csv')}
    curve.set(xlabel='Compressive engineering strain (%)', ylabel='Nominal compressive stress (MPa)',
              title='Actual five-checkpoint native responses')
    curve.legend(frameon=False, ncols=2)
    share.set(xlim=(0, 1), xlabel='Share of total elastic strain energy', title='Phase-level energy sharing',
              yticks=range(n), yticklabels=[route['comparisons'][k]['configuration'] for k in order])
    share.legend(['Matrix', 'Reinforcement'], frameon=False, loc='lower center', bbox_to_anchor=(.5, -.52), ncols=2)
    fig.colorbar(im, ax=maps, location='bottom', shrink=.72, aspect=35, extend='both',
                label='Element-average axial stress σyy at 0.5% strain (MPa)')
    fig.suptitle('Native H2 mechanics on prospectively selected P3 morphologies', fontsize=15)
    figure(fig, '10_native_mechanics_calibration')
    write(FIG / '10_native_mechanics_calibration_DATA.json', {
        'color_limits_joint_1st_and_99th_percentile_MPa': [float(vmin), float(vmax)], 'configurations': plotting_data})


def deformation_figure(route):
    """Plot source and displaced boundaries using native coordinates at scale 1."""
    responses = full_outputs(route)
    fig, axes = plt.subplots(1, len(responses), figsize=(12, 3.5), layout='constrained')
    data = {}
    for ax, (label, result) in zip(axes, responses.items()):
        post = Path(result['independent_readback_directory'])
        source = Path(result['source_directory'])
        path = post / 'nodes.csv'
        evidence = read(RUN / 'native_result_manifests' / source.name / 'NATIVE_ARTIFACTS.json')
        if sha(path) != evidence['nodes.csv']['sha256']:
            raise ValueError('Independently read nodal coordinates changed')
        vals = np.loadtxt(path, delimiter=',', usecols=(1, 2, 3, 4))
        n = int(round(len(vals) ** .5))
        grid = vals.reshape(n, n, 4)
        boundary = np.concatenate((grid[0], grid[1:, -1], grid[-1, -2::-1],
                                   grid[-2:0:-1, 0], grid[0, :1]))
        ax.plot(boundary[:, 0], boundary[:, 1], color='#444444', lw=1, ls='--', label='Undeformed')
        ax.plot(boundary[:, 0] + boundary[:, 2], boundary[:, 1] + boundary[:, 3],
                color='#a5432c', lw=1, label='Deformed, 1×')
        config = route['comparisons'][label]['configuration']
        ax.set(xlim=(-.01, 1.01), ylim=(-.01, 1.01), aspect='equal', title=config,
               xlabel='Computational x (mm)', xticks=(0, .5, 1), yticks=(0, .5, 1))
        data[config] = {'max_abs_UX_mm': float(np.max(np.abs(vals[:, 2]))),
                        'max_abs_UY_mm': float(np.max(np.abs(vals[:, 3]))),
                        'scale': 1, 'nodes_csv_sha256': sha(path)}
    axes[0].set_ylabel('Computational y (mm)')
    axes[-1].legend(frameon=False, fontsize=7, loc='lower center')
    fig.suptitle('True-scale displacement boundaries at 0.5% compression', fontsize=14)
    figure(fig, '10b_native_true_scale_deformation')
    write(FIG / '10b_native_true_scale_deformation_DATA.json', data)


def target_report():
    check = read(CATALOG_TARGET_CHECK)
    targets = check['registered_targets_MPa']
    rows = ['| Configuration | Accepted / attempted | H2 mean (MPa) | H2 sample SD (MPa) | A ±2% hits | B ±2% hits |',
            '|---|---:|---:|---:|---:|---:|']
    for name, values in check['configurations'].items():
        a, b = (values['scores'][target]['0.1'] for target in ('A', 'B'))
        average = f'{a["mean_MPa"]:.3f}' if a['mean_MPa'] is not None else 'Unavailable'
        sd = f'{a["sample_SD_MPa"]:.3f}' if a['sample_SD_MPa'] is not None else 'Unavailable'
        rows.append(f'| {name} | {a["accepted"]} / {a["attempted"]} | {average} | {sd} | {a["hits"]["0.02"]} | {b["hits"]["0.02"]} |')
    doc('V0_7_6_TARGET_REGISTRATION.md',
        '# v0.7.6 mechanical targets\n\n'
        f'Target A was fixed at {targets["A"]} MPa and target B at {targets["B"]} MPa before new mechanics. '
        'Earlier H1 observations motivated these values. The registered ±2% and ±1% bands are inclusive. '
        'The primary loss is the mean capped absolute relative target error, with a 10% per-attempt cap '
        'and failure penalty. The registered sensitivity caps and penalties are 5% and 20%.\n\n'
        '## Private development-only attainability check\n\n'
        + '\n'.join(rows) + '\n\n'
        'The selected baseline and orientation variants supply limited evidence about the attainable '
        'range. The two targets remained fixed. This evidence was private to the evaluator and was '
        'excluded from every initial model prompt. The final independent cohort evaluates catalogue attainability separately.\n')


def refinement_report():
    records = read(REFINEMENT)
    cols = ['configuration_id', 'H1_modulus_MPa', 'H2_modulus_MPa', 'relative_H2_minus_H1']
    table = []
    for label, row in records.items():
        results = [row['by_mesh'][str(i)]['apparent_modulus_MPa'] for i in (1, 2)]
        table.append([row['configuration_id'], *results, row['relative_H2_minus_H1']])
    with (FIG / '09_calibration_refinement_DATA.csv').open('w', encoding='utf-8', newline='') as stream:
        csv_out = csv.writer(stream, lineterminator='\n')
        csv_out.writerow(cols)
        csv_out.writerows(table)
    fig, ax = plt.subplots(figsize=(6.5, 3.7), layout='constrained')
    for index, (name, h1, h2, change) in enumerate(table):
        if change is not None:
            ax.plot([1, 2], [h1, h2], 'o-', label=f'{name} ({change:+.2%})', color=PALETTE[index])
    ax.set(xticks=[1, 2], xticklabels=['H1', 'H2'], ylabel='Apparent axial modulus (MPa)',
           title='Identical P3 geometry, independent H1 and H2 solves')
    ax.legend(frameon=False, title='Configuration (relative change)')
    figure(fig, '09_calibration_refinement')
    lines = ['| Configuration | H1 (MPa) | H2 (MPa) | Relative difference |', '|---|---:|---:|---:|']
    for name, h1, h2, diff in table:
        lines.append(f'| {name} | {h1:.3f} | {h2:.3f} | {diff:+.3%} |' if diff is not None
                     else f'| {name} | {h1} | {h2} | Unavailable |')
    doc('V0_7_6_NUMERICAL_VERIFICATION.md',
        '# v0.7.6 numerical verification\n\n'
        'H1 and H2 were solved on the same seed-8000 categorical geometry for each of the four registered '
        'calibration exemplars. Each value is the fitted slope of five licensed equilibria, independently '
        'reopened from its RST. H3 was omitted to reserve native resources for the experiment. The two mesh '
        'levels characterize observed sensitivity for these specimens only.\n\n'
        + '\n'.join(lines) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('qualification', 'targets', 'refinement'))
    args = parser.parse_args()
    if args.stage == 'qualification':
        route = qualification()
        native_figure(route)
        deformation_figure(route)
    elif args.stage == 'targets':
        target_report()
    else:
        refinement_report()
