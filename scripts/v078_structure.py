"""Prospective structural endpoints and bounded realization evaluation for v0.7.8."""
import argparse
from itertools import combinations
from pathlib import Path
from statistics import mean
from time import perf_counter
import re

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from scipy.stats import wasserstein_distance

from scripts.v075_protocol import git
from scripts.v077_geometry import describe, finite_correlation, load_generator, regions, spanning, topology
from scripts.v078_cohort import COHORT
from scripts.v078_sources import REPO, RUN, array_sha, now, read, sha, write
from scripts.v078_transfer import HIST_COUNTS, LOCK, TRANSFER, adapter_path


PROTOCOL = RUN / 'protocol/STRUCTURAL_FROZEN.json'
SEED_FILE = RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json'
PRIVATE = RUN / 'heldout_geometry'
DECISIONS = RUN / 'protocol/FINAL_REPRESENTATIONS_FROZEN.json'
SHARED = RUN / 'descriptor_calibration'
SEEDS = {
    'qualification': list(range(10000, 10006)), 'development': list(range(10100, 10104)),
    'heldout': list(range(10200, 10210)), 'mechanical': list(range(10200, 10204)),
}
VISIBLE_SCALES = {
    'fiber.complete': 80., 'fiber.diameter_mean_px': 2., 'fiber.diameter_sd_px': 1.5,
    'fiber.centroid_nn_mean_px': 3., 'fiber.S2_x_minus_y_8': .025,
    'void.count4': 3., 'void.diameter_mean_px': 12.,
}
WITHHELD_SCALES = {
    'fiber.aspect_q90': .6, 'fiber.centroid_nn_cv': .16,
    'fiber.window_32px_fraction_sd': .055, 'fiber.window_16px_fraction_sd': .055,
    'fiber.S2_mean_16': .035, 'fiber.S2_mean_32': .035,
    'interface_density_0_1': .075, 'void.largest_component_fraction': .35,
    'void.aspect_q90': 1.1, 'fiber_void.fiber_pixels_within_2px_of_void_fraction': .015,
}
DISTRIBUTION_SCALES = {'fiber_diameter': 2., 'fiber_nn': 3., 'void_diameter': 12., 'fiber_fraction_32': .055}
RUNTIME_LIMIT = 90.
FAILURE_CAP = 5.
MIN_HAMMING = .10


def historical_seeds():
    head = read(RUN / 'protocol/FOUNDATION.json')['starting_head']
    names = git('ls-tree', '-r', '--name-only', '-z', head, 'experiments').decode().split('\0')
    seen = set()
    registries = {}
    for name in names:
        if match := re.search(r'(?:^|[/_])seed[_-]?(\d+)(?:[/_.-]|$)', name, re.I):
            seen.add(int(match[1]))
        path = REPO / name
        if path.name in ('EVALUATOR_ONLY_SEEDS.json', 'HISTORICAL_SEED_INVENTORY.json', 'MESH_PAIRED_SEEDS.json'):
            registries[name] = sha(path)
            seen.update(int(value) for value in re.findall(r'(?<![\d.])\d+(?![\d.])', path.read_text(encoding='utf-8')))
    return seen, registries


def hard_geometry(labels):
    obs = {}
    for name, i in (('fiber', 1), ('void', 2)):
        mask = labels == i
        rs = regions(mask)
        ids, _ = ndi.label(mask)
        obs[f'{name}.spans'] = bool(spanning(ids, 0) or spanning(ids, 1))
        obs[f'{name}.bbox_max'] = max(rs['max_bbox_x_px'], rs['max_bbox_y_px'])
        obs[f'{name}.noise_fraction'] = rs['noise_pixel_fraction'] or 0.
    return obs


def field_bounds(labels):
    before = hard_geometry(labels)
    return {
        name: {
            'permit_spanning_if_reference_spans': before[f'{name}.spans'],
            'max_component_extent_px': min(256, max(128 if name == 'fiber' else 80, before[f'{name}.bbox_max'] + 36)),
            'max_noise_fraction': max(.03, before[f'{name}.noise_fraction'] + .015),
        }
        for name in ('fiber', 'void')
    }


def visible(labels):
    fiber = labels == 1
    measured = {'fiber': regions(fiber), 'void': regions(labels == 2)}
    values = {}
    anisotropy = 'fiber.S2_x_minus_y_8'
    for key in VISIBLE_SCALES:
        if key == anisotropy:
            values[key] = finite_correlation(fiber, 8, 'x') - finite_correlation(fiber, 8, 'y')
        else:
            phase, stat = key.split('.', 1)
            values[key] = measured[phase][stat]
    return values


def withheld(labels):
    obs = describe(labels)
    out = {}
    for key in WITHHELD_SCALES:
        if key == 'interface_density_0_1':
            out[key] = obs['interfaces']['0_1'] / labels.size
        elif key == 'fiber.window_16px_fraction_sd':
            out[key] = float((labels == 1).reshape(16, 16, 16, 16).mean(axis=(1, 3)).std())
        elif 'S2_mean' in key:
            lag = int(key.rsplit('_', 1)[1])
            out[key] = mean(finite_correlation(labels == 1, lag, axis) for axis in ('x', 'y'))
        else:
            phase, stat = key.split('.', 1)
            out[key] = obs[phase][stat]
    return out


