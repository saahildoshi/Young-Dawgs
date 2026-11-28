"""Freeze and evaluate the registered native MCRpy configuration sensitivity."""
import argparse
from hashlib import sha256
from pathlib import Path
from shutil import copyfile, disk_usage
import subprocess

import numpy as np

from scripts.v077_geometry import topology
from scripts.v078_structure import hard_geometry
from scripts.v079_discovery import csv_write
from scripts.v080_recalculate import ROOT, read, write
from scripts.v080_evidence import sha
from scripts.v081_baseline import references
from scripts.v082_benchmark import ROOT_OUT as PREVIOUS, SCRATCH, measurements
from scripts.v082_native import NATIVE as PREVIOUS_NATIVE
from scripts.v082_projection import project

RUN = ROOT / 'experiments/pipeline_v0.8.3/run_001'
PLAN = RUN / 'protocol/REGISTRATION.json'
OUT = RUN / 'multiresolution'
FROZEN = OUT / 'METHOD_FROZEN.json'
SOURCE = ROOT / 'scripts/v083_mcrpy.py'
WORK = SCRATCH.with_name('yd-v083-mcrpy')
ARCHIVE = PREVIOUS_NATIVE.parents[1] / 'v083/run_001/relaxed_scores'


def invoke(*args):
    return subprocess.run([str(SCRATCH/'env/Scripts/python.exe'), str(SOURCE), *map(str, args)],
                          cwd=WORK, check=True, timeout=read(PLAN)['method']['timeout_seconds'])


def prepare():
    if FROZEN.exists():
        raise FileExistsError(FROZEN)
    p = read(PLAN)
    actual = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=SCRATCH/'source', text=True).strip()
    if actual != p['upstream']:
        raise ValueError('Unexpected upstream source revision')
    q = read(WORK/'qualification/QUALIFICATION.json')
    if len(q) != 2 or q[0]['scores_sha256'] != q[1]['scores_sha256']:
        raise ValueError('Missing authenticated synthetic fixture replay')
    write(OUT/'QUALIFICATION.json', {'upstream': actual, 'observations': q})
    baseline = read(PREVIOUS/'TARGET_REGISTRY.json')['observations']
    rows = []
    for name, ref in references().items():
        if name not in p['fields']:
            continue
        old = next(r for r in baseline if r['field'] == name)
        original = ROOT/old['source_array']
        assert sha(original) == old['source_array_sha256']
        target = OUT/'targets'/f'{name}.npz'
        invoke('characterize', original, target)
        with np.load(target, allow_pickle=False) as data:
            with np.load(PREVIOUS/'targets'/f'{name}.npz', allow_pickle=False) as past:
                for key in ('FFTCorrelations', 'Variation', 'VolumeFractions'):
                    assert np.allclose(data[key][:, :1], past[key], rtol=0, atol=1e-13)
            shapes = {k: list(data[k].shape) for k in ('FFTCorrelations', 'Variation', 'VolumeFractions')}
        rows.append({'field': name, 'reference': old['source_array'],
                     'reference_sha256': old['source_array_sha256'],
                     'reference_content_sha256': sha256(ref.tobytes()).hexdigest(),
                     'target_sha256': sha(target), 'shape_by_descriptor': shapes})
    write(OUT/'TARGET_REGISTRY.json', {'observations': rows})
    write(FROZEN, {'registration_sha256': sha(PLAN), 'native_adapter_sha256': sha(SOURCE),
                   'orchestrator_sha256': sha(Path(__file__)),
                   'projection_sha256': sha(ROOT/'scripts/v082_projection.py'),
                   'shared_evaluator_sha256': sha(ROOT/'scripts/v082_benchmark.py'),
                   'qualification_sha256': sha(OUT/'QUALIFICATION.json'),
                   'upstream': actual, 'targets': rows})


def morphology(name, labels, ref):
    return measurements(name, labels, ref) | hard_geometry(labels) | {
        'native_counts': np.bincount(labels.ravel(), minlength=3).tolist(),
        'solid_topology': topology(labels != 2)}


