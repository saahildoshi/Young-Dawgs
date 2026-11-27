"""Register v0.7.9 and authenticate its read-only v0.7.8 starting evidence."""
import csv
from pathlib import Path
from statistics import mean

import psutil

from scripts.v075_protocol import git
from scripts.v078_cohort import COHORT
from scripts.v078_mechanics import NATIVE, prior_storage
from scripts.v078_sources import REPO, RUN as OLD, now, read, sha, write
from scripts.v078_structure import historical_seeds

RUN = REPO / 'experiments/pipeline_v0.7.9/run_001'
DOC = REPO / 'docs/pipeline_v0.7.9'
START = 'd098944d79bece8c7d82c73789f7c64d310bd70b'
SEEDS = {name: list(range(start, start + count)) for name, start, count in (
    ('ablation', 11000, 8), ('qualification', 11100, 12), ('discovery_development', 11200, 4),
    ('discovery_final', 11300, 10), ('confirmation_development', 11400, 4),
    ('confirmation_final', 11500, 10), ('direct_development', 11600, 3),
)}


def table(name):
    with (OLD / f'reproducibility/tables/{name}.csv').open(encoding='utf-8', newline='') as source:
        return list(csv.DictReader(source))


def historical_audit():
    structural = read(OLD / 'generalization_analysis/STRUCTURAL_ANALYSIS.json')
    mechanical = read(OLD / 'generalization_analysis/COMPARATIVE_ANALYSIS.json')
    cohort = read(COHORT)
    fields = list(cohort['sampled_fields'])
    f1 = structural['field_strict']
    m1 = mechanical['field_mechanical']
    observations = table('GENERATED_MECHANICS')
    complete = [row for row in observations if row['joint_error']]
    release_index = OLD / 'reproducibility/FINAL_EVIDENCE_SHA256.json'
    values = {
        'field_count': len(fields),
        'scan_groups': sorted({row['archive_filename_group'] for row in cohort['sampled_fields'].values()}),
        'p3_external_count': int(read(OLD / 'field_selection/SELECTION_FROZEN.json')['P3_planned_fields']),
        'conversations': len(structural['model_trials']),
        'assistant_turns': len(list((OLD / 'conversation_capture').rglob('TURN_*.json'))),
        'structural_attempts': len(structural['rows']),
        'structural_eligible': sum(int(row['structural_accepted']) for row in table('FIELD_COMPARISONS')),
        'generated_mechanics_registered': len(observations),
        'generated_mechanics_complete': len(complete),
        'joint_within_2pct': sum(row['joint_hit_2'] == 'True' for row in complete),
        'native': mechanical['native_receipts'],
        'software_passed': read(OLD / 'reproducibility/SOFTWARE_VALIDATION.json')['passed'],
        'release_hashes': len(read(release_index)['files']),
        'campaign_commits': int(git('rev-list', '--count', read(release_index)['baseline_commit'] + '..' + START)),
        'strict_structural_loss': f1,
        'structural_B_minus_C': mean(f1[field]['B'] - f1[field]['C'] for field in fields),
        'without_F1_EXT_02': mean(f1[field]['B'] - f1[field]['C'] for field in fields if field != 'F1_EXT_02'),
        'reference_modulus': {row['field']: [float(row[k]) for k in ('E_x_MPa', 'E_y_MPa', 'ratio_Ex_over_Ey')] for row in table('REFERENCE_MECHANICS')},
        'F1_EXT_02_B_C_mechanical_loss': [m1['F1_EXT_02'][key] for key in ('B', 'C')],
        'paired_mechanical_loss_contrasts': {key: row['mean'] for key, row in mechanical['mechanical_effects'].items()},
        'mesh_joint_max_shift': max(abs(x['joint_error_shift']) for x in mechanical['H2_H3_shifts'] if x['joint_error_shift'] is not None),
        'mesh_modulus_max_relative_change': max(x['changes']['modulus'] for x in mechanical['H2_H3_shifts']),
        'mesh_matrix_q95_max_relative_change': max(x['changes']['matrix_Q95'] for x in mechanical['H2_H3_shifts']),
        'field_centered_rank': {key: mechanical['association'][key]['rho'] for key in ('strict_loss', 'visible_loss')},
    }
    assert (values['field_count'], len(values['scan_groups']), values['p3_external_count']) == (4, 4, 0)
    assert (values['conversations'], values['assistant_turns']) == (8, 16)
    assert (values['structural_attempts'], values['structural_eligible']) == (200, 197)
    assert (len(observations), len(complete), values['joint_within_2pct']) == (64, 63, 1)
    assert (values['software_passed'], values['release_hashes'], values['campaign_commits']) == (1019, 3874, 22)
    assert all(x == 174 for x in values['native']['accepted_native_job_kinds'].values())
    expected = [[.343, .345, .343, .339], [1.029, 1.057, .178, .522],
                [.409, .401, .519, .374], [.531, .539, .541, .568]]
    for field, comparison in zip(fields, expected, strict=True):
        assert [round(f1[field][name], 3) for name in ('A', 'B', 'C', 'B_EXTENDED')] == comparison
    assert round(values['structural_B_minus_C'], 3) == .190
    assert round(values['without_F1_EXT_02'], 3) == -.039
    expected_modulus = [[2438.887, 2396.281, 1.018], [1548.940, 1533.733, 1.010],
                        [2358.999, 2391.435, .986], [2517.179, 2151.561, 1.170]]
    assert [[round(x, 3) for x in row] for row in values['reference_modulus'].values()] == expected_modulus
    assert [round(100 * x, 3) for x in values['F1_EXT_02_B_C_mechanical_loss']] == [2.375, 1.910]
    assert [round(100 * values['paired_mechanical_loss_contrasts'][key], 3)
            for key in ('A_minus_B', 'A_minus_C', 'B_minus_C')] == [.200, .301, .101]
    assert [round(100 * values[key], 3) for key in ('mesh_joint_max_shift', 'mesh_modulus_max_relative_change',
                                                    'mesh_matrix_q95_max_relative_change')] == [.168, 1.555, 2.111]
    assert [round(x, 3) for x in values['field_centered_rank'].values()] == [.270, .151]
    replay = read(OLD / 'composition_conditioning/HISTORICAL_REPLAY.json')
    values['historical_composition_replay'] = replay
    return values


