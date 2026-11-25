"""Derive the fixed generator and qualify a catalog using geometry alone."""
import argparse
import hashlib
import importlib.util
from statistics import mean
import time

import numpy as np

from metamaterial_eval.composites.morphology_v073 import describe, flattened
from scripts.v070_protocol import read, sha, write
from scripts.v072_experiment import diversity, observe
from scripts.v073_envelope import feasibility
from scripts.v073_prepare import save_array
from scripts.v076_protocol import DOC, PARENT, PARENT_SHA, POLICY_SHA, REFERENCE, RUN, SEEDS, now

GENERATOR = RUN / 'parameterized_generator' / 'generator.py'
CANDIDATES = RUN / 'design_catalog' / 'PROSPECTIVE_CANDIDATES.json'
CATALOG = RUN / 'design_catalog' / 'CATALOG_FROZEN.json'
POLICY = RUN / 'protocol' / 'FEASIBILITY_FROZEN.json'
SOURCE = RUN / 'parameterized_generator' / 'SOURCE_FROZEN.json'
METRICS = {
    'complete_regions': 'complete_regions',
    'diameter_mean_px': 'diameter_mean_px',
    'diameter_std_px': 'diameter_std_px',
    'aspect': 'all_observed.area_weighted_aspect',
    'aspect_p95': 'all_observed.area_weighted_aspect_p95',
    'aspect_tail_gt3': 'all_observed.area_fraction_aspect_gt3',
    'axial_order': 'all_observed.axial_order',
    'vertical_alignment': 'all_observed.vertical_alignment',
    'long_range_s2_difference': 'long_range_abs_S2_difference',
    'row_occupancy_max_16px': 'strips.16.row_max',
    'column_occupancy_max_16px': 'strips.16.column_max',
    'gap_dilation_2px_largest': 'gap_dilation.2.largest_fraction',
    'gap_run_x': 'limited_gap_run_x',
    'gap_run_y': 'limited_gap_run_y',
    'nn_mean_px': 'nearest_neighbor_mean_px',
    'nn_cv': 'nearest_neighbor_cv',
    'interface_density': 'interface_density',
}


def prospective():
    variants = [(a, k, deg, 1.0) for a in (1.0, .90, 1.20)
                for k, deg in ((0.0, 0.0), (1.0, 0.0), (1.0, 90.0))]
    variants.extend((1.0, 0.0, 0.0, scale) for scale in (0.0, .55, 1.35))
    return {f'D{index:02d}': dict(zip(('aspect_scale', 'orientation_kappa', 'orientation_degrees',
                                      'placement_field_scale'), values))
            for index, values in enumerate(variants)}


