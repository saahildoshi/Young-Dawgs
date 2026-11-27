"""Apply the licensed, independently reopened F1 route to frozen new reference and generated fields."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np
import psutil

from metamaterial_eval.simulation.mesh_artifacts import artifact_root
from scripts.v077_geometry import load_generator
from scripts.v077_mechanics import BASE as PRIOR_BASE, ENGINE_FILES, MATERIAL, PROTOCOL as PRIOR_PROTOCOL, ROUTE as PRIOR_ROUTE
from scripts.v078_cohort import COHORT
from scripts.v078_heldout import PLAN as HELDOUT_PLAN, RESULTS as HELDOUT
from scripts.v078_sources import DOC, REPO, RUN, now, read, sha, write
from scripts.v078_structure import DECISIONS, SEED_FILE


NATIVE = artifact_root() / 'solver/v078/run_001'
PROTOCOL = RUN / 'protocol/PROTOCOL.json'
ENGINE = REPO / 'scripts/v077_mechanics.py'
LOCK = RUN / 'reference_mechanics/NATIVE_COHORT_FROZEN.json'
QUALIFICATION = RUN / 'reference_mechanics/QUALIFIED_ROUTE.json'
RESULTS = RUN / 'generated_mechanics/MECHANICAL_RESULTS.json'
GIB = 2**30
CONTROLS = ('homogeneous', 'parallel_two_solids', 'parallel_void', 'local_void')
DIRECTIONS = ('X', 'Y')


def prior_storage():
    buckets = {}
    for reopen in sorted(PRIOR_BASE.glob('*_read01')):
        source = PRIOR_BASE / reopen.name.removesuffix('_read01')
        if not source.is_dir() or '_H' not in source.name:
            continue
        owned = [p for d in (source, reopen) for p in d.iterdir() if p.is_file()]
        key = '_'.join(source.name.rsplit('_', 2)[-2:])
        buckets.setdefault(key, []).append(sum(p.stat().st_size for p in owned))
    return {k: {'pairs': len(values), 'observed_median_bytes': int(median(values)), 'observed_max_bytes': max(values)}
            for k, values in sorted(buckets.items())}


def register():
    if PROTOCOL.exists():
        raise FileExistsError('Native resource and refinement policy already locked')
    selection = read(COHORT)['sampled_fields']
    if set(selection) != {f'F1_EXT_{i:02d}' for i in range(1, 5)}:
        raise ValueError('Native plan scope does not match the admitted cohort')
    previous = read(PRIOR_PROTOCOL)
    history = read(PRIOR_ROUTE)
    if history['route'] != 'scalar' or not all(history['controls'].values()):
        raise ValueError('Inherited scalar route not authenticated')
    geometry_slots = len(selection) * (1 + 4 * len(read(SEED_FILE)['mechanical']))
    mesh_selectors = {'F1_EXT_02': ['REF', 'A', 'B', 'C1', 'C2'], 'F1_EXT_04': ['REF', 'A']}
    full_curve_selectors = {'F1_EXT_02': ['REF', 'A']}
    confirmation_directions = 2 * sum(map(len, mesh_selectors.values()))
    full_directions = 2 * sum(map(len, full_curve_selectors.values()))
    estimated = prior_storage()
    cost = (2 * geometry_slots * estimated['H2_scalar']['observed_max_bytes'] +
            confirmation_directions * (estimated['H1_full']['observed_max_bytes'] +
                                       estimated['H3_full']['observed_max_bytes']) +
            full_directions * estimated['H2_full']['observed_max_bytes'])
    free = psutil.disk_usage(str(artifact_root())).free
    budget = 240 * GIB
    reserve = 100 * GIB
    if cost > budget or free < budget + reserve:
        raise RuntimeError('Prospective native scope exceeds registered storage headroom')
    source_ceiling = 2 * geometry_slots + 2 * len(CONTROLS) + 2 * confirmation_directions + full_directions
    limits = {
        'maximum_native_jobs': 2 * source_ceiling, 'native_campaign_seconds': 36000,
        'raw_storage_budget_bytes': budget, 'disk_reserve_bytes': reserve,
        'solve_timeout_s': previous['resource_limits']['solve_timeout_s'],
        'readback_timeout_s': previous['resource_limits']['readback_timeout_s'],
    }
    write(PROTOCOL, {
        'frozen_utc': now(), 'source_sha256': sha(__file__), 'cohort_sha256': sha(COHORT), 'seed_registry_sha256': sha(SEED_FILE),
        'native_evaluator_sha256': sha(ENGINE), 'inherited_protocol_sha256': sha(PRIOR_PROTOCOL),
        'inherited_route_sha256': sha(PRIOR_ROUTE), 'inherited_code': {name: sha(REPO / name) for name in ENGINE_FILES},
        'solver': 'Licensed ANSYS Mechanical APDL 2024 R1, SMP 2 cores; independent original RST and database reopening',
        'phase_materials_native_ids': MATERIAL,
        'categorical_material_map': {'0': 1, '1': 2, '2': 'void excluded from mesh'},
        'boundary': 'Unit square plane stress compression, fixed normal displacement on opposing faces, single tangential pin, other tangential directions free. Rotate categorical array CCW for X.',
        'strain_checkpoints': [.001, .002, .003, .004, .005],
        'primary_route': 'H2 scalar 0.005 strain; new F1_EXT_02 reference X and Y checked against five-solve route, relative modulus difference <= 0.001',
        'selection_lock_requires_closed_llm_and_conventional_development': True,
        'mechanical_seeds_count_per_selected_representation': len(read(SEED_FILE)['mechanical']),
        'mesh_levels': [1, 2, 3], 'refinement_cases': mesh_selectors, 'full_curve_cases': full_curve_selectors,
        'mesh_rule': 'Compare geometry-preserving H1/H2/H3 scalar runs at the first registered mechanical seed. Field 02 has lowest authenticated fiber fraction. Field 04 has the greatest authenticated void count. Store five-point H2 results for 02 reference and A.',
        'optional_extensions_excluded_from_native_budget': ['H4', 'B_EXTENDED'],
        'diagnostics': ['phase area-weighted Q90 and Q95 von Mises relative to nominal stress',
                        'phase mean signed axial stress relative to nominal stress', 'phase elastic-energy share'],
        'failure_caps': [0.05, 0.10, 0.20], 'primary_cap': 0.10, 'joint_targets': [0.01, 0.02],
        'mechanical_composition_fidelity': 'Exact native target counts. Categorical raster is unchanged. No physical length scale or constitutive calibration inferred.',
        'resource_limits': limits,
        'registration_resources': {'raw_root': str(NATIVE), 'free_disk_bytes': free,
            'physical_available_bytes': psutil.virtual_memory().available, 'prior_raw_sizes': estimated,
            'estimated_worst_case_bytes': cost, 'source_solve_ceiling': source_ceiling},
    })
    print(f'Frozen native cap: {source_ceiling} source cases plus readbacks. Estimated {cost/GIB:.2f} GiB before reuse.', flush=True)


def check_protocol():
    plan = read(PROTOCOL)
    p = {'source_sha256': Path(__file__), 'cohort_sha256': COHORT, 'seed_registry_sha256': SEED_FILE,
         'native_evaluator_sha256': ENGINE, 'inherited_protocol_sha256': PRIOR_PROTOCOL, 'inherited_route_sha256': PRIOR_ROUTE}
    if any(sha(path) != plan[key] for key, path in p.items()):
        raise ValueError('Frozen native protocol identity changed')
    return plan


def geometry_hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def prepare():
    if LOCK.exists():
        raise FileExistsError('Native source arrays already sealed')
    plan = check_protocol()
    structural = read(HELDOUT)
    if structural['plan_sha256'] != sha(HELDOUT_PLAN) or read(HELDOUT_PLAN)['representation_sha256'] != sha(DECISIONS):
        raise ValueError('Held-out structural evidence is outside the frozen representation selection')
    refs = read(COHORT)['sampled_fields']
    seeds = read(SEED_FILE)['mechanical']
    geometry = {}
    refs_map = {}
    requested = []
    grouped = {}
    for field, row in refs.items():
        native = {'field': field, 'family': 'F1', 'seed': None, 'source_sha256': row['image_sha256'],
                  'array_sha256': row['categorical_array_sha256'], 'phase_counts': row['exact_phase_counts'],
                  'parameters': None, 'array_path': row['categorical_array_path']}
        key = field + '_REF'
        if row['eligible_for_primary_mechanics']:
            geometry[key] = native
            refs_map[field] = key
    for case in structural['outcomes']:
        if case['condition'] == 'B_EXTENDED':
            continue
        field = case['field']
        role = case['trial'].split('_')[-1] if case['condition'] == 'C' else case['condition']
        grouped[field, role] = {}
        for row in case['outcome']['rows']:
            seed = row['identity']['seed']
            if seed not in seeds:
                continue
            key = None
            if row['status'] == 'ELIGIBLE' and field in refs_map:
                identity = {'field': field, 'family': 'F1', 'seed': seed, 'source_sha256': case['source_sha256'],
                            'parameters': case['parameters'], 'array_sha256': row['array_sha256'],
                            'phase_counts': row['observed_counts']}
                key = field + '_' + geometry_hash(identity)[:18]
                geometry.setdefault(key, identity | {'array_path': row['relative_array_path']})
            grouped[field, role][seed] = key
            requested.append({'case': case['case_id'], 'field': field, 'role': role, 'condition': case['condition'],
                              'seed': seed, 'structure_status': row['status'], 'withheld_loss': row['withheld_loss'],
                              'array_key': key, 'reference_key': refs_map.get(field)})
    def planned_selectors(selectors):
        return [{'field': field, 'role': role, 'array_key': refs_map.get(field) if role == 'REF' else
                 grouped.get((field, role), {}).get(seeds[0])} for field, roles in selectors.items() for role in roles]
    for item in geometry.values():
        if sha(REPO / item['array_path']) != item['array_sha256']:
            raise ValueError('Native source categorical raster changed')
    write(LOCK, {
        'frozen_utc': now(), 'mechanical_plan_sha256': sha(PROTOCOL), 'heldout_sha256': sha(HELDOUT),
        'geometry': geometry, 'reference_geometry': refs_map, 'requests': requested,
        'refinement': planned_selectors(plan['refinement_cases']), 'full_curves': planned_selectors(plan['full_curve_cases']),
        'unique_primary_geometries': len(geometry),
        'logical_generated_mechanical_slots': len(requested),
    })


def configured_engine(lock):
    protocol = check_protocol()
    if lock['mechanical_plan_sha256'] != sha(PROTOCOL) or lock['heldout_sha256'] != sha(HELDOUT):
        raise ValueError('Native cohort changed')
    inherited = load_generator(ENGINE)
    inherited.RUN, inherited.DOC, inherited.BASE = RUN, DOC, NATIVE
    inherited.PROTOCOL, inherited.CATALOG = PROTOCOL, LOCK
    NATIVE.mkdir(parents=True, exist_ok=True)

    def authorize(identity):
        level, direction, route = identity['mesh_level'], identity['direction'], identity['route']
        case = identity['configuration_id']
        if direction not in DIRECTIONS or level not in (1, 2, 3) or route not in ('scalar', 'full'):
            raise ValueError('Unregistered native request')
        if identity['partition'] == 'control':
            if case not in CONTROLS or level != 1 or route != 'full':
                raise ValueError('Control is outside the registered verification')
            return
        record = lock['geometry'][case]
        if identity['geometry_array_sha256'] != record['array_sha256']:
            raise ValueError('Case array differs from the native identity')
        if level != 2 and not any(x['array_key'] == case for x in lock['refinement']):
            raise ValueError('Case is outside preregistered refinement')
        if route == 'full' and not any(x['array_key'] == case for x in lock['full_curves']):
            raise ValueError('Case is outside preregistered full native curves')
        if identity['protocol_sha256'] != sha(PROTOCOL) or sha(ENGINE) != protocol['native_evaluator_sha256']:
            raise ValueError('Inherited mechanics identity changed')

    inherited.authorize = authorize
    return inherited


def score_pair(x, y, ref_x, ref_y, caps):
    if not all(v is not None and v > 0 for v in (x, y, ref_x, ref_y)):
        return {'complete': False, 'joint_error': None, 'loss_by_cap': {str(cap): cap for cap in caps},
                'hit2_x': False, 'hit2_y': False, 'joint_hit_2': False, 'joint_hit_1': False}
    ex, ey = x / ref_x - 1, y / ref_y - 1
    joint = (abs(ex) + abs(ey)) / 2
    return {'complete': True, 'X_bias': ex, 'Y_bias': ey, 'X_error': abs(ex), 'Y_error': abs(ey),
            'ratio_error': abs((x / y) / (ref_x / ref_y) - 1), 'joint_error': joint,
            'loss_by_cap': {str(cap): min(cap, joint) for cap in caps},
            'hit2_x': abs(ex) <= .02, 'hit2_y': abs(ey) <= .02, 'joint_hit_2': max(abs(ex), abs(ey)) <= .02,
            'joint_hit_1': max(abs(ex), abs(ey)) <= .01}


def accepted_modulus(record):
    return record['E_MPa'] if record and record['accepted'] else None


def phase_summary(result):
    if not result or not result['accepted']:
        return None
    nominal = result['nominal_MPa'][-1]
    return {phase: {'elastic_energy_share': row['elastic_energy_share'],
                    'normalized_mean_axial': -row['mean_signed_axial_MPa'] / nominal,
                    'relative_Q90': row['area_weighted_equivalent_stress_MPa']['90'] / nominal,
                    'relative_Q95': row['area_weighted_equivalent_stress_MPa']['95'] / nominal,
                    'relative_Q99': row['area_weighted_equivalent_stress_MPa']['99'] / nominal}
            for phase, row in result['phase_results'].items()}


def execute():
    if RESULTS.exists():
        raise FileExistsError('Native reconstruction results already sealed')
    plan = check_protocol()
    lock = read(LOCK)
    engine = configured_engine(lock)
    records = {}
    receipts = Counter()

    def measure(case, level=2, route='scalar'):
        if not case:
            return {}
        token = (case, level, route)
        if token in records:
            receipts['in_process_directional_cache_hits'] += 2
            return records[token]
        values = {}
        for axis in DIRECTIONS:
            if case in CONTROLS:
                result, cached = engine.solve_case(case, 'control', 'control', axis, level, route)
            else:
                row = lock['geometry'][case]
                array = REPO / row['array_path']
                if row['array_sha256'] != sha(array):
                    raise ValueError('Source bytes changed after seal')
                result, cached = engine.solve_case(case, row['seed'] or 'reference', 'external', axis, level, route, array)
            name, _ = engine.paths(result['identity'])
            values[axis] = result | {'compact_source': engine.source_path(name).relative_to(REPO).as_posix()}
            receipts['persistent_directional_cache_hits' if cached else 'directional_attempts'] += 1
        records[token] = values
        return values

    analytical = {case: measure(case, 1, 'full') for case in CONTROLS}
    if not all(row['accepted'] for group in analytical.values() for row in group.values()):
        raise RuntimeError('Fresh native controls did not qualify. Preserve evidence and investigate the native route.')
    seed_ref = lock['reference_geometry']['F1_EXT_02']
    scalar, full = measure(seed_ref), measure(seed_ref, 2, 'full')
    route_comparison = {axis: abs(scalar[axis]['E_MPa'] / full[axis]['E_MPa'] - 1) for axis in DIRECTIONS
                        if scalar[axis]['accepted'] and full[axis]['accepted']}
    if len(route_comparison) != 2 or max(route_comparison.values()) > .001:
        raise RuntimeError('External reference did not independently qualify scalar vs five-checkpoint route')
    write(QUALIFICATION, {'records': analytical, 'paired_reference': seed_ref, 'relative_XY_route_difference': route_comparison,
                          'native_plan_sha256': sha(PROTOCOL), 'independent_route_verified': True})
    references = {field: measure(key) for field, key in lock['reference_geometry'].items()}
    result_rows = []
    for request in lock['requests']:
        gen, ref = measure(request['array_key']), references.get(request['field'], {})
        values = {axis: accepted_modulus(gen.get(axis)) for axis in DIRECTIONS}
        ref_e = {axis: accepted_modulus(ref.get(axis)) for axis in DIRECTIONS}
        result_rows.append(request | score_pair(values['X'], values['Y'], ref_e['X'], ref_e['Y'], plan['failure_caps']) | {
            'modulus_MPa': values, 'reference_modulus_MPa': ref_e,
            'directional_status': {a: gen.get(a, {}).get('status', 'NOT_RUN_NO_ELIGIBLE_STRUCTURE') for a in DIRECTIONS},
            'directional_native_compact': {a: gen.get(a, {}).get('compact_source') for a in DIRECTIONS},
            'phase_by_axis': {a: phase_summary(gen.get(a)) for a in DIRECTIONS},
        })
    write(RUN / 'generated_mechanics/PRIMARY_OBSERVATIONS.json', {'native_plan_sha256': sha(PROTOCOL), 'references': references,
                                                                 'attempts': result_rows, 'accounting': dict(receipts)})
    refinement = []
    for row in lock['refinement']:
        by_mesh = {}
        for level in plan['mesh_levels']:
            case = measure(row['array_key'], level)
            ref = measure(lock['reference_geometry'].get(row['field']), level)
            direction_values = {a: accepted_modulus(case.get(a)) for a in DIRECTIONS}
            ref_values = {a: accepted_modulus(ref.get(a)) for a in DIRECTIONS}
            scores = score_pair(direction_values['X'], direction_values['Y'], ref_values['X'], ref_values['Y'], plan['failure_caps'])
            by_mesh[str(level)] = {'modulus_MPa': direction_values, 'reference_modulus_MPa': ref_values,
                                   'joint_reference_relative': scores, 'directional_native_records': case,
                                   'phase_by_axis': {a: phase_summary(case.get(a)) for a in DIRECTIONS}}
        refinement.append(row | {'mesh': by_mesh})
    curves = [row | {'directional_native_records': measure(row['array_key'], 2, 'full')} for row in lock['full_curves']]
    execution_receipts = [
        read(path) for path in (RUN / 'native_result_manifests').glob('*/EXECUTION.json')
    ]
    process_kinds = Counter(x['kind'] for x in execution_receipts)
    process_accepted = Counter(x['kind'] for x in execution_receipts if x['native_process_ok'])
    bytes_used = sum(p.stat().st_size for p in NATIVE.rglob('*') if p.is_file())
    totals = dict(receipts) | {
        'primary_unique_geometry_count': lock['unique_primary_geometries'],
        'primary_directional_requests': 2 * (len(lock['requests']) + len(references)),
        'native_job_kinds': dict(process_kinds), 'accepted_native_job_kinds': dict(process_accepted),
        'logical_raw_bytes': bytes_used,
        'cumulative_native_seconds': sum(p['process']['runtime_seconds'] for p in execution_receipts),
    }
    write(RESULTS, {'sealed_utc': now(), 'native_cohort_sha256': sha(LOCK), 'receipts': totals,
                    'references': references, 'attempts': result_rows, 'refinement': refinement, 'full_curves': curves})
    print(totals, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('register', 'prepare', 'execute'))
    globals()[parser.parse_args().stage]()
