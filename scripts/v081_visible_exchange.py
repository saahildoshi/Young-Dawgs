"""Information-matched exact-area direct annealing with structured starts."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
from itertools import product

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from metamaterial_eval.composites.microscopy import describe, errors, HIDDEN, VISIBLE
from scripts.v078_structure import eligible, field_bounds, score, visible, withheld, VISIBLE_SCALES, WITHHELD_SCALES
from scripts.v079_discovery import csv_write, strict
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, read, write
from scripts.v081_baseline import references
from scripts.v081_native import PLAN, RUN, slot

STAGE='visible_exchange_baseline'
FOLLOWUP=RUN/'protocol/QUALIFICATION_FOLLOWUP.json'


def ranked_sites(rng,count,components,available,elongation,spread):
    side=available.shape[0]
    if count==0:
        return np.zeros_like(available)
    components=max(1,components)
    # Slightly supersample total sites because complete-region targets exclude boundaries.
    rows=round(np.sqrt(components))+1
    cols=max(2,round(components/(rows-1))+1)
    y_step,x_step=side/rows,side/cols
    # Void seeds remain unconstrained until the final common geometry gate.
    sites=np.array([((y+.5)*y_step,(x+.48+.14*(y%2))*x_step)
                    for y,x in product(range(rows),range(cols))])
    sites+=rng.uniform(-.14,.14,size=sites.shape)*[y_step,x_step]
    yx=np.indices(available.shape).reshape(2,-1).T
    _,index=cKDTree(sites).query(yx,k=min(5,len(sites)))
    angle=rng.uniform(0,np.pi,len(sites))
    weights=np.exp(np.clip(rng.normal(0,spread,len(sites)),-.65,.65))
    ratio=np.broadcast_to(np.clip(elongation,1.,2.2),len(sites))
    displacement=yx[:,None,:]-sites[index]
    dy,dx=displacement[:,:,0],displacement[:,:,1]
    cos,sin=np.cos(angle[index]),np.sin(angle[index])
    u,v=dx*cos+dy*sin,dy*cos-dx*sin
    costs=((u*u/ratio[index]+v*v*ratio[index])/weights[index]**2).min(axis=1)
    choices=np.flatnonzero(available.ravel())
    order=np.argsort(costs[choices],kind='stable')
    if len(choices)<count:
        raise ValueError('Insufficient distinct admissible phase pixels')
    mask=np.zeros(side**2,dtype=bool)
    mask[choices[order[:count]]]=True
    return mask.reshape(available.shape)


def start(rng,shape,counts,target,p3):
    total=np.ones(shape,dtype=bool)
    if p3:
        fiber_count=target['complete_regions']
        aspect=target['aspect_mean'] or 1.
        spread=min(.32,(target['diameter_std_px'] or 0) / max(1,target['diameter_mean_px'] or 1))
        void=np.zeros(shape,dtype=bool)
    else:
        fiber_count=target['fiber.complete']
        spread=min(.27,(target['fiber.diameter_sd_px'] or 0) / max(1,target['fiber.diameter_mean_px'] or 1))
        aspect=1.1
        void=ranked_sites(rng,counts['2'],target['void.count4'],total,1.35,.12)
    fiber=ranked_sites(rng,counts['1'],fiber_count,~void,aspect,spread)
    out=fiber.astype(np.uint8)
    out[void]=2
    return out


def propose(rng,layout):
    phase=int(rng.integers(1,3)) if np.any(layout==2) else 1
    ids,n=ndi.label(layout==phase)
    if not n:
        return None
    label=int(rng.integers(1,n+1))
    yy,xx=np.nonzero(ids==label)
    dy,dx=rng.integers(-14,15,size=2)
    sy,sx=yy+dy,xx+dx
    if not (dy or dx) or sy.min()<0 or sx.min()<0 or sy.max()>=len(layout) or sx.max()>=len(layout):
        return None
    other=layout[sy,sx]
    if np.any((other!=0)&(ids[sy,sx]!=label)):
        return None
    out=layout.copy()
    out[yy,xx]=0
    out[sy,sx]=phase
    return out


def result(value,reference,p3,hidden=False):
    if p3:
        native=np.where(value==1,5,1).astype(np.uint8)
        keys=HIDDEN['P3'] if hidden else VISIBLE['P3']
        loss=errors(describe(native,'P3'),reference,'P3',keys)['mean']
        return loss if loss is not None else 5.
    scales=WITHHELD_SCALES if hidden else VISIBLE_SCALES
    observed=withheld(value) if hidden else visible(value)
    return score(observed,reference,scales)['loss']


def seed_case(task):
    field,seed,ref,cfg=task
    init=perf_counter()
    p3=field=='P3'
    target=describe(np.where(ref==1,5,1).astype(np.uint8),'P3') if p3 else visible(ref)
    bounds=field_bounds(ref)
    counts={str(i):int((ref==i).sum()) for i in range(3)}
    rng=np.random.default_rng(seed)
    results=[]
    arrays=[]
    for candidate in range(cfg['initializations']):
        layout=start(rng,ref.shape,counts,target,p3)
        failures=eligible(layout,counts,bounds)
        loss=result(layout,target,p3)
        selected=(bool(failures),loss)
        best=layout
        accepted=0
        evaluated=1
        for iteration in range(cfg['move_trials']):
            moved=propose(rng,layout)
            if moved is None:
                continue
            candidate_errors=eligible(moved,counts,bounds)
            new_loss=result(moved,target,p3)
            evaluated+=1
            # Same final feasibility rule applies during search through an explicit penalty.
            diff=new_loss-loss +5*(bool(candidate_errors)-bool(failures))
            high,low=cfg['temperature']
            t=high*(low/high)**(iteration/max(1,cfg['move_trials']-1))
            if diff<=0 or np.log(rng.random()) < -diff/t:
                layout,failures,loss=moved,candidate_errors,new_loss
                accepted+=1
                if (bool(failures),loss)<selected:
                    selected=bool(failures),loss
                    best=layout
        results.append({'candidate':candidate,'eligible':not selected[0],'visible_loss':selected[1],
            'failures':eligible(best,counts,bounds),'eligible_proposals':accepted,'visible_evaluations':evaluated})
        arrays.append(best)
    idx=min(range(len(results)),key=lambda i:(not results[i]['eligible'],results[i]['visible_loss'],i))
    chosen=results[idx]
    hidden_ref=target if p3 else strict(withheld(ref))
    diagnostic=result(arrays[idx],hidden_ref,p3,True)
    native=np.where(arrays[idx]==1,5,1).astype(np.uint8) if p3 else arrays[idx]
    out=RUN/STAGE/'arrays'/field/f'seed_{seed}.npy'
    out.parent.mkdir(parents=True,exist_ok=True)
    np.save(out,native,allow_pickle=False)
    relative=out.relative_to(ROOT).as_posix()
    return slot(field,'VISIBLE_EXCHANGE',seed,relative,sha(out),chosen['eligible'],diagnostic if chosen['eligible'] else 5.) | {
        'candidates':results,'selected':idx,'visible_loss':chosen['visible_loss'],
        'withheld_diagnostic':diagnostic,'seconds':perf_counter()-init}


def run():
    out=RUN/STAGE/'GEOMETRY.json'
    if out.exists():
        raise FileExistsError(out)
    cfg=read(FOLLOWUP)['baseline']
    refs=references()
    specs=[(name,seed,refs[name],cfg) for name in read(PLAN)['baseline']['fields'] for seed in cfg['seeds']]
    observations=[]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for row in pool.map(seed_case,specs):
            print(row['field'],row['seed'],row['eligible'],row['strict_loss'],flush=True)
            observations.append(row)
    meta={'registration_sha256':sha(PLAN),'followup_sha256':sha(FOLLOWUP),'source_sha256':sha(Path(__file__))}
    write(out,meta|{'observations':observations})
    csv_write(RUN/STAGE/'GEOMETRY.csv',observations)
    write(RUN/STAGE/'NATIVE_COHORT.json',meta|{'observations':[
        r for r in observations if r['seed']==cfg['mechanical_seed'] and r['field'] in cfg['mechanical_fields']]})


if __name__=='__main__':
    run()
