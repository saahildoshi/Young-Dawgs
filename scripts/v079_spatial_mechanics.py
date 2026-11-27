"""Compare native stress and energy on identical finite source-pixel tiles."""
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from scripts.v078_sources import REPO, read, sha, write
from scripts.v079_discovery import csv_write
from scripts.v079_discovery_native import PLAN, RESULT
from scripts.v079_protocol import RUN

ROOT = RUN / 'mesh_verification/fixed_pixel_regions'
TILE = 16


def extract(native, array_path):
    """Undo the X-load rotation and aggregate APDL element quantities onto source tiles."""
    path = Path(native['native_field_path'])
    if not native['accepted'] or sha(path) != native['independent_field_sha256']:
        raise ValueError('Native field cannot be authenticated')
    if sha(array_path) != native['identity']['geometry_array_sha256']:
        raise ValueError('Native geometry hash changed')
    labels = np.load(array_path, allow_pickle=False)
    axis = native['identity']['direction']
    k = native['frame']['refinement_per_source_axis']
    rotated = np.rot90(labels) if axis == 'X' else labels
    raw = np.flipud(np.repeat(np.repeat(rotated, k, 0), k, 1))
    actual = np.loadtxt(path, delimiter=',', usecols=(0, 1, 3, 5, 10, 11), ndmin=2)
    material = actual[:, 1].astype(int)
    solid = raw != 2
    if (not np.array_equal(actual[:, 0], np.arange(1, len(actual) + 1)) or
            not np.array_equal(raw[solid] + 1, material)):
        raise ValueError('Native field order or native phase map changed')
    final_nominal = native['nominal_MPa'][-1]
    abs_columns = {
        'matrix_area': (material == 1) * actual[:, 5],
        'fiber_area': (material == 2) * actual[:, 5],
        'matrix_axial_integral': (material == 1) * (-actual[:, 2]) * actual[:, 5] / final_nominal,
        'matrix_equivalent_integral': (material == 1) * actual[:, 3] * actual[:, 5] / final_nominal,
        'fiber_axial_integral': (material == 2) * (-actual[:, 2]) * actual[:, 5] / final_nominal,
        'matrix_energy': (material == 1) * actual[:, 4],
        'fiber_energy': (material == 2) * actual[:, 4],
    }
    values = {}
    for name, column in abs_columns.items():
        raster = np.zeros_like(raw, dtype=float)
        raster[solid] = column
        orig_frame = np.flipud(raster)
        if axis == 'X':
            orig_frame = np.rot90(orig_frame, -1)
        tile_count = len(labels) // TILE
        values[name] = orig_frame.reshape(tile_count, TILE * k, tile_count, TILE * k).sum(axis=(1, 3))
    assert np.isclose(values['matrix_area'].sum(), np.mean(labels == 0), rtol=1e-7)
    assert np.isclose(values['fiber_area'].sum(), np.mean(labels == 1), rtol=1e-7)
    assert np.isclose((values['matrix_axial_integral'] + values['fiber_axial_integral']).sum(), 1., rtol=.001)
    total = values['matrix_energy'].sum() + values['fiber_energy'].sum()
    check = abs(values['fiber_energy'].sum() / total - native['phase_results']['2']['elastic_energy_share'])
    assert check < 1e-8
    return values


def execute():
    if not RESULT.exists():
        raise FileNotFoundError('Active mechanism native results are required')
    case_list = read(PLAN)['cases']
    index = {(r['field'], r['arm']): r for r in case_list}
    all_maps = {}
    compact = []
    for row in read(RESULT)['observations']:
        if row['field'] != 'F1_EXT_02' or not row['complete']:
            continue
        reg = index[row['field'], row['arm']]
        mesh = str(row['mesh'])
        for axis, path in row['native_compact'].items():
            source = REPO / reg['geometry']['array_path']
            key = row['arm'], mesh, axis
            all_maps[key] = extract(read(REPO / path), source)
            compact.append({'identity': key, 'native_record': path, 'native_record_sha256': sha(REPO / path)})
            reference_key = 'REF', mesh, axis
            if reference_key not in all_maps:
                locked = reg['reference_records'][mesh][axis]
                record = read(REPO / locked['path'])
                ref_source = RUN.parent.parent / 'pipeline_v0.7.8/run_001/f1_external_references/F1_EXT_02/evaluation_only_labels.npy'
                all_maps[reference_key] = extract(record, ref_source)
                compact.append({'identity': reference_key, 'native_record': locked['path'], 'native_record_sha256': locked['sha256']})
    ROOT.mkdir(parents=True, exist_ok=True)
    for key, array in all_maps.items():
        np.savez_compressed(ROOT / ('_'.join(key) + '.npz'), **array)
    metrics = []
    for arm in ('REF', 'ORIGINAL', 'RANKED_VOID'):
        for axis in 'XY':
            a, b = [all_maps.get((arm, mesh, axis)) for mesh in ('2','3')]
            if a is None or b is None:
                continue
            for column in ('matrix_axial_integral','matrix_equivalent_integral','fiber_axial_integral','matrix_energy','fiber_energy'):
                reference = a[column]
                denominator = np.abs(reference).sum()
                metrics.append({'scope': 'Discovery F1_EXT_02', 'arm': arm, 'axis': axis, 'quantity': column,
                                'h2_h3_l1_tile_difference_over_h2_total': float(np.abs(b[column] - reference).sum() / denominator),
                                'h2_total': float(reference.sum()), 'h3_total': float(b[column].sum())})
    write(ROOT / 'FIXED_PIXEL_VALIDATION.json', {'sources': compact, 'tiles': '16×16 original pixels aligned in X/Y',
                                                'units': 'Normalized stress integrals and native elastic energy.',
                                                'mesh_difference': metrics})
    csv_write(ROOT / 'FIXED_PIXEL_VALIDATION.csv', metrics)
    methods = ('REF','ORIGINAL','RANKED_VOID')
    if all((m,'2','Y') in all_maps for m in methods):
        fig, axes = plt.subplots(2, len(methods), figsize=(9, 5.5), layout='constrained')
        stress_max = max(np.max(all_maps[m,'2','Y']['matrix_equivalent_integral']) for m in methods)
        for col, m in enumerate(methods):
            source = all_maps[m,'2','Y']
            stress = axes[0,col].imshow(source['matrix_equivalent_integral'], vmin=0, vmax=stress_max, cmap='cividis')
            energy = source['fiber_energy'] / (source['fiber_energy'] + source['matrix_energy'])
            sharing = axes[1,col].imshow(energy, vmin=0, vmax=1, cmap='viridis')
            axes[0,col].set_title(m.replace('_',' '))
            for ax in axes[:,col]:
                ax.set(xticks=[], yticks=[])
        fig.colorbar(stress, ax=list(axes[0]), label='Tile integral of matrix von Mises / nominal stress')
        fig.colorbar(sharing, ax=list(axes[1]), label='Tile fiber share of elastic energy')
        fig.suptitle('Discovery | F1_EXT_02 native H2 Y-load maps on fixed source tiles')
        figure_root = RUN / 'manuscript_figures'
        for ext in ('png','pdf'):
            fig.savefig(figure_root / f'15_active_mechanism_native_fields.{ext}', dpi=190)
        plt.close(fig)
    print(len(metrics), 'verified fixed-tile comparisons', flush=True)


if __name__ == '__main__':
    execute()