def derived_source():
    if sha(PARENT) != PARENT_SHA:
        raise ValueError('Parent generator hash changed')
    source = PARENT.read_text(encoding='utf-8')
    substitutions = (
        ('def _particle(rng, area):', 'def _particle(rng, area, aspect_scale, kappa, angle):'),
        ('1.05, 3.8)', '1.05, 3.8) * aspect_scale'),
        ('    a = rng.uniform(0, np.pi)', '    a = rng.uniform(0, np.pi) if kappa == 0 else rng.vonmises(2 * angle, kappa) / 2'),
        ('    # Sample the complete-region diameter distribution.',
         '    field *= parameters["placement_field_scale"]\n'
         '    shape = (parameters["aspect_scale"], parameters["orientation_kappa"],\n'
         '             np.deg2rad(parameters["orientation_degrees"]))\n\n'
         '    # Sample the complete-region diameter distribution.'),
        ('_particle(rng, np.pi * v*v / 4)', '_particle(rng, np.pi * v*v / 4, *shape)'),
        ('        shape = _particle(rng, target * rng.uniform(1.45, 1.95))\n'
         '        remaining -= _place(rng, canvas, shape, field, True, target)',
         '        boundary_shape = _particle(rng, target * rng.uniform(1.45, 1.95), *shape)\n'
         '        remaining -= _place(rng, canvas, boundary_shape, field, True, target)'),
        ('def generate_microstructure(seed, parameters):',
         'IDENTITY = "P3_PARAMETRIC_FROZEN_V076"\n'
         'MAX_CANDIDATES = 8\n'
         'PARAMETER_BOUNDS = {"aspect_scale": (0.90, 1.20), "orientation_kappa": (0.0, 1.0),\n'
         '                    "orientation_degrees": (0.0, 90.0), "placement_field_scale": (0.0, 1.35)}\n'
         'DEFAULT_PARAMETERS = {"aspect_scale": 1.0, "orientation_kappa": 0.0,\n'
         '                      "orientation_degrees": 0.0, "placement_field_scale": 1.0}\n\n\n'
         'def generate_microstructure(seed, parameters):'),
        ('    for attempt in range(8):', '    for _ in range(MAX_CANDIDATES):'),
        ('        try:a=_generate_candidate(candidate_seed,{})', '        try:a=_generate_candidate(candidate_seed, params)'),
        ('    """At most8 actual geometry candidates from a deterministic local RNG stream."""\n    rng',
         '    """Use a bounded local RNG stream to construct an exact P3 categorical field."""\n'
         '    if set(parameters) - DEFAULT_PARAMETERS.keys():\n'
         '        raise ValueError("Unrecognized morphology parameter")\n'
         '    params = DEFAULT_PARAMETERS | parameters\n'
         '    for key, (lo, hi) in PARAMETER_BOUNDS.items():\n'
         '        value = params[key]\n'
         '        if type(value) not in (float, int) or not lo <= value <= hi:\n'
         '            raise ValueError(f"Out of range morphology parameter: {key}")\n'
         '    rng'),
    )
    for old, new in substitutions:
        if source.count(old) != 1:
            raise ValueError(f'Unexpected parent source extent: {old}')
        source = source.replace(old, new)
    compile(source, GENERATOR.name, 'exec')
    return source


