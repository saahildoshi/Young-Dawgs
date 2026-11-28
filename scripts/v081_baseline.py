"""Finite-domain, exact-composition exchange annealing for the new comparator."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np

from scripts.v077_geometry import finite_correlation, regions
from scripts.v078_cohort import COHORT
from scripts.v078_structure import eligible, field_bounds, reference_labels, score, visible, withheld, VISIBLE_SCALES, WITHHELD_SCALES
from scripts.v079_discovery import csv_write, strict
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, read, write
from scripts.v081_native import PLAN, RUN, slot

STAGE = 'external_reconstruction_baseline'
P3_SCALES = {'complete': 8., 'diameter_mean_px': 2., 'diameter_sd_px': 2., 'centroid_nn_mean_px': 3.}
P3_WITHHELD = {'aspect_q90': .6, 'centroid_nn_cv': .16, 'noise_pixel_fraction': .03}


def integer_counts(fractions, size):
    weights=np.asarray(fractions)*size
    counts=np.floor(weights).astype(int)
    remainder=size-counts.sum()
    counts[np.argsort(-(weights-counts),kind='stable')[:remainder]]+=1
    return counts


def exact_counts(initial, counts, rng):
    if initial is None:
        pixels=np.repeat(np.arange(len(counts),dtype=np.uint8),counts)
        rng.shuffle(pixels)
        return pixels
    pixels=initial.ravel().copy()
    have=np.bincount(pixels,minlength=len(counts))
    surplus=np.concatenate([rng.choice(np.flatnonzero(pixels==code),int(c-d),replace=False)
                            for code,(c,d) in enumerate(zip(have,counts,strict=True)) if c>d]
                           or [np.array([],dtype=np.int64)])
    needed=np.repeat(np.arange(len(counts),dtype=np.uint8),np.maximum(counts-have,0))
    rng.shuffle(needed)
    pixels[surplus]=needed
    return pixels


def neighbours(side,lags):
    y,x=np.indices((side,side)).reshape(2,-1)
    entries=[]
    for lag in lags:
        for dy,dx in ((0,lag),(lag,0)):
            for sign in (-1,1):
                ny,nx=y+sign*dy,x+sign*dx
                inside=(ny>=0)&(ny<side)&(nx>=0)&(nx<side)
                entries.append(np.where(inside,ny*side+nx,side*side))
    return np.asarray(entries,dtype=np.int32).T


def pair_count(labels, code, lag, axis):
    a=labels==code
    lo,hi=(a[:,:-lag],a[:,lag:]) if axis=='x' else (a[:-lag,:],a[lag:,:])
    return int(np.count_nonzero(lo&hi))


def pairs(labels, codes, lags):
    return np.asarray([[pair_count(labels,code,lag,axis) for lag in lags for axis in ('x','y')]
                       for code in codes],dtype=float)


def correlations(labels,codes,lags):
    side=labels.shape[0]
    return pairs(labels,codes,lags)/np.repeat([side*(side-lag) for lag in lags],2)


def delta(pixels,neighbour,point_a,point_b,phase_a,phase_b):
    a,b=neighbour[point_a],neighbour[point_b]
    counts_a=pixels[a]
    counts_b=pixels[b]
    # Their shared edge is unlike both before and after the proposal.
    hit=lambda values,sites,excluded,phase: ((values==phase)&(sites!=excluded)).reshape(-1,2).sum(axis=1)
    return (hit(counts_b,b,point_a,phase_a)-hit(counts_a,a,point_b,phase_a),
            hit(counts_a,a,point_b,phase_b)-hit(counts_b,b,point_a,phase_b))


def anneal(layout, target, lags, steps, temperatures, rng):
    side=layout.shape[0]
    n=side**2
    positions=[np.flatnonzero(layout.ravel()==phase) for phase in range(len(target))]
    phases=np.flatnonzero([len(items) for items in positions])
    if len(phases)<2:
        return layout, 0
    phase_pairs=np.array([(a,b) for a in phases for b in phases if a<b])
    adjacency=neighbours(side,lags)
    pixels=np.append(layout.ravel(),np.uint8(255))
    den=np.repeat([side*(side-lag) for lag in lags],2)
    residual=pairs(layout,range(len(target)),lags)/den-target
    # Stabilize rare phases without dividing by zero.
    weights=1/np.maximum(np.array([len(p) for p in positions])/n,0.02)**2
    pair_choices=phase_pairs[rng.integers(len(phase_pairs),size=steps)]
    draws=rng.random((steps,3))
    accepted=0
    for i,((a,b),draw) in enumerate(zip(pair_choices,draws,strict=True)):
        ia,ib=int(draw[0]*len(positions[a])),int(draw[1]*len(positions[b]))
        pa,pb=positions[a][ia],positions[b][ib]
        da,db=delta(pixels,adjacency,pa,pb,a,b)
        da,db=da/den,db/den
        change=(weights[a]*np.dot(da,2*residual[a]+da)+weights[b]*np.dot(db,2*residual[b]+db))/residual.size
        temperature=temperatures[0]*(temperatures[1]/temperatures[0])**(i/max(1,steps-1))
        if change<=0 or np.log(draw[2]) < -change/temperature:
            residual[a]+=da
            residual[b]+=db
            pixels[pa],pixels[pb]=b,a
            positions[a][ia],positions[b][ib]=pb,pa
            accepted+=1
    return pixels[:-1].reshape(side,side),accepted


def realize(targets, fractions, config, seed, candidate):
    rng=np.random.default_rng(np.random.SeedSequence([seed,candidate]))
    layout=None
    accepted=[]
    lags=config['lags']
    for scale,target,steps,temp in zip(config['levels'],targets,config['sweeps_per_level'],config['temperatures'],strict=True):
        side=256//scale
        if layout is not None:
            layout=layout.repeat(2,0).repeat(2,1)
        layout=exact_counts(layout,integer_counts(fractions,side**2),rng).reshape(side,side)
        layout,count=anneal(layout,target,lags,steps,temp,rng)
        accepted.append(count)
    return layout, accepted


def public(labels,p3):
    if p3:
        values=regions(labels==1)
        return {k:values[k] for k in P3_SCALES}
    return visible(labels)


def protected(labels,p3):
    if p3:
        values=regions(labels==1)
        return {k:values[k] for k in P3_WITHHELD}
    return strict(withheld(labels))


def run_seed(task):
    field, seed, ref, config=task
    start=perf_counter()
    p3=field=='P3'
    codes=range(2 if p3 else 3)
    counts={str(i):int((ref==i).sum()) for i in range(3)}
    fractions=np.array([counts[str(i)]/ref.size for i in codes])
    bounds=field_bounds(ref)
    vis=public(ref,p3)
    scales=P3_SCALES if p3 else VISIBLE_SCALES
    protected_scales=P3_WITHHELD if p3 else WITHHELD_SCALES
    multires=[correlations(ref,codes,[lag*scale for lag in config['lags']]) for scale in config['levels']]
    candidates=[]
    arrays=[]
    for candidate in range(config['outer_candidates']):
        begin=perf_counter()
        labels,accepts=realize(multires,fractions,config,seed,candidate)
        errors=eligible(labels,counts,bounds)
        public_loss=score(public(labels,p3),vis,scales)['loss']
        candidates.append({'candidate':candidate,'accepted_swaps':accepts,
            'visible_loss':public_loss,'failures':errors,'seconds':perf_counter()-begin})
        arrays.append(labels)
    chosen=min(range(len(candidates)), key=lambda i:(bool(candidates[i]['failures']),candidates[i]['visible_loss'],i))
    row=candidates[chosen]
    labels=arrays[chosen]
    fit=score(protected(labels,p3),protected(ref,p3),protected_scales)['loss']
    targets={'phase_counts':counts,'visible':vis,'pair_correlations':[a.tolist() for a in multires]}
    native=np.where(labels==1,5,1).astype(np.uint8) if p3 else labels
    path=RUN/STAGE/'arrays'/field/f'seed_{seed}.npy'
    path.parent.mkdir(parents=True,exist_ok=True)
    np.save(path,native,allow_pickle=False)
    return slot(field,'DIRECT_EXCHANGE',seed,path.relative_to(ROOT).as_posix(),sha(path),not row['failures'],
                5. if row['failures'] else fit) | {'withheld_diagnostic':fit,'selected':chosen,
                    'targets':targets,'candidates':candidates,'visible_loss':row['visible_loss'],
                    'semantic_native_labels':list(map(int,np.unique(native))),'seconds':perf_counter()-start}


def references():
    pilot=campaign(0)/'references'
    p3=np.load(pilot/'P3/evaluation_only_labels.npy',allow_pickle=False)
    out={'P3':(p3==5).astype(np.uint8),'F1':np.load(pilot/'F1/evaluation_only_labels.npy',allow_pickle=False)}
    out.update({k:reference_labels(v) for k,v in read(COHORT)['sampled_fields'].items()})
    return out


def run():
    out=RUN/STAGE/'GEOMETRY.json'
    if out.exists():
        raise FileExistsError(out)
    cfg=read(PLAN)['baseline']
    refs=references()
    base={'registration_sha256':sha(PLAN),'source_sha256':sha(__file__)}
    jobs=[(field,seed,refs[field],cfg) for field in cfg['fields']
          for seed in cfg['development_seeds']+cfg['heldout_seeds']]
    rows=[]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for row in pool.map(run_seed,jobs):
            rows.append(row)
            print(row['field'],row['seed'],row['eligible'],row['strict_loss'],flush=True)
    development=[r for r in rows if r['seed'] in cfg['development_seeds']]
    heldout=[r for r in rows if r['seed'] in cfg['heldout_seeds']]
    write(RUN/STAGE/'DEVELOPMENT.json',base|{'observations':development})
    write(out,base|{'observations':heldout})
    csv_write(RUN/STAGE/'GEOMETRY.csv',heldout)
    write(RUN/STAGE/'NATIVE_COHORT.json',base|{'observations':[
        row for row in heldout if row['seed']==cfg['primary_native_seed'] and row['field'] in cfg['mechanical_fields']]})


if __name__=='__main__':
    run()
