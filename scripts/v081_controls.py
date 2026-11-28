"""Deterministic independent-stream and fixed-fiber interventions."""
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from scripts.v077_geometry import load_generator
from scripts.v078_cohort import COHORT
from scripts.v078_structure import eligible, field_bounds, reference_labels, score, visible, withheld, VISIBLE_SCALES, WITHHELD_SCALES
from scripts.v079_discovery import strict, csv_write
from scripts.v079_hybrid import BASELINE, CORE, N, SIZE, generate, ranked_void, replace_attributes
from scripts.v081_native import PLAN, RUN, slot
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, read, write


def save(stage, field, arm, seed, labels, ref, failure=None):
    counts={str(i):int((ref==i).sum()) for i in range(3)}
    failed=[failure] if failure else eligible(labels,counts,field_bounds(ref))
    stored=None
    loss=5.
    public=5.
    if labels is not None:
        stored=RUN/stage/'arrays'/field/arm/f'seed_{seed}.npy'
        stored.parent.mkdir(parents=True,exist_ok=True)
        np.save(stored,labels,allow_pickle=False)
    if not failed:
        loss=score(withheld(labels),strict(withheld(ref)),WITHHELD_SCALES)['loss']
        public=score(visible(labels),visible(ref),VISIBLE_SCALES)['loss']
    return slot(field,arm,seed,stored.relative_to(ROOT).as_posix() if stored else None,
        sha(stored) if stored else None,not failed,loss) | {'failures':failed,'visible_loss':public}


def independent(seed, options, target, active):
    """Use a common fiber RNG and a dedicated void RNG in each arm."""
    model=load_generator(BASELINE)
    void_seq,fiber_seq=np.random.SeedSequence(seed).spawn(2)
    rng=np.random.default_rng(void_seq)
    count=options['phase_counts']['2']
    for _ in range(model.MAX_VOID_FIELDS):
        void=(ranked_void(rng,count,target['void.count4'],target['void.diameter_mean_px'] or 0,
                          options['void_dispersion']) if active else model._make_voids(rng,options['void_dispersion'],count))
        if void is not None and model._void_is_admissible(void[CORE],count):
            with replace_attributes(model,{'_make_voids':lambda *args:void}):
                return model.generate_microstructure(fiber_seq,options)
    raise RuntimeError('BOUNDED_VOID_PROPOSALS_EXHAUSTED')


