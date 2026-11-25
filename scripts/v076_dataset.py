"""Export a reusable geometry-to-native-mechanics dataset with explicit failures."""
import csv
import json

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v076_catalog import metric_values
from scripts.v076_mechanics import PROTOCOL, authenticate_response
from scripts.v076_protocol import RUN, SEEDS, now


def export():
    folder = RUN / 'geometry_mechanics_dataset'
    folder.mkdir(exist_ok=True)
    native_protocol = read(PROTOCOL)
    rows = []
    for path in sorted((RUN / 'mechanical_cache').glob('*.json')):
        record = read(path)
        identity, geo = record['identity'], record['geometry']
        response = None
        if record.get('native_result'):
            path_response = REPO / record['native_result']
            if sha(path_response) != record['native_record_sha256']:
                raise ValueError(f'Cache record identity changed: {path_response}')
            response = authenticate_response(read(path_response))
        last = response['native_curve'][-1] if response and response['accepted'] else None
        row = dict(identity)
        row.update(partition=next(k for k, v in SEEDS.items() if identity['seed'] in v), status=record['status'],
            mechanical_key=record['key'], apparent_modulus_MPa=record['apparent_modulus_MPa'],
            structural_feasible=geo['feasibility']['passed'], geometry_runtime_seconds=geo.get('generation_seconds'),
            phase_counts=geo.get('phase_counts'), descriptors=metric_values(geo) if geo.get('array_sha256') else None,
            reference_relative_errors=geo.get('reference_relative_errors'), material=native_protocol['material'],
            loading=native_protocol['loading'], signed_top_reaction_N=last[5] if last else None,
            signed_bottom_reaction_N=last[6] if last else None, strain_energy_Nmm=last[8] if last else None,
            final_axial_strain=response['engineering_strains'][-1] if last else None,
            nominal_compressive_stress_MPa=response['nominal_stresses_MPa'][-1] if last else None,
            native_record=record.get('native_result'), native_record_sha256=record.get('native_record_sha256'),
            native_result_sha256=response['native_result_sha256'] if response else None)
        rows.append(row)
    write(folder / 'DATA.json', {'protocol_sha256': sha(PROTOCOL), 'created_utc': now(), 'records': rows,
        'coordinate_note': 'Computational millimeters and MPa. SEM pixel measurements have no physical calibration.',
        'missing': 'Null indicates no observed valid value. Failed responses do not become zero-valued moduli.',
        'granularity': 'One record per computed specification, seed, route and mesh. Repeated logical requests are retained separately.'})
    with (folder / 'DATA.csv').open('w', encoding='utf-8', newline='') as stream:
        columns = tuple(rows[0])
        table = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
        table.writeheader()
        table.writerows({key: json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else value
                         for key, value in row.items()} for row in rows)


if __name__ == '__main__':
    export()
