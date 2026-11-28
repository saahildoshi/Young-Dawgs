"""Characterize references, freeze MCRpy budget, and evaluate held-out geometry."""
import argparse
from pathlib import Path
import subprocess
from tempfile import gettempdir

import numpy as np

from metamaterial_eval.composites.microscopy import describe as pilot_describe, errors as pilot_errors, HIDDEN, VISIBLE
from scripts.v078_structure import eligible, field_bounds, visible, withheld, score, VISIBLE_SCALES, WITHHELD_SCALES
from scripts.v079_discovery import strict, csv_write
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, read, write
from scripts.v081_baseline import references
from scripts.v082_mcrpy import DESCRIPTORS, WEIGHTS
from scripts.v082_native import PLAN, RUN, NATIVE
from scripts.v081_native import slot
from scripts.v082_projection import project

ROOT_OUT=RUN/'differentiable'
TARGETS=ROOT_OUT/'targets'
METHOD=ROOT_OUT/'METHOD_FROZEN.json'
SCRATCH=Path(gettempdir())/'yd-v082-mcrpy'
PYTHON=SCRATCH/'env/Scripts/python.exe'
SOURCE=ROOT/'scripts/v082_mcrpy.py'
SOFT=NATIVE.parent/'relaxed_scores'
EXTERNAL_EXPOSED=('fiber.S2_mean_16','fiber.S2_mean_32','interface_density_0_1',
                  'fiber.window_16px_fraction_sd','fiber.window_32px_fraction_sd')


def invoke(*args,cwd=None):
    return subprocess.run([str(PYTHON),str(SOURCE),*map(str,args)],check=True,
                          cwd=cwd or SCRATCH,timeout=480)


def prepare():
    source=SCRATCH/'source'
    actual=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()
    assert actual==read(PLAN)['upstream_mcrpy']
    q=read(SCRATCH/'qualification/QUALIFICATION.json')
    write(ROOT_OUT/'QUALIFICATION.json',{'observations':q,'upstream':actual})
    originals=references()
    inputs=SCRATCH/'characterization_inputs'
    inputs.mkdir(exist_ok=True)
    rows=[]
    for name in read(PLAN)['geometry_fields']:
        ref=originals[name]
        src=inputs/f'{name}.npy'
        np.save(src,ref,allow_pickle=False)
        product=TARGETS/f'{name}.npz'
        if not product.exists():
            invoke('characterize',src,product,'--limit',16)
        with np.load(product,allow_pickle=False) as data:
            assert np.array_equal(data['counts'],np.bincount(ref.ravel()))
        if name.startswith('F1_EXT'):
            from scripts.v078_cohort import COHORT
            hist=read(COHORT)['sampled_fields'][name]
            archived=ROOT/hist['categorical_array_path']
        else:
            archived=campaign(0)/f'references/{name}/evaluation_only_labels.npy'
        rows.append({'field':name,'source_array_sha256':sha(archived),'source_array':archived.relative_to(ROOT).as_posix(),
                     'mapping':{'0':1,'1':5} if name=='P3' else {'0':0,'1':1,'2':2},
                     'target_sha256':sha(product),'target_count':np.bincount(ref.ravel()).tolist()})
    write(ROOT_OUT/'TARGET_REGISTRY.json',{'observations':rows})
    freeze=subprocess.check_output([str(PYTHON),'-c',
       'import sys,platform,json;from importlib.metadata import distributions;print(json.dumps({"python":sys.version,"platform":platform.system(),"packages":{d.metadata["Name"]:d.version for d in distributions()}}))'],
       cwd=SCRATCH,text=True)
    write(ROOT_OUT/'ENVIRONMENT.json',__import__('json').loads(freeze))


