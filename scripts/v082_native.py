"""Register archived exact-fiber pairs and run the unchanged H2/H3 evaluator."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil

import numpy as np
import psutil

from metamaterial_eval.simulation.mesh_artifacts import artifact_root
from scripts import v081_native as old
from scripts.v077_geometry import load_generator
from scripts.v078_structure import eligible, field_bounds
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, read, write
from scripts.v081_baseline import references

RUN = ROOT / 'experiments/pipeline_v0.8.2/run_001'
NATIVE = artifact_root() / 'solver/v082/run_001'
PLAN = RUN / 'protocol/REGISTRATION.json'
PROTOCOL = RUN / 'protocol/PROTOCOL.json'
GIB = 2**30
HISTORY = old.RUN / 'fixed_fiber_counterfactuals'


def pair_proof(anchor, ranked, target):
    a, b = (np.load(ROOT / row['array'], allow_pickle=False) for row in (anchor, ranked))
    for row in (anchor, ranked):
        assert sha(ROOT / row['array']) == row['sha256']
    counts = {str(i): int((target == i).sum()) for i in range(3)}
    for raster in a, b:
        assert not eligible(raster, counts, field_bounds(target))
    fiber = a == 1
    assert np.array_equal(fiber, b == 1)
    assert not np.any(fiber & (a != b))
    mask_hash = lambda image: sha256(image.tobytes()).hexdigest()
    assert mask_hash(fiber) == anchor['fiber_sha256'] == ranked['anchor_sha256']
    diagnostic = {'fiber_sha256': mask_hash(fiber), 'phase_counts': counts,
                  'neutral_void_sha256': mask_hash(a == 2), 'ranked_void_sha256': mask_hash(b == 2),
                  'difference_sha256': mask_hash(a != b), 'different_pixels': int(np.count_nonzero(a != b)),
                  'exact_fiber_match': True}
    return diagnostic, a != b


def register():
    assert not PLAN.exists()
    a = read(HISTORY / 'GEOMETRY.json')['observations']
    b = read(HISTORY / 'TOPOLOGY_GATED.json')['observations']
    source_native = read(HISTORY / 'NATIVE_RESULTS.json')['observations']
    ref = references()
    plan = {
        'starting_head': 'edff60e792a3b5bf8c7794a09883dc94a73c6f8f',
        'reviewed_pdf_sha256': {n: sha(ROOT / 'manuscript/v0.8.1/build' / f'{n}.pdf')
                               for n in ('manuscript','supplementary')},
        'upstream_mcrpy': '08b51b7c3be4dd9336d0b45c542fe8a18904a00e',
        'matched_scope': 'Primary D2, native MCRpy objective. Freeze qualified settings before held-out seeds.',
        'geometry_fields': ['P3','F1','F1_EXT_01','F1_EXT_02','F1_EXT_03','F1_EXT_04'],
        'development_seeds': [12710,12711],
        'heldout_seeds': [12720,12721,12722,12723],
        'differentiable_native_fields': ['F1_EXT_01','F1_EXT_02','F1_EXT_03','F1_EXT_04','F1'],
        'differentiable_native_seed': 12720,
        'p3_mechanics': 'Geometry only in the primary budget. No available authenticated matching biaxial reference.',
        'native': {'max_source': 18, 'raw_GiB': 19, 'reserve_GiB': 43, 'memory_GiB': 12,
                   'minutes': 120, 'failure_caps': [0.05,0.1,0.2],
                   'free_at_registration_bytes': shutil.disk_usage(NATIVE.parent.parent).free,
                   'available_at_registration_bytes': psutil.virtual_memory().available,
                   'order': ['archived paired H2','differentiable H2 if eligible','archived first-new paired H3 if affordable']},
        'fixed_h3_selection': 'Lexicographically first archive field and seed with two eligible arms and no accepted v0.8.1 H2 pair.',
        'new_llm_trials': 0,
        'only_previously_characterized_fields': True,
    }
    seen = {str(seed) for seed in plan['heldout_seeds'] + plan['development_seeds']}
    import subprocess
    historical = subprocess.check_output(['git','ls-files','experiments'], cwd=ROOT, text=True)
    assert not any(f'seed_{seed}.' in historical or f'seed_{seed}/' in historical for seed in seen)
    write(PLAN, plan)
    registered=[]
    evidence=[]
    unavailable=[]
    for ranked in sorted(b,key=lambda r:(r['field'],r['seed'])):
        anchor=next(r for r in a if (r['field'],r['seed'],r['arm'])==(ranked['field'],ranked['seed'],'FIXED_NEUTRAL'))
        if not (ranked['eligible'] and anchor['eligible']):
            unavailable.append({'field':ranked['field'],'seed':ranked['seed'],'failures':ranked['failures']})
            continue
        detail, difference=pair_proof(anchor,ranked,ref[ranked['field']])
        path=RUN/'fixed_fiber/differences'/f"{ranked['field']}_{ranked['seed']}.npy"
        path.parent.mkdir(parents=True,exist_ok=True)
        np.save(path,difference,allow_pickle=False)
        persisted=[r['arm'] for r in source_native if r['complete'] and
                     (r['field'],r['seed'])==(ranked['field'],ranked['seed'])]
        exists = set(persisted) >= {anchor['arm'],ranked['arm']}
        evidence.append(detail | {'field':ranked['field'],'seed':ranked['seed'],
            'difference_path':path.relative_to(ROOT).as_posix(),'difference_file_sha256':sha(path),
            'neutral_array_sha256':anchor['sha256'],'ranked_array_sha256':ranked['sha256'],
            'previous_complete_H2':exists})
        registered.extend((anchor,ranked))
    first=next((r for r in evidence if not r['previous_complete_H2']),None)
    write(RUN/'fixed_fiber/PAIR_GEOMETRY.json',{'pairs':evidence,'ineligible':unavailable,
        'archived_gated_source_sha256':sha(HISTORY/'TOPOLOGY_GATED.json')})
    write(RUN/'fixed_fiber/NATIVE_COHORT.json',{'registration_sha256':sha(PLAN),'observations':registered})
    mesh=[] if first is None else [r|{'mesh':3} for r in registered
                                    if (r['field'],r['seed'])==(first['field'],first['seed'])]
    write(RUN/'mesh_verification/NATIVE_COHORT.json',{'registration_sha256':sha(PLAN),'observations':mesh})
    limits=plan['native']
    write(PROTOCOL,{'registration_sha256':sha(PLAN),'evaluator_sha256':sha(old.ENGINE),
         'inherited_code':{f:sha(ROOT/f) for f in old.ENGINE_FILES},
         'resource_limits':{'raw_storage_budget_bytes':limits['raw_GiB']*GIB,
             'disk_reserve_bytes':limits['reserve_GiB']*GIB,'maximum_native_jobs':2*limits['max_source'],
             'native_campaign_seconds':limits['minutes']*60,'solve_timeout_s':1800,'readback_timeout_s':900}})
    print('Archived eligible pairs:',[(r['field'],r['seed']) for r in evidence],flush=True)


def cached_plane_stress():
    result=old.prior_cache()
    for path in sorted((old.RUN/'directional_mechanics').glob('V081_*.json')):
        row=read(path)
        identity=row['identity']
        if row['accepted'] and identity['route']=='scalar':
            result[(identity['geometry_array_sha256'],identity['direction'],identity['mesh_level'])]=path
    return result


def same_mesh_reference(field, mesh):
    if field!='F1':
        return old.referenced(field,mesh)
    original=ROOT/'experiments/pipeline_v0.7.0/run_002_real_microscopy/references/F1/evaluation_only_labels.npy'
    cohort=ROOT/'experiments/pipeline_v0.7.7/run_001/directional_mechanics'
    values={}
    for axis in old.AXES:
        path=cohort/f'reference_original_{axis}_H{mesh}_scalar.json'
        if path.is_file():
            row=old.verify_prior(path)
            if row and row['identity']['geometry_array_sha256']==sha(original):
                values[axis]=row
    return values


def main(stage):
    if stage=='register':
        register()
        return
    executor=load_generator(Path(old.__file__))
    executor.RUN,executor.PLAN,executor.PROTOCOL,executor.RAW=RUN,PLAN,PROTOCOL,NATIVE
    executor.prior_cache=cached_plane_stress
    executor.referenced=same_mesh_reference
    executor.evaluate(stage,RUN/stage/'NATIVE_COHORT.json')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('register','fixed_fiber','differentiable_mechanics','mesh_verification'))
    main(parser.parse_args().stage)