def run_slot(name, seed, ref, budget):
    target = OUT/'targets'/f'{name}.npz'
    stage = WORK/'heldout'/f'{name}_{seed}'
    archive = ARCHIVE/f'{name}_{seed}.npz'
    invoke('minimize', target, seed, budget, stage, archive)
    native = np.load(stage/'native.npy', allow_pickle=False)
    with np.load(archive, allow_pickle=False) as data:
        soft = data['scores']
    quota = np.bincount(ref.ravel(), minlength=3)
    projected = project(soft, quota)
    if not np.array_equal(np.bincount(projected.ravel(), minlength=3), quota):
        raise ValueError('Exact count projection failed')
    pre = morphology(name, native, ref)
    post = morphology(name, projected, ref)
    eligible = not post['failures']
    top = OUT/'arrays'/name/f'seed_{seed}.npy'
    raw = top.with_stem(top.stem + '_native')
    top.parent.mkdir(parents=True, exist_ok=True)
    np.save(top, projected, allow_pickle=False)
    copyfile(stage/'native.npy', raw)
    lost_score = np.take_along_axis(soft, native[..., None], axis=2) - np.take_along_axis(
        soft, projected[..., None], axis=2)
    return read(stage/'execution.json') | {
        'field': name, 'seed': seed, 'eligible': eligible,
        'status': 'ELIGIBLE' if eligible else 'MORPHOLOGY_OR_TOPOLOGY_FAILURE',
        'array': top.relative_to(ROOT).as_posix(), 'array_sha256': sha(top),
        'native_array': raw.relative_to(ROOT).as_posix(), 'native_array_sha256': sha(raw),
        'archive_sha256': sha(archive), 'archive_bytes': archive.stat().st_size,
        'target_sha256': sha(target), 'native': pre, 'projected': post,
        'reassigned_pixels': int(np.count_nonzero(native != projected)),
        'reassigned_fraction': float(np.mean(native != projected)),
        'assigned_score_cost': float(lost_score.sum()), 'exact_projected': True,
        'strict_loss': post['historical_withheld'] if eligible else 5.,
        'independent_loss': post['strict_independent'] if eligible else 5.}


def evaluate():
    p = read(PLAN)
    frozen = read(FROZEN)
    if frozen['registration_sha256'] != sha(PLAN) or frozen['native_adapter_sha256'] != sha(SOURCE):
        raise ValueError('Registration or upstream adapter changed after freeze')
    if frozen['orchestrator_sha256'] != sha(Path(__file__)):
        raise ValueError('Orchestrator changed after freeze')
    for row in frozen['targets']:
        if row['target_sha256'] != sha(OUT/'targets'/f"{row['field']}.npz"):
            raise ValueError('A frozen target changed')
    reference = references()
    destination = OUT/'GEOMETRY.json'
    rows = read(destination)['observations'] if destination.exists() else []
    seen = {(r['field'], r['seed']) for r in rows}
    for name in p['fields']:
        for seed in p['seeds']:
            if (name, seed) in seen:
                continue
            try:
                row = run_slot(name, seed, reference[name], p['method']['maxfun_per_level'])
            except (subprocess.SubprocessError, ValueError, AssertionError, OSError) as exc:
                row = {'field': name, 'seed': seed, 'eligible': False, 'strict_loss': 5.,
                       'independent_loss': 5., 'status': 'EXECUTION_OR_PROJECTION_FAILURE', 'detail': str(exc)}
            rows.append(row)
            write(destination, {'method_sha256': sha(FROZEN), 'observations': rows})
            print(name, seed, row['status'], row.get('reassigned_pixels'), flush=True)
    csv_write(OUT/'GEOMETRY.csv', [flatten(r) for r in rows])
    free = disk_usage(ARCHIVE).free if ARCHIVE.exists() else disk_usage(WORK).free
    allowance = p['mechanics']['free_disk_reserve_bytes'] + p['mechanics']['minimum_additional_pair_capacity_bytes']
    designated = [{'field': r['field'], 'seed': r['seed'], 'array': r.get('array'),
                   'array_sha256': r.get('array_sha256'), 'scheduled_directions': ['X', 'Y'],
                   'status': ('INELIGIBLE_STRUCTURE' if not r['eligible'] else
                              'HOLD_DISK_RESERVE' if free < allowance else 'ELIGIBLE_AWAITING_NATIVE'),
                   'accepted_source_solves': 0, 'independent_readbacks': 0, 'Ex': None, 'Ey': None}
                  for r in rows if r['seed'] in p['mechanics']['seeds']]
    write(OUT/'NATIVE_DESIGNATIONS.json', {'free_disk_bytes': free, 'pair_required_bytes': allowance,
                                          'observations': designated})


def flatten(row):
    out = {k: v for k, v in row.items() if k not in ('history', 'stages', 'native', 'projected')}
    for part in ('native', 'projected'):
        data = row.get(part, {})
        for key in ('native_counts', 'visible', 'historical_withheld', 'strict_independent',
                    'fiber.noise_fraction', 'void.noise_fraction', 'failures'):
            out[f'{part}_{key}'] = data.get(key)
        out[f'{part}_solid_admissible'] = data.get('solid_topology', {}).get('jointly_admissible')
    for key in ('nit', 'nfev', 'njev'):
        out[key] = sum(s[key] for s in row.get('stages', []))
    for stage in row.get('stages', []):
        out[f"level_{stage['shape'][0]}_termination"] = stage['message']
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'evaluate'))
    globals()[parser.parse_args().stage]()