def measurements(name,value,ref):
    counts={str(i):int((ref==i).sum()) for i in range(3)}
    observed_counts={str(i):int((value==i).sum()) for i in range(3)}
    shape_failures=eligible(value,observed_counts,field_bounds(ref))
    failures=shape_failures+(['EXACT_COMPOSITION'] if observed_counts!=counts else [])
    if name=='P3':
        native=lambda a: np.where(a==1,5,1).astype(np.uint8)
        a,b=pilot_describe(native(value),'P3'),pilot_describe(native(ref),'P3')
        get=lambda names:pilot_errors(a,b,'P3',names)
        v,w=get(VISIBLE['P3']),get(HIDDEN['P3'])
        independent=get(['nearest_neighbor_mean_px','nearest_neighbor_cv','matrix_lcc'])
        return {'failures':failures,'shape_failures':shape_failures,'visible':v['mean'],
                'historical_withheld':w['mean'],'strict_independent':independent['mean'],
                'visible_per_feature':v['per_metric'],'withheld_per_feature':w['per_metric']}
    visible_fit=score(visible(value),visible(ref),VISIBLE_SCALES)
    target=strict(withheld(ref))
    model=withheld(value)
    historical=score(model,target,WITHHELD_SCALES)
    safe={k:v for k,v in target.items() if k not in EXTERNAL_EXPOSED}
    independent=score(model,safe,WITHHELD_SCALES)
    return {'failures':failures,'shape_failures':shape_failures,'visible':visible_fit['loss'],
            'historical_withheld':historical['loss'],'strict_independent':independent['loss'],
            'visible_per_feature':visible_fit['errors_by_descriptor'],
            'withheld_per_feature':historical['errors_by_descriptor']}


def one(name,seed,iterations,ref,*,development):
    cohort='development' if development else 'heldout'
    case=SCRATCH/cohort/f'{name}_{seed}'
    case.mkdir(parents=True,exist_ok=True)
    soft=SOFT/cohort/f'{name}_{seed}.npz'
    invoke('reconstruct',TARGETS/f'{name}.npz',seed,iterations,case,'--soft',soft,cwd=case)
    with np.load(soft,allow_pickle=False) as a:
        field=a['scores']
    naive=np.load(case/'native.npy',allow_pickle=False)
    target_counts=np.bincount(ref.ravel())
    projected=project(field,target_counts)
    ns=measurements(name,naive,ref)
    ps=measurements(name,projected,ref)
    assert np.array_equal(np.bincount(projected.ravel()),target_counts)
    result_dir=ROOT_OUT/cohort/'arrays'/name
    result_dir.mkdir(parents=True,exist_ok=True)
    encoded = lambda v: np.where(v==1,5,1).astype(np.uint8) if name=='P3' else v
    top=result_dir/f'seed_{seed}.npy'
    raw=result_dir/f'seed_{seed}_native.npy'
    np.save(top,encoded(projected),allow_pickle=False)
    np.save(raw,encoded(naive),allow_pickle=False)
    cost=np.take_along_axis(field,naive[:,:,None],axis=2)-np.take_along_axis(field,projected[:,:,None],axis=2)
    row=read(case/'execution.json')
    return row | {'field':name,'arm':'MCRPY_FFT_TV',
        'status':'ELIGIBLE' if not ps['failures'] else 'MORPHOLOGY_OR_TOPOLOGY_FAILURE',
        'array':top.relative_to(ROOT).as_posix(),'sha256':sha(top),
        'native_array':raw.relative_to(ROOT).as_posix(),'native_file_sha256':sha(raw),
        'soft_archive_sha256':sha(soft),'target_sha256':sha(TARGETS/f'{name}.npz'),
        'projected_counts':target_counts.tolist(),'changed_pixels':int(np.count_nonzero(naive!=projected)),
        'total_assigned_score_cost':float(cost.sum()),'native_diagnostics':ns,'projected_diagnostics':ps,
        'strict_loss':5. if ps['failures'] else ps['historical_withheld'],
        'strict_independent_all_attempt':5. if ps['failures'] else ps['strict_independent'],
        'eligible':not ps['failures']}