def constrained_ranked(rng, fiber, void_count, complete, diameter, dispersion, attempts):
    if void_count==0:
        return np.zeros_like(fiber)
    complete=min(max(1,complete),max(1,void_count//3),18)
    expected=max(1,round(np.pi*(diameter/2)**2))
    internal=min(void_count,max(complete,expected*complete))
    areas=rng.multinomial(internal-complete,np.full(complete,1/complete))+1
    tasks=[(int(a),False) for a in areas]
    if internal<void_count:
        tasks.append((void_count-internal,True))
    output=np.zeros_like(fiber)
    grid=np.indices(fiber.shape)
    for area, edge in sorted(tasks,reverse=True):
        admissible=~(fiber|ndi.binary_dilation(output))
        if not edge:
            admissible[[0,-1],:]=False
            admissible[:,[0,-1]]=False
        centers=np.argwhere(admissible & (np.any((grid==0)|(grid==SIZE-1),axis=0) if edge else True))
        for _ in range(attempts):
            if not len(centers):
                break
            cy,cx=centers[rng.integers(len(centers))]
            angle=rng.uniform(0,np.pi)
            dx,dy=grid[1]-cx,grid[0]-cy
            u,v=dx*np.cos(angle)+dy*np.sin(angle),dy*np.cos(angle)-dx*np.sin(angle)
            ratio=np.clip(rng.uniform(1.05,1.7)*dispersion,1,2.4)
            distance=u*u/ratio+v*v*ratio
            # A finite radius rejects attempts requiring nonlocal tail pixels.
            candidates=np.flatnonzero((admissible & (distance<=4*area/np.pi)).ravel())
            if len(candidates)<area:
                continue
            chosen=candidates[np.argsort(distance.ravel()[candidates],kind='stable')[:area]]
            mask=np.zeros_like(fiber)
            mask.flat[chosen]=True
            if ndi.label(mask)[1]==1:
                output|=mask
                break
        else:
            raise RuntimeError('FIXED_FIBER_RANKED_COMPONENT_INFEASIBLE')
        if not len(centers):
            raise RuntimeError('FIXED_FIBER_NO_ADMISSIBLE_CENTER')
    if output.sum()!=void_count or np.any(output&fiber):
        raise ValueError('Fixed-fiber intervention violated exact counts or fiber identity')
    return output


def fiber_delta(a,b):
    def centers(fiber):
        ids,n=ndi.label(fiber)
        return np.asarray(ndi.center_of_mass(fiber,ids,np.arange(1,n+1)))
    x,y=centers(a==1),centers(b==1)
    displacement=0.5*(cKDTree(x).query(y)[0].mean()+cKDTree(y).query(x)[0].mean())
    return {'fiber_hamming':float(np.mean((a==1)!=(b==1))),
            'mean_symmetric_nearest_center_distance_px':float(displacement),
            'void_hamming':float(np.mean((a==2)!=(b==2)))}


def attempt(produce):
    try:
        return produce(),None
    except (RuntimeError,ValueError) as exc:
        return None,str(exc)


def run():
    from hashlib import sha256
    cfg=read(PLAN)
    fields=read(COHORT)['sampled_fields']
    archived=read(RUN/'protocol/HISTORICAL_NATIVE_COHORT.json')['observations']
    historic={(r['field'],r['arm']):r for r in archived if r['seed']==11000}
    source=ROOT/'experiments/pipeline_v0.7.9/run_001/mechanism_ablations/ABLATION_OUTCOMES.json'
    options={(r['field'],r['method']):r['parameters'] for r in read(source)['observations'] if r['seed']==11000}
    fixed_stage='fixed_fiber_counterfactuals'
    rng_stage='rng_stream_controls'
    for stage in (fixed_stage,rng_stage,'multiseed_mechanism'):
        if (RUN/stage/'GEOMETRY.json').exists():
            raise FileExistsError(stage)
    fixed_rows,stream_rows,fresh_rows,contrasts=[],[],[],[]
    for field in cfg['counterfactual']['fields']:
        ref=reference_labels(fields[field])
        target=visible(ref)
        neutral=options[field,'ORIGINAL']
        active=options[field,'RANKED_VOID']
        for seed in cfg['mechanism']['fresh_geometry_seeds']:
            for arm,opts in (('ORIGINAL',neutral),('RANKED_VOID',active)):
                array,error=attempt(lambda:generate(seed,opts))
                fresh_rows.append(save('multiseed_mechanism',field,'FRESH_'+arm,seed,array,ref,error))
        for seed in cfg['counterfactual']['seeds']:
            ordinary=[]
            separated=[]
            for arm,opts,flag in (('ORIGINAL',neutral,False),('RANKED_VOID',active,True)):
                ar,err=attempt(lambda:generate(seed,opts))
                ordinary.append(ar)
                stream_rows.append(save(rng_stage,field,'OVERALL_'+arm,seed,ar,ref,err))
                ar,err=attempt(lambda:independent(seed,neutral,target,flag))
                separated.append(ar)
                stream_rows.append(save(rng_stage,field,'INDEPENDENT_'+arm,seed,ar,ref,err))
            for name,pair in (('OVERALL',ordinary),('INDEPENDENT',separated)):
                contrasts.append({'field':field,'seed':seed,'method':name}
                    | (fiber_delta(*pair) if all(x is not None for x in pair) else {}))
            fixed=ordinary[0]
            if fixed is None:
                for name in ('FIXED_NEUTRAL','FIXED_RANKED'):
                    fixed_rows.append(save(fixed_stage,field,name,seed,None,ref,'NEUTRAL_FIBER_ANCHOR_FAILED'))
                continue
            fiber=fixed==1
            rng=np.random.default_rng(np.random.SeedSequence(seed).spawn(3)[2])
            ranked,error=attempt(lambda:constrained_ranked(rng,fiber,neutral['phase_counts']['2'],
                target['void.count4'],target['void.diameter_mean_px'] or 0,neutral['void_dispersion'],
                cfg['counterfactual']['trials_per_void_arm']))
            active_fixed=None
            if ranked is not None:
                active_fixed=fiber.astype(np.uint8)
                active_fixed[ranked]=2
                assert np.array_equal(fiber,active_fixed==1)
            anchor=sha256(fiber.tobytes()).hexdigest()
            fixed_rows.extend([
                save(fixed_stage,field,'FIXED_NEUTRAL',seed,fixed,ref) | {'fiber_sha256':anchor},
                save(fixed_stage,field,'FIXED_RANKED',seed,active_fixed,ref,error) | {'fiber_sha256':anchor}])
            contrasts.append({'field':field,'seed':seed,'method':'FIXED'}
                | (fiber_delta(fixed,active_fixed) if active_fixed is not None else {}))
    base={'registration_sha256':sha(PLAN),'source_sha256':sha(__file__),'archived_parameters_sha256':sha(source)}
    for stage,rows in ((fixed_stage,fixed_rows),(rng_stage,stream_rows),('multiseed_mechanism',fresh_rows)):
        write(RUN/stage/'GEOMETRY.json',base|{'observations':rows})
        csv_write(RUN/stage/'GEOMETRY.csv',rows)
    write(RUN/rng_stage/'PIXEL_CONTRASTS.json',{'observations':contrasts})
    write(RUN/fixed_stage/'NATIVE_COHORT.json',base|{'observations':[
        r for r in fixed_rows if r['seed'] in cfg['counterfactual']['native_seeds']]})
    print('Counterfactual slots:',len(fixed_rows),'eligible:',sum(r['eligible'] for r in fixed_rows),flush=True)


if __name__=='__main__':
    run()