def distributions(labels):
    values = {}
    for phase, code in (('fiber', 1), ('void', 2)):
        ids, n = ndi.label(labels == code)
        areas = np.bincount(ids.ravel(), minlength=n + 1)
        censored = np.unique(np.r_[ids[0], ids[-1], ids[:, 0], ids[:, -1]])
        areas[censored] = 0
        areas[0] = 0
        indices = np.flatnonzero(areas)
        values[f'{phase}_diameter'] = (2 * np.sqrt(areas[indices] / np.pi)).tolist()
        if phase == 'fiber':
            centers = ndi.center_of_mass(np.ones_like(labels), ids, indices) if len(indices) > 1 else []
            values['fiber_nn'] = cKDTree(centers).query(centers, k=2)[0][:, 1].tolist() if len(centers) else []
    values['fiber_fraction_32'] = (labels == 1).reshape(8, 32, 8, 32).mean(axis=(1, 3)).ravel().tolist()
    return values


def score(observed, reference, scales, cap=FAILURE_CAP):
    result = {}
    for key, ref in reference.items():
        if ref is None:
            result[key] = None
        elif observed.get(key) is None:
            result[key] = cap
        else:
            result[key] = min(cap, abs(observed[key] - ref) / scales[key])
    used = [value for value in result.values() if value is not None]
    return {'loss': mean(used) if used else None, 'errors_by_descriptor': result}


def distribution_error(observed, reference):
    return {
        key: min(FAILURE_CAP, wasserstein_distance(observed[key], values) / DISTRIBUTION_SCALES[key])
        if observed[key] and values else FAILURE_CAP if values else None
        for key, values in reference.items()
    }


def reference_labels(field):
    path = REPO / field['categorical_array_path']
    if sha(path) != field['categorical_array_sha256']:
        raise ValueError('Sealed reference raster differs from source manifest')
    return np.load(path, allow_pickle=False)


def register():
    if PROTOCOL.exists():
        raise FileExistsError('Structural protocol already sealed')
    seen, registries = historical_seeds()
    if seen & set().union(*map(set, SEEDS.values())):
        raise ValueError('Historical seed collision')
    source = read(COHORT)['sampled_fields']
    fields = {}
    for ref, item in source.items():
        labels = reference_labels(item)
        fields[ref] = {'visible_target': visible(labels), 'counts': item['exact_phase_counts'], 'hard_bounds': field_bounds(labels)}
    write(SEED_FILE, SEEDS)
    write(PROTOCOL, {
        'frozen_utc': now(), 'cohort_sha256': sha(COHORT), 'adapter_sha256': sha(LOCK),
        'replay_sha256': sha(TRANSFER / 'HISTORICAL_REPLAY.json'), 'source_sha256': sha(__file__),
        'selection_inputs': fields, 'visible_scales': VISIBLE_SCALES, 'withheld_scales': WITHHELD_SCALES,
        'distribution_scales': DISTRIBUTION_SCALES, 'score_weighting': 'Equal defined descriptor weights within each endpoint.',
        'absent_reference_policy': 'Undefined source descriptor is omitted equally across methods. A generated undefined value for a defined source receives the cap.',
        'hard_failure_loss': FAILURE_CAP, 'minimum_pairwise_label_hamming': MIN_HAMMING,
        'runtime_bound_seconds': RUNTIME_LIMIT, 'seeds_sha256': sha(SEED_FILE),
        'historical_seed_audit': {'filename_and_registry_unique_integers': len(seen), 'registered_paths': registries, 'overlap': []},
        'primary_structural': 'All-attempt held-out normalized withheld descriptor score, aggregated by generator then archive field.',
        'selection_rule': 'Lowest visible all-attempt loss among fully eligible candidates over fixed development seeds, earliest proposal wins exact ties.',
        'hard_feasibility': 'Correct native exact counts, seed replay, one edge-connected solid spanning both axes, public field-conditioned bounds on spanning, extent and fragments, and pairwise label diversity.',
        'context_boundary': 'Development metrics and visible reference values are available before selection. The withheld target metrics are derived only after representation selection and never sent to models.',
    })


def verify():
    state = read(PROTOCOL)
    for p, expect in ((COHORT, state['cohort_sha256']), (LOCK, state['adapter_sha256']),
                      (Path(__file__), state['source_sha256']), (SEED_FILE, state['seeds_sha256'])):
        if sha(p) != expect:
            raise ValueError(f'Frozen structural identity changed: {p}')
    return state


