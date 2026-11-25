"""Licensed source solves, independent RST reopening and exact-identity cache."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil

import numpy as np

from metamaterial_eval.simulation.composite_elastic import (
    constraint_inventory, extraction_commands, readonly_input, source_input, structured_mesh, validate_mesh, write_mesh,
)
from scripts.v070_protocol import REPO, read, sha, write
from scripts.v076_catalog import CATALOG, GENERATOR, POLICY, SOURCE, generator, realization, reference_descriptors
from scripts.v076_protocol import BASE, DOC, RUN, SEEDS, V075, now

FOUNDATION = RUN / 'protocol/FOUNDATION.json'
PROTOCOL = RUN / 'protocol/PROTOCOL.json'
ROUTE = RUN / 'mechanical_qualification/ROUTE_FROZEN.json'
AUDIT = RUN / 'audit/QUALIFIED_EVALUATOR.json'
INHERITED = ('scripts/v071_mechanics.py', 'metamaterial_eval/simulation/composite_elastic.py')


def identity_key(identity):
    payload = json.dumps(identity, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def scalar_extraction(mesh):
    qualified = extraction_commands(mesh, [.005])
    end = qualified.index(f'*DIM,NIDS,ARRAY,{len(mesh["nodes"])}')
    ne = len(mesh['quads'])
    return qualified[:end] + [
        f'*DIM,EIDS,ARRAY,{ne}', f'*DIM,EVAL,ARRAY,{ne},5',
        '*VFILL,EIDS(1),RAMP,1,1', '*VGET,EVAL(1,1),ELEM,1,ATTR,MAT',
        *(f'*VGET,EVAL(1,{i + 1}),ELEM,1,NODE,{i}' for i in range(1, 5)),
        '*CFOPEN,mesh_identity,csv',
        '*VWRITE,EIDS(1),EVAL(1,1),EVAL(1,2),EVAL(1,3),EVAL(1,4),EVAL(1,5)',
        "(F12.0,5(',',F12.0))", '*CFCLOS',
        '*CFOPEN,native_counts,csv', '*VWRITE,NSETS,NNAT,ENAT', "(3(F16.0,','))",
        '*CFCLOS', 'FINISH', '/EXIT,NOSAVE',
    ]


def scalar_deck(mesh, material, source=None):
    original = source_input(mesh, material, [.005]) if source is None else readonly_input(mesh, [.005], source)
    marker = '\n/POST1\nRSYS,0\n'
    prefix, found, _ = original.partition(marker)
    if not found:
        raise ValueError('Qualified extraction layout changed')
    return prefix + '\n' + '\n'.join(scalar_extraction(mesh)) + '\n'


def model(name, level):
    manifest = read(RUN / 'specimen_manifests' / f'{name}.json')
    path = REPO / manifest['source_array_path']
    if sha(path) != manifest['source_array_sha256'] or not manifest['structural_feasibility']['passed']:
        raise ValueError('Source is altered or structurally ineligible')
    labels = np.load(path, allow_pickle=False)
    if labels.shape != (256, 256) or labels.dtype != np.uint8 or set(np.unique(labels)) != {1, 5} or int((labels == 5).sum()) != 20731:
        raise ValueError('Source array violates the exact phase contract')
    material = {int(key): val for key, val in read(PROTOCOL)['material']['materials'].items()}
    return structured_mesh(labels, level), material, None


def engine():
    for path, expected in read(AUDIT).items():
        if sha(REPO / path) != expected:
            raise ValueError(f'Inherited evaluator changed: {path}')
    spec = importlib.util.spec_from_file_location('v076_inherited_licensed_engine', REPO / INHERITED[0])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.RUN, module.BASE, module.DOC, module.model = RUN, BASE, DOC, model
    return module


def scalar_prepare(name, level):
    mesh, material, _ = model(name, level)
    path = BASE / f'{name}_H{level}_attempt001'
    path.mkdir(parents=True, exist_ok=False)
    write_mesh(mesh, path / 'mesh.inp')
    (path / 'input.inp').write_text(scalar_deck(mesh, material), encoding='ascii', newline='\n')
    write(path / 'MODEL.json', {'specimen_id': name, 'mesh_level': level, 'mesh_id': mesh['mesh_id'],
        'mesh_validation': validate_mesh(mesh), 'properties': material,
        'input_sha256': sha(path / 'input.inp'), 'mesh_input_sha256': sha(path / 'mesh.inp'),
        'route': 'scalar', 'source_checkpoint': .005})
    return path


def scalar_readback(native, source):
    meta = read(source / 'MODEL.json')
    mesh, material, _ = model(meta['specimen_id'], meta['mesh_level'])
    post = BASE / f'{source.name}_read01'
    post.mkdir(exist_ok=False)
    originals = {name: sha(source / name) for name in ('model.db', 'elastic.rst')}
    (post / 'input.inp').write_text(scalar_deck(mesh, material, source), encoding='ascii', newline='\n')
    write(post / 'MODEL.json', {'kind': 'INDEPENDENT_READ_ONLY_RST_REOPEN', 'native_source_hashes': originals})
    if not native.execute(post, True):
        raise RuntimeError('Independent scalar RST readback failed')
    before_unchanged = all(sha(source / name) == digest for name, digest in originals.items())
    exports = {name: sha(source / name) == sha(post / name)
               for name in ('curve.csv', 'mesh_identity.csv', 'native_counts.csv')}
    proof = {'source_hashes_unchanged': before_unchanged, 'identical_exports_to_solve': exports,
             'source_directory': str(source), 'native_source_hashes': originals}
    write(post / 'READBACK.json', proof)
    write(RUN / 'native_result_manifests' / post.name / 'READBACK.json', proof)
    return post


def scalar_qualify(source, post):
    meta = read(source / 'MODEL.json')
    mesh, materials, _ = model(meta['specimen_id'], meta['mesh_level'])
    tol = read(PROTOCOL)['tolerances']
    curve = np.loadtxt(post / 'curve.csv', delimiter=',', ndmin=2)
    count = np.loadtxt(post / 'native_counts.csv', delimiter=',', usecols=(0, 1, 2))
    identity = np.loadtxt(post / 'mesh_identity.csv', delimiter=',', ndmin=2)
    if curve.shape != (1, 12) or not np.isfinite(curve).all():
        raise ValueError('Expected one finite native equilibrium record')
    _, native_time, uy_min, uy_max, bottom, top_force, bottom_force, pin_force, energy, volume, _, _ = curve[0]
    height, width, thickness = mesh['height'], mesh['width'], 1.
    strain = -uy_min / height
    stress = -top_force / (width * thickness)
    modulus = stress / strain if strain > 0 else None
    inventory = (source / 'inventory.txt').read_text(errors='replace')
    keyopts = re.search(r'KEYOPT\(\s*1-\s*6\)=([^\n]+)', inventory)
    listed_materials = {
        int(mid): {'E_MPa': float(modulus), 'nu': float(poisson)}
        for mid, modulus, poisson in re.findall(
            r'MATERIAL NUMBER\s+(\d+)\s+TEMP\s+EX\s+([+\-\d.Ee]+)\s+TEMP\s+PRXY\s+([+\-\d.Ee]+)',
            inventory)
    }
    proof = read(post / 'READBACK.json')
    work = .5 * top_force * uy_min
    checks = {
        'source_and_readback_licensed_2024R1': all(
            record['native_process_ok'] and record['solver_release'] == '2024 R1'
            for record in (read(source / 'EXECUTION.json'), read(post / 'EXECUTION.json'))),
        'independent_readback_identical': proof['source_hashes_unchanged'] and all(proof['identical_exports_to_solve'].values()),
        'one_set_exact_native_mesh_counts': np.array_equal(count, [1, len(mesh['nodes']), len(mesh['quads'])]),
        'exact_native_materials_and_connectivity': identity.shape == (len(mesh['quads']), 6)
            and np.array_equal(identity[:, 0], np.arange(1, len(identity) + 1))
            and np.array_equal(identity[:, 1], mesh['materials'])
            and np.array_equal(identity[:, 2:], mesh['quads'] + 1),
        'exact_native_constraints': constraint_inventory(inventory, mesh)['passed'],
        'native_plane182_options': bool('PLANE182' in inventory and keyopts and list(map(int, keyopts[1].split())) == [0, 0, 3, 0, 0, 0]),
        'native_material_properties': materials == listed_materials,
        'inputs_unchanged': sha(source / 'input.inp') == meta['input_sha256'] and sha(source / 'mesh.inp') == meta['mesh_input_sha256'],
        'displacement_and_time': max(abs(uy_min + .005 * height), abs(uy_max + .005 * height), abs(bottom),
            abs(native_time - .005)) <= tol['native_displacement_absolute_mm'],
        'reactions_and_pin': top_force < 0 < bottom_force
            and abs(top_force + bottom_force) <= abs(top_force) * tol['reaction_balance_relative']
            and abs(pin_force) <= abs(top_force) * tol['horizontal_pin_relative'],
        'strain_energy': energy > 0 and abs(energy - work) <= energy * tol['energy_relative'],
        'volume': abs(volume - width * height * thickness) <= tol['native_volume_relative'] * width * height * thickness,
        'positive_modulus': modulus is not None and modulus > 0,
    }
    checks = {name: bool(flag) for name, flag in checks.items()}
    result = {'specimen_id': meta['specimen_id'], 'mesh_level': meta['mesh_level'], 'mesh_id': meta['mesh_id'],
        'accepted': all(checks.values()), 'route': 'scalar', 'checks': checks,
        'source_directory': str(source), 'independent_readback_directory': str(post),
        'native_result_sha256': sha(source / 'elastic.rst'), 'native_database_sha256': sha(source / 'model.db'),
        'effective_modulus_MPa': float(modulus) if modulus is not None and all(checks.values()) else None,
        'engineering_strains': [float(strain)], 'nominal_stresses_MPa': [float(stress)],
        'native_curve': curve.tolist(), 'curve_columns': engine().CURVE, 'physical_calibration': False}
    assets = ('mesh.inp', 'input.inp', 'model.db', 'elastic.rst', 'solver.out', 'curve.csv', 'mesh_identity.csv')
    compact = RUN / 'native_result_manifests' / source.name
    write(compact / 'NATIVE_ARTIFACTS.json', {name: {'path': str(source / name), 'sha256': sha(source / name),
          'bytes': (source / name).stat().st_size} for name in assets})
    shutil.copyfile(post / 'curve.csv', compact / 'curve.csv')
    write(source / 'QUALIFICATION.json', result)
    return result


def native_result(name, level, route):
    response = RUN / 'mechanical_response' / f'{name}_H{level}_attempt001.json'
    if response.exists():
        record = read(response)
        return authenticate_response(record)
    base = BASE / f'{name}_H{level}_attempt001'
    if base.exists():
        raise RuntimeError(f'An incomplete native attempt is preserved: {base.name}')
    if sum(p.stat().st_size for p in BASE.rglob('*') if p.is_file()) >= read(PROTOCOL)['resource_limits']['raw_storage_budget_bytes']:
        raise RuntimeError('Native artifact budget reached')
    native = engine()
    source = native.prepare(name, level) if route == 'full' else scalar_prepare(name, level)
    if not native.execute(source):
        raise RuntimeError(f'Native source solve failed: {source.name}')
    if route == 'full':
        post = native.readback(source)
        if post is None:
            raise RuntimeError(f'Independent full RST readback failed: {source.name}')
        result = {**native.qualify(source, post), 'route': 'full'}
    else:
        result = scalar_qualify(source, scalar_readback(native, source))
    write(response, result)
    return result


def authenticate_response(result):
    if not result['accepted']:
        return result
    source = Path(result['source_directory'])
    if sha(source / 'elastic.rst') != result['native_result_sha256']:
        raise ValueError('Cached RST has changed')
    if sha(source / 'model.db') != result['native_database_sha256']:
        raise ValueError('Cached native model has changed')
    return result


def measure(configuration, seed, partition, level, route, geometry=None):
    protocol = read(PROTOCOL)
    if protocol['evaluator_sha256'] != sha(__file__) or protocol['catalog_sha256'] != sha(CATALOG):
        raise ValueError('Registered evaluator or catalog changed')
    if partition not in SEEDS or seed not in SEEDS[partition] or level not in (1, 2, 3) or route not in ('full', 'scalar'):
        raise ValueError('Unknown seed, partition, mesh or route')
    if partition == 'heldout' and not (RUN / 'heldout_evaluation/FINAL_DECISIONS_FROZEN.json').exists():
        raise ValueError('Held-out geometry is sealed')
    entry = read(CATALOG)['entries'][configuration]
    if geometry is None:
        folder = RUN / f'{partition}_mechanics' / 'geometry' / configuration
        geometry = realization(generator(), configuration, entry['parameters'], seed, folder, reference_descriptors(), read(POLICY))
        array = folder / f'seed_{seed}.npy'
    else:
        if partition != 'calibration':
            raise ValueError('External geometry is allowed only for prior calibration')
        array = RUN / 'structural_calibration' / configuration / f'seed_{seed}.npy'
        if geometry != read(array.with_suffix('.json')):
            raise ValueError('Supplied calibration record differs from the frozen realization')
    if geometry.get('array_sha256') is not None and sha(array) != geometry['array_sha256']:
        raise ValueError('Source realization changed')
    identity = {'configuration_id': configuration, 'parameters': entry['parameters'], 'seed': seed,
        'generator_sha256': read(SOURCE)['sha256'], 'array_sha256': geometry.get('array_sha256'),
        'feasibility_sha256': sha(POLICY), 'mesh_level': level, 'route': route,
        'mechanics_protocol_sha256': sha(PROTOCOL), 'native_evaluator_sha256': sha(__file__),
        'inherited_evaluator_hashes': read(AUDIT), 'solver_configuration': 'MAPDL 2024 R1, linear static, SMP 2 cores'}
    key = identity_key(identity)
    record_path = RUN / 'mechanical_cache' / f'{key}.json'
    if record_path.exists():
        cached = read(record_path)
        if cached['identity'] != identity:
            raise ValueError('Mechanical cache key collision')
        if cached.get('native_result'):
            authenticated = read(REPO / cached['native_result'])
            authenticate_response(authenticated)
            if sha(REPO / cached['native_result']) != cached['native_record_sha256']:
                raise ValueError('Mechanical result record changed')
        return cached, True
    record = {'key': key, 'identity': identity, 'geometry': geometry, 'apparent_modulus_MPa': None,
              'status': 'STRUCTURALLY_INELIGIBLE', 'recorded_utc': now()}
    if geometry['feasibility']['passed']:
        name = f'{configuration}_{seed}_{route}'
        manifest_path = RUN / 'specimen_manifests' / f'{name}.json'
        manifest = {'specimen_id': name, 'source_array_path': array.relative_to(REPO).as_posix(),
                    'source_array_sha256': sha(array), 'structural_feasibility': geometry['feasibility']}
        if manifest_path.exists() and read(manifest_path) != manifest:
            raise ValueError('Existing specimen identity differs')
        if not manifest_path.exists():
            write(manifest_path, manifest)
        try:
            result = native_result(name, level, route)
            response = RUN / 'mechanical_response' / f'{name}_H{level}_attempt001.json'
            record.update(status='ACCEPTED' if result['accepted'] else 'NATIVE_REJECTED',
                apparent_modulus_MPa=result['effective_modulus_MPa'] if result['accepted'] else None,
                native_result=response.relative_to(REPO).as_posix(), native_record_sha256=sha(response))
        except (RuntimeError, ValueError, FileNotFoundError) as error:
            record.update(status='NATIVE_FAILED', error=str(error))
    write(record_path, record)
    print(configuration, seed, level, route, record['status'], record['apparent_modulus_MPa'], flush=True)
    return record, False


def qualification_cases():
    entries = read(CATALOG)['entries']
    chosen = {'baseline': 'D00',
        'horizontal': next((name for name in ('D01', 'D04', 'D07') if name in entries), None),
        'vertical': next((name for name in ('D02', 'D05', 'D08') if name in entries), None),
        'shape_or_dispersion': next((name for name in ('D06', 'D09', 'D03', 'D10', 'D11') if name in entries), None)}
    if 'D00' not in entries:
        chosen['baseline'] = next(iter(entries))
    return {label: name for label, name in chosen.items() if name is not None}


def register_mechanics():
    if PROTOCOL.exists() or AUDIT.exists():
        raise FileExistsError('Mechanical protocol already registered')
    foundation = read(FOUNDATION)
    catalog = read(CATALOG)
    if catalog['generator_sha256'] != sha(GENERATOR) or catalog['policy_sha256'] != sha(POLICY):
        raise ValueError('Catalog source changed')
    inherited = read(V075 / 'audit/QUALIFIED_EVALUATOR.json')
    for name, digest in inherited.items():
        if sha(REPO / name) != digest:
            raise ValueError(f'Prior evaluator identity changed: {name}')
    write(AUDIT, {name: sha(REPO / name) for name in INHERITED})
    write(PROTOCOL, {**foundation, 'strain_checkpoints': foundation['full_checkpoints'],
        'catalog_sha256': sha(CATALOG), 'evaluator_sha256': sha(__file__),
        'scalar_qualification': qualification_cases(), 'qualification_registered_utc': now()})


def qualify():
    if ROUTE.exists():
        raise FileExistsError('Mechanical route already frozen')
    rule = read(PROTOCOL)
    if rule['evaluator_sha256'] != sha(__file__):
        raise ValueError('Registered mechanical evaluator changed')
    old = [read(path) for path in (V075 / 'mechanical_response').glob('*.json')]
    if not old or any(not r['accepted'] for r in old):
        raise ValueError('Inherited accepted-response inventory is incomplete')
    historic_difference = max(abs(r['secant_modulus_MPa'] - r['effective_modulus_MPa']) / r['effective_modulus_MPa'] for r in old)
    seed = rule['qualification_seed']
    specimens = rule['scalar_qualification']
    comparisons = {}
    for label, configuration in specimens.items():
        directory = RUN / 'structural_calibration' / configuration
        geometry = read(directory / f'seed_{seed}.json')
        result = {}
        for route in ('full', 'scalar'):
            result[route] = measure(configuration, seed, 'calibration', 2, route, geometry)[0]
        a, b = (result[route]['apparent_modulus_MPa'] for route in ('full', 'scalar'))
        difference = abs(a - b) / a if a is not None and b is not None else None
        comparisons[label] = {'configuration': configuration, 'seed': seed, 'full_MPa': a, 'scalar_MPa': b,
            'relative_difference': difference, 'mechanical_keys': {route: value['key'] for route, value in result.items()}}
        write(RUN / 'mechanical_qualification/PAIR_RESULTS.json', comparisons)
    limit = rule['scalar_agreement_relative']
    scalar_checks = [r['relative_difference'] is not None and r['relative_difference'] <= limit for r in comparisons.values()]
    scalar_ok = len(scalar_checks) >= 3 and all(scalar_checks) and historic_difference <= limit
    full_ok = bool(comparisons) and all(r['full_MPa'] is not None for r in comparisons.values())
    result = {'locked_utc': now(), 'route': 'scalar' if scalar_ok else 'full' if full_ok else None,
        'scalar_passed': scalar_ok, 'full_H2_passed': full_ok,
        'historical_controls': len(old), 'historical_maximum_secant_vs_slope_relative': historic_difference,
        'tolerance': limit, 'comparisons': comparisons, 'protocol_sha256': sha(PROTOCOL)}
    write(ROUTE, result)
    print('QUALIFIED ROUTE', result['route'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['register', 'qualify'])
    args = parser.parse_args()
    (register_mechanics if args.operation == 'register' else qualify)()