def register():
    target = RUN / 'protocol/FOUNDATION.json'
    if target.exists():
        raise FileExistsError(target)
    if git('rev-parse', 'HEAD').decode().strip() != START:
        raise ValueError('Starting HEAD differs from the authenticated release')
    historical = historical_audit()
    seen, registries = historical_seeds()
    planned_seeds = set().union(*(set(partition) for partition in SEEDS.values()))
    assert len(planned_seeds) == sum(map(len, SEEDS.values()))
    assert not seen & planned_seeds
    gib = 2**30
    write(RUN / 'audit/V078_AUTHENTICATED.json', historical)
    write(RUN / 'discovery_cohort/DISCOVERY_MANIFEST.json', {
        'scope': 'Retrospective discovery only', 'source': COHORT.relative_to(REPO).as_posix(),
        'source_sha256': sha(COHORT), 'primary_mechanism_field': 'F1_EXT_02',
        'field_ids': list(read(COHORT)['sampled_fields']), 'confirmed_physical_specimens': 0,
    })
    write(target, {
        'frozen_utc': now(), 'start_commit': START, 'starting_branch': git('branch', '--show-current').decode().strip(),
        'starting_upstream': git('rev-parse', 'origin/master').decode().strip(), 'starting_tree': 'clean',
        'historical_seed_registry_sha256': registries, 'historical_seed_identities_checked': len(seen),
        'seed_partitions': SEEDS, 'disk_free_bytes': psutil.disk_usage(str(NATIVE)).free,
        'available_ram_bytes': psutil.virtual_memory().available, 'inherited_native_pair_costs': prior_storage(),
        'resource_limits': {'raw_storage_budget_bytes': 72 * gib, 'disk_reserve_bytes': 100 * gib,
                            'maximum_directional_source_solves': 56, 'maximum_independent_readbacks': 56,
                            'maximum_native_seconds': 21600},
        'native_policy': 'H2 primary; 0.5% X/Y loading; selective H3 paired reference/generated. Use existing licensed engine.',
        'mechanical_loss': 'Mean absolute relative Ex/Ey error; primary all-attempt cap/failure 0.10, sensitivity 0.05/0.20.',
        'sampling': 'Separate native paired source fields and authenticated physical specimens. Keep method development blind to new field arrays and responses.',
    })


if __name__ == '__main__':
    register()