def eligible(labels, counts, bounds):
    if labels.shape != (256, 256) or labels.dtype != np.uint8:
        return ['NATIVE_ARRAY_CONTRACT']
    if any(int((labels == int(k)).sum()) != n for k, n in counts.items()):
        return ['EXACT_COMPOSITION']
    failures = []
    if not topology(labels != 2)['jointly_admissible']:
        failures.append('SOLID_NOT_FOUR_CONNECTED_IN_BOTH_DIRECTIONS')
    geometry = hard_geometry(labels)
    for phase, rule in bounds.items():
        if geometry[f'{phase}.spans'] and not rule['permit_spanning_if_reference_spans']:
            failures.append(f'{phase}.spanning_band')
        if geometry[f'{phase}.bbox_max'] > rule['max_component_extent_px']:
            failures.append(f'{phase}.component_extent')
        if geometry[f'{phase}.noise_fraction'] > rule['max_noise_fraction']:
            failures.append(f'{phase}.fragmentation')
    return failures


def realize(module, seed, parameters, field, folder, partition, source_sha):
    result = folder / f'seed_{seed}.json'
    array_path = result.with_suffix('.npy')
    field_data = read(PROTOCOL)['selection_inputs'][field]
    identity = {'source_sha256': source_sha, 'parameters': parameters, 'field': field, 'partition': partition,
                'protocol_sha256': sha(PROTOCOL), 'seed': seed}
    if result.exists():
        row = read(result)
        if row['identity'] != identity or (row.get('array_sha256') and sha(array_path) != row['array_sha256']):
            raise ValueError('Sealed realization differs from stored run')
        return row
    row = {'identity': identity, 'status': 'FAILED', 'visible_loss': FAILURE_CAP}
    tick = perf_counter()
    try:
        labels = module.generate_microstructure(seed, parameters.copy())
        first_seconds = perf_counter() - tick
        replay = module.generate_microstructure(seed, parameters.copy())
        if not isinstance(labels, np.ndarray):
            raise TypeError('Required ndarray output')
        if labels.dtype.hasobject:
            raise ValueError('Refused pickled object array')
        folder.mkdir(parents=True, exist_ok=True)
        np.save(array_path, labels, allow_pickle=False)
        row.update(array_sha256=sha(array_path), relative_array_path=array_path.relative_to(REPO).as_posix(),
                   semantic_sha256=array_sha(labels), generator_seconds=first_seconds)
        failures = eligible(labels, field_data['counts'], field_data['hard_bounds'])
        if first_seconds > RUNTIME_LIMIT:
            failures.append('GENERATION_TIMEOUT')
        if not np.array_equal(labels, replay):
            failures.append('NONDETERMINISTIC')
        row['failures'] = failures
        if labels.shape == (256, 256) and labels.dtype == np.uint8 and np.isin(labels, [0, 1, 2]).all():
            summaries = visible(labels)
            detail = score(summaries, field_data['visible_target'], VISIBLE_SCALES)
            row.update(visible=summaries, visible_error=detail,
                       observed_counts={str(k): int((labels == k).sum()) for k in (0, 1, 2)})
            if not failures:
                row.update(status='ELIGIBLE', visible_loss=detail['loss'])
            if partition == 'heldout':
                target = reference_labels(read(COHORT)['sampled_fields'][field])
                metrics = withheld(labels)
                errors = score(metrics, withheld(target), WITHHELD_SCALES)
                dists = distribution_error(distributions(labels), distributions(target))
                row.update(withheld=metrics, withheld_error=errors, distribution_errors=dists,
                           withheld_loss=FAILURE_CAP if failures else errors['loss'])
    except Exception as error:
        row['failures'] = [f'{type(error).__name__}: {error}']
    if partition == 'heldout' and 'withheld_loss' not in row:
        row['withheld_loss'] = FAILURE_CAP
    row['evaluation_seconds'] = perf_counter() - tick
    write(result, row)
    return row


def make_summary(rows):
    accepted = [r for r in rows if r['status'] == 'ELIGIBLE']
    arrays = [np.load(REPO / r['relative_array_path'], allow_pickle=False) for r in accepted]
    diversity = min((float(np.mean(a != b)) for a, b in combinations(arrays, 2)), default=0.)
    output = {'attempted': len(rows), 'accepted': len(accepted), 'min_hamming': diversity,
              'eligible': len(accepted) == len(rows) and diversity >= MIN_HAMMING,
              'visible_loss': mean(r['visible_loss'] for r in rows), 'rows': rows}
    if rows and 'withheld_loss' in rows[0]:
        output['withheld_loss'] = mean(r['withheld_loss'] for r in rows)
    return output


def run_candidate(source, parameters, field, folder, partition):
    verify()
    seal = read(DECISIONS) if partition == 'heldout' else None
    if seal and seal['structural_protocol_sha256'] != sha(PROTOCOL):
        raise ValueError('Final decisions are not sealed for this structural protocol')
    if seal and not any(row['source_sha256'] == sha(source) and row['parameters'] == parameters and row['field'] == field
                        for row in seal['selections']):
        raise ValueError('Candidate is outside the frozen held-out cohort')
    seeds = read(SEED_FILE)[partition]
    module = load_generator(source)
    rows = [realize(module, seed, parameters, field, folder, partition, sha(source)) for seed in seeds]
    result = make_summary(rows)
    write(folder / 'SUMMARY.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('register',))
    parser.parse_args()
    register()