def prepare():
    if SOURCE.exists() or GENERATOR.exists() or CANDIDATES.exists():
        raise FileExistsError('Source or prospective catalog already registered')
    foundation = RUN / 'protocol' / 'FOUNDATION.json'
    assert foundation.is_file() and sha(POLICY) == POLICY_SHA
    source = derived_source()
    GENERATOR.parent.mkdir(parents=True, exist_ok=True)
    GENERATOR.write_text(source, encoding='utf-8', newline='\n')
    write(SOURCE, {'identity': 'P3_PARAMETRIC_FROZEN_V076', 'sha256': sha(GENERATOR),
        'parent_sha256': PARENT_SHA, 'policy_sha256': sha(POLICY), 'maximum_candidates': 8,
        'frozen_utc': now(), 'no_mechanics': True})
    write(CANDIDATES, {'frozen_utc': now(), 'parameter_vectors': prospective(),
        'admission': 'All 12 calibration outputs feasible and deterministic with qualified diversity; distinct parameter settings',
        'selection_uses_mechanics': False, 'seed_registry_sha256': sha(RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json')})


def generator():
    if sha(GENERATOR) != read(SOURCE)['sha256'] or sha(POLICY) != POLICY_SHA:
        raise ValueError('Frozen source or policy changed')
    spec = importlib.util.spec_from_file_location('p3_parametric_v076', GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def metric_values(row):
    data = {**row['descriptors'], **flattened(row['morphology_v073'])}
    values = {k: float(data[name]) for k, name in METRICS.items()}
    shape = row['morphology_v073']['all_observed']
    values['axis_degrees'] = shape['preferred_axial_angle_deg']
    return values


def reference_descriptors():
    ref = np.load(REFERENCE.parent / 'evaluation_only_labels.npy', allow_pickle=False)
    assert ref.shape == (256, 256) and int((ref == 5).sum()) == 20731
    return {**observe(ref), 'morphology_v073': describe(ref == 5)}


def realization(module, configuration, parameters, seed, folder, reference, policy):
    folder.mkdir(parents=True, exist_ok=True)
    evidence = folder / f'seed_{seed}.json'
    image = folder / f'seed_{seed}.npy'
    if evidence.exists():
        row = read(evidence)
        if row['parameters'] != parameters or row['generator_sha256'] != sha(GENERATOR):
            raise ValueError(f'Realization identity changed: {evidence}')
        if row.get('array_sha256') and sha(image) != row['array_sha256']:
            raise ValueError(f'Realization array changed: {image}')
        return row
    row = {'configuration_id': configuration, 'parameters': parameters, 'seed': seed,
        'generator_sha256': sha(GENERATOR), 'status': 'GENERATION_ERROR'}
    start = time.perf_counter()
    try:
        array = module.generate_microstructure(seed, parameters)
        elapsed = time.perf_counter() - start
        row['generation_seconds'] = elapsed
        if not isinstance(array, np.ndarray) or array.shape != (256, 256) or array.dtype != np.uint8 or set(np.unique(array)) != {1, 5}:
            raise ValueError('Frozen generator returned an invalid categorical array')
        replay = module.generate_microstructure(seed, parameters)
        save_array(image, array)
        row.update(status='GENERATED', deterministic=bool(np.array_equal(array, replay)),
            array_sha256=sha(image), semantic_sha256=hashlib.sha256(array.tobytes()).hexdigest(),
            **observe(array), morphology_v073=describe(array == 5))
        measured, target = metric_values(row), metric_values(reference)
        row['reference_relative_errors'] = {
            key: abs(measured[key] - target[key]) / abs(target[key]) if target[key] else None
            for key in METRICS
        }
    except RuntimeError as error:
        row.update(error=str(error), generation_seconds=time.perf_counter() - start)
    row['feasibility'] = feasibility(row, policy)
    if row.get('phase_counts') != {'1': 44805, '5': 20731}:
        row['feasibility']['passed'] = False
    write(evidence, row)
    return row


def summarize(rows, folder, policy):
    accepted = [r for r in rows if r['feasibility']['passed']]
    arrays = [np.load(folder / f"seed_{r['seed']}.npy", allow_pickle=False) for r in accepted]
    qualified_diversity = diversity(arrays, policy)
    stats = [metric_values(r) for r in accepted]
    averages = {k: mean(r[k] for r in stats) for k in METRICS} if stats else {}
    # Axial means are area-anisotropy-informed vector averages, with 180-degree periodicity.
    axes = [r['axial_order'] * np.exp(2j * np.deg2rad(r['axis_degrees']))
            for r in stats if r['axis_degrees'] is not None]
    resultant = sum(axes)
    if abs(resultant) > 1e-8:
        averages['axis_degrees'] = float(np.degrees(np.angle(resultant)) / 2 % 180)
    return {'attempted': len(rows), 'accepted': len(accepted), 'diversity': qualified_diversity,
            'morphology_means': averages, 'qualified': len(accepted) == len(rows) and qualified_diversity['passed']}


def calibrate():
    if CATALOG.exists():
        raise FileExistsError('Catalog already frozen')
    module = generator()
    candidates = read(CANDIDATES)['parameter_vectors']
    reference, policy = reference_descriptors(), read(POLICY)
    write(RUN / 'structural_calibration/REFERENCE_DESCRIPTORS.json', reference)
    summaries = {}
    for name, parameters in candidates.items():
        folder = RUN / 'structural_calibration' / name
        rows = [realization(module, name, parameters, seed, folder, reference, policy)
                for seed in SEEDS['calibration']]
        result = summarize(rows, folder, policy)
        result['parameters'] = parameters
        result['failed_seeds'] = [r['seed'] for r in rows if not r['feasibility']['passed']]
        summaries[name] = result
        print(name, result['accepted'], result['attempted'], result['qualified'], flush=True)
    entries = {name: result for name, result in summaries.items() if result['qualified']}
    write(RUN / 'structural_calibration/SUMMARY.json', summaries)
    if not entries:
        raise ValueError('No candidate qualified under the registered geometry-only rules')
    write(CATALOG, {'frozen_utc': now(), 'generator_sha256': sha(GENERATOR), 'policy_sha256': sha(POLICY),
        'candidates_sha256': sha(CANDIDATES), 'selection_uses_mechanics': False, 'entries': entries,
        'excluded': [name for name in candidates if name not in entries],
        'calibration_sha256': sha(RUN / 'structural_calibration/SUMMARY.json')})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['prepare', 'calibrate'])
    args = parser.parse_args()
    (prepare if args.operation == 'prepare' else calibrate)()
