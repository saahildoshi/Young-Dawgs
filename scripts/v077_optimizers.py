"""Prospective four-query random, numerical and physics controls for F1."""
import argparse
import hashlib
import math
from statistics import mean

import numpy as np

from scripts.v070_protocol import read,sha,write
from scripts.v077_mechanics import CATALOG
from scripts.v077_protocol import RUN,now

POLICY=RUN/'conventional_optimizers/METHODS_FROZEN.json'
METHODS=('random','model_based','physics')
FEATURE_ORDER=('fiber_size_spread','void_dispersion','fiber_void_association')
GP={'length_scale':.75,'signal_sd':.035,'nugget_sd':.0025,'prior_mean':.05,
    'exploration_sequence':[.90,.65,.40],'tie_decimal_places':12}
RS_SEED=77023
ORIENT={'parent':(0.,0.),'dispersed':(-.75,0.),'clustered':(.75,0.),
        'horizontal':(.38,-.70),'vertical':(.38,.70)}


def register():
    if POLICY.exists() or (RUN/'target_calibration/PRIVATE_MEASUREMENTS.json').exists():
        raise FileExistsError('Physics and optimizer choices must precede target measurements')
    write(POLICY,{'frozen_utc':now(),'source_sha256':sha(__file__),'catalog_sha256':sha(CATALOG),
          'query_budget':4,'GP':GP,'random_root_seed':RS_SEED,'organization_features':ORIENT,
          'starts':'Each valid initial LLM selection for the same task; no synthetic LLM starts.',
          'random':'Register private trial-specific PCG64 stream; sample three distinct unqueried IDs, return lowest observed loss, stable ID ties.',
          'model_based':'Fixed squared-exponential kernel over normalized input controls; lower confidence bound on objective over unqueried IDs; final may be an independent prediction, with observed losses taking precedence at queried IDs.',
          'physics':'An interpretable geometry-only score predicts direction-dependent response relative to an allowed measured anchor. Apparent stiffness favors finite-lag directional fiber association, low packing heterogeneity and low pore concentration. The stress proxy increases with concentrated pores and near-void fiber area. Use fixed relative slopes, clamp only the physical prediction scale, and pick the closest queried parameter anchor. No fitted target-calibration responses.',
          'physics_slopes':{'E':.015,'stress':.030},'physics_note':'Heuristic signs express a limited modeling prior; no monotonic material claim.',
          'failure_policy':'Common capped scores from registered development cohorts; no extra queries.'})


def features(entries):
    return {name: np.array([
        (params['fiber_size_spread']-.75)/.55,
        (params['void_dispersion']-.68)/.76,
        (params['fiber_void_association']+.75)/1.5,
        *ORIENT[params['fiber_organization']],
    ]) for name,entry in entries.items() if (params:=entry['parameters'])}


def posterior(points,observations):
    if not 1<=len(observations)<=4 or any(k not in points for k in observations):
        raise ValueError('GP can only access up to four queried catalog IDs')
    names=sorted(points)
    x=np.array([points[n] for n in names])
    distance=np.sum((x[:,None,:]-x[None,:,:])**2,axis=2)
    kernel=GP['signal_sd']**2*np.exp(-distance/(2*GP['length_scale']**2))
    indices=[names.index(n) for n in observations]
    cross=kernel[:,indices]
    cov=kernel[np.ix_(indices,indices)]+GP['nugget_sd']**2*np.eye(len(indices))
    y=np.array([observations[n]['loss'] for n in observations])
    mu=GP['prior_mean']+cross@np.linalg.solve(cov,y-GP['prior_mean'])
    sd=np.sqrt(np.maximum(0,np.diag(kernel)-np.sum(cross*np.linalg.solve(cov,cross.T).T,axis=1)))
    return dict(zip(names,zip(mu,sd)))


def proxies(rows):
    out={}
    for name,entry in rows.items():
        d=entry['descriptor_means']
        xy=d['fiber.S2_x_minus_y_lag8']/.01
        fiber=(d['fiber.window_32px_fraction_sd']-.06)/.025
        void=(d['void.window_32px_fraction_sd']-.07)/.025
        near=d['fiber_void.fiber_pixels_within_2px_of_void_fraction']/.007
        dominant=(d['void.largest_component_fraction']-.6)/.20
        general=-.4*fiber-.35*void
        out[name]=(general-.55*xy,general+.55*xy,.45*void+.35*dominant+.20*near)
    return out


def predicted_physics(cfg,task,profiles,points,observed,targets):
    valid=[n for n,r in observed.items() if r.get('mean_properties')]
    if not valid:
        ey,ex,s=profiles[cfg]
        return abs(ey)+(.25*abs(ex) if task=='T2' else .25*max(0,s) if task=='T3' else 0)
    anchor=min(valid,key=lambda n:(float(np.linalg.norm(points[cfg]-points[n])),n))
    property_index=('E_y_MPa','E_x_MPa','S_y')
    slopes=np.asarray([.015,.015,.030])
    base=observed[anchor]['mean_properties']
    shift=np.clip((np.array(profiles[cfg])-profiles[anchor])*slopes,-.12,.12)
    adjusted={key:base[key]*(1+d) for key,d in zip(property_index,shift) if key in base}
    y=adjusted['E_y_MPa']
    ty=targets['T_y_MPa']
    objective=targets['objectives'][task]
    loss=abs(y-ty)/ty
    if task=='T2':
        tx=objective['T_x_MPa'];loss=.5*(loss+abs(adjusted['E_x_MPa']-tx)/tx)
    if task=='T3':
        loss=.5*(loss+max(0,adjusted['S_y']/objective['S_limit']-1))
    return min(.1,loss)


def run_trajectory(method,task,trial,start,query,entries,targets):
    if method not in METHODS or start not in entries or len(entries)<4:
        raise ValueError('Invalid registered start or optimizer')
    rng=np.random.Generator(np.random.PCG64(int.from_bytes(hashlib.sha256(f'{RS_SEED}:{task}:{trial}'.encode()).digest()[:8],'big')))
    points=features(entries)
    models=proxies(entries)
    evaluated={}
    choice=start
    for i in range(4):
        evaluated[choice]=query(choice)
        remaining=sorted(set(entries)-evaluated.keys())
        if i==3:
            break
        if method=='random':
            choice=remaining[int(rng.integers(len(remaining)))]
        elif method=='model_based':
            p=posterior(points,evaluated)
            choice=min(remaining,key=lambda n:(round(p[n][0]-GP['exploration_sequence'][i]*p[n][1],12),n))
        else:
            choice=min(remaining,key=lambda n:(round(predicted_physics(n,task,models,points,evaluated,targets),12),n))
    if method=='random':
        ranked={n:r['loss'] for n,r in evaluated.items()}
    elif method=='model_based':
        ranked={n:min(.10,max(0,float(v[0]))) for n,v in posterior(points,evaluated).items()}
    else:
        ranked={n:predicted_physics(n,task,models,points,evaluated,targets) for n in entries}
    ranked.update({n:r['loss'] for n,r in evaluated.items()})
    final=min(ranked,key=lambda n:(round(ranked[n],12),n))
    return {'method':method,'task':task,'trial_id':trial,'decisions':[ *evaluated,final],
            'logical_queries':4,'final_was_queried':final in evaluated}


if __name__=='__main__':
    register()