def develop():
    first=ROOT_OUT/'development/GEOMETRY.json'
    if first.exists():
        raise FileExistsError(first)
    items=[]
    ref=references()
    for name, seed in zip(('P3','F1_EXT_02'),read(PLAN)['development_seeds'],strict=True):
        items.append(one(name,seed,100,ref[name],development=True))
    write(first,{'observations':items})
    assert all(r['last_callback_loss']<r['first_callback_loss'] for r in items)
    if max(r['seconds'] for r in items)<110:
        limit=250
    else:
        limit=125
    write(METHOD,{'condition':'D2','max_iterations':limit,'development_sha256':sha(first),
        'qualification_sha256':sha(ROOT_OUT/'QUALIFICATION.json'),
        'target_registry_sha256':sha(ROOT_OUT/'TARGET_REGISTRY.json'),
        'adapter_sha256':sha(SOURCE),'evaluator_sha256':sha(Path(__file__)),
        'projection_sha256':sha(ROOT/'scripts/v082_projection.py'),
        'objective':dict(zip(DESCRIPTORS,WEIGHTS,strict=True)),'fft_max_axis_lag':15,
        'boundary':'Periodic objective; finite nonperiodic independent categorical evaluator',
        'optimizer':'MCRpy LBFGSB, MSE, phase-sum penalty 1000, one full-resolution start, 1e-12 declared tolerance',
        'independent_initialization':'Upstream NumPy Normal(0.5, 0.1 SD), clipped, seeded 12720–12723',
        'budget_rule':'250 steps if both 100-step development executions finish in <110 s; otherwise 125',
        'periodic_historical_overlap_excluded_from_independent':list(EXTERNAL_EXPOSED),
        'no_source_raster_optimizer_arguments':True,'timeout_seconds_per_process':480})


def evaluate():
    frozen=read(METHOD)
    assert frozen['adapter_sha256']==sha(SOURCE) and frozen['evaluator_sha256']==sha(Path(__file__))
    assert frozen['projection_sha256']==sha(ROOT/'scripts/v082_projection.py')
    assert frozen['target_registry_sha256']==sha(ROOT_OUT/'TARGET_REGISTRY.json')
    registry={r['field']:r for r in read(ROOT_OUT/'TARGET_REGISTRY.json')['observations']}
    ref=references()
    config=read(PLAN)
    out=ROOT_OUT/'heldout/GEOMETRY.json'
    finished=read(out)['observations'] if out.exists() else []
    completed={(r['field'],r['seed']) for r in finished}
    for name in config['geometry_fields']:
        assert sha(TARGETS/f'{name}.npz')==registry[name]['target_sha256']
        for seed in config['heldout_seeds']:
            if (name,seed) in completed:
                continue
            try:
                row=one(name,seed,frozen['max_iterations'],ref[name],development=False)
            except (subprocess.SubprocessError,ValueError,AssertionError) as exc:
                row={'field':name,'seed':seed,'eligible':False,'status':'OPTIMIZATION_OR_PROJECTION_FAILURE',
                     'detail':str(exc),'strict_loss':5.,'strict_independent_all_attempt':5.,
                     'array':None,'sha256':None}
            finished.append(row)
            write(out,{'method_sha256':sha(METHOD),'observations':finished})
            print(name,seed,row['status'],flush=True)
    csv_write(out.with_suffix('.csv'),[{k:v for k,v in r.items() if k!='history'} for r in finished])
    native=[slot(r['field'],'MCRPY_FFT_TV',r['seed'],r['array'],r['sha256'],r['eligible'],r['strict_loss'])
            for r in finished if r['field'] in config['differentiable_native_fields'] and
            r['seed']==config['differentiable_native_seed']]
    write(RUN/'differentiable_mechanics/NATIVE_COHORT.json',{'registration_sha256':sha(PLAN),
          'geometry_sha256':sha(out),'observations':native})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare','develop','evaluate'))
    globals()[parser.parse_args().stage]()
