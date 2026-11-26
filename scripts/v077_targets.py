"""Prospective target selection and authenticated native F1 cohort scoring."""
import argparse
from collections import Counter
from statistics import mean, stdev

import numpy as np
from scipy.stats import spearmanr

from scripts.v070_protocol import read,sha,write
from scripts.v077_catalog import realize
from scripts.v077_mechanics import CATALOG, FINAL, PROTOCOL, ROUTE, solve_case
from scripts.v077_protocol import DOC,REPO,RUN,SEEDS,now

RULES=RUN/'target_registration/TARGET_SELECTION_RULES_FROZEN.json'
TARGETS=RUN/'target_registration/TASKS_FROZEN.json'
TARGET_OBS=RUN/'target_calibration/PRIVATE_MEASUREMENTS.json'
CANDIDATE_RULES={'vertical_percentile':.35,'vertical_competitive_margin_absolute':.015,
                 'rank_condition_max_abs_spearman':.95,'min_visible_directional_reorders':2,
                 'stress_quantile_of_competitive_means':.50,
                 'task_2_primary_weights':[.5,.5],'task_3_primary_weights':[.5,.5],
                 'sensitivity_weights':[[.25,.75],[.75,.25]],
                 'caps':[.05,.10,.20],'target_bands':[.01,.02]}


def register():
    if RULES.exists() or TARGET_OBS.exists() or TARGETS.exists():
        raise FileExistsError('F1 target rules already frozen or target data already opened')
    from scripts.v077_optimizers import POLICY as methods
    if not PROTOCOL.exists() or not methods.exists():
        raise ValueError('Freeze the mechanics and physics control first')
    write(RULES,{'registered_utc':now(),'functions_sha256':sha(__file__),'mechanical_protocol_sha256':sha(PROTOCOL),
          'methods_sha256':sha(methods),'catalog_sha256':sha(CATALOG),'rules':CANDIDATE_RULES,
          'cohort_use':'Evaluator-only H2 X/Y target-calibration realizations for every admitted configuration on all three target seeds',
          'vertical_rule':'Round the 35th percentile of qualified catalog mean Ey to integer MPa. Retain if some but not all individual calibration realizations hit the two-percent band.',
          'competitive_rule':'Accepted configuration mean losses within 1.5 percentage points of the best scalar loss, including at least the two lowest-loss accepted designs when available.',
          'horizontal_rule':'Among competitive configurations, consider rounded mean Ex targets with at least one joint hit and at least two rank changes relative to scalar matching. Prefer the largest rank change, then lowest best joint loss, then least deviation from catalog median Ex, then configuration ID. Require Ex/Ey spread larger than the observed paired H2/H3 ratio shift and |Spearman(Ex,Ey)| < 0.95 across accepted designs.',
          'stress_rule':'Use the median matrix stress-ratio mean among vertical-competitive configurations. Require a qualified stress quantile, both retained and excluded competitive means, observed competing stress spread larger than the qualification H2/H3 shift, and a configuration with an actual joint hit.',
          'source_freeze':'Do not tune weights or targets after model responses. Keep private calibration values out of prompts.'})


def geometric_failure(cfg,seed,geometry):
    return {'configuration_id':cfg, 'seed':seed, 'geometry':geometry,
            'E_y_MPa':None,'E_x_MPa':None,'S_y':None,'S_y_diagnostics':{},
            'complete':False,'run_keys':{},'direction_cache_hits':0,'status':'STRUCTURE_REJECTED'}


def cohort(cfg,partition,*,seed_list=None):
    if partition not in ('target','development','heldout'):
        raise ValueError('Unknown cohort')
    if partition=='heldout' and not FINAL.is_file():
        raise ValueError('Held-out decisions are sealed')
    seeds=SEEDS[partition] if seed_list is None else seed_list
    if not seeds or not set(seeds)<=set(SEEDS[partition]):
        raise ValueError('Unexpected cohort seeds')
    route=read(ROUTE)
    if not route['route']:
        raise ValueError('No qualified F1 primary route')
    q=(route['primary_stress_quantile_if_qualified'] or 95)
    catalog=read(CATALOG)['entries']
    rows=[]
    for seed in seeds:
        if cfg is None:
            empty=geometric_failure(None,seed,None)
            rows.append({**empty,'status':'INVALID_DESIGN_DECISION'})
            continue
        config=catalog[cfg]['parameters']
        data=realize(cfg,config,seed,RUN/f'{partition}_mechanics/geometry'/cfg)
        if data['status']!='ELIGIBLE':
            rows.append(geometric_failure(cfg,seed,data))
            continue
        array=REPO/data['source_array_path']
        if sha(array)!=data['array_sha256']:
            raise ValueError('Generated F1 geometry hash changed')
        native={axis:solve_case(cfg,seed,partition,axis,2,route['route'],array) for axis in ('Y','X')}
        x,y=(native[axis][0] for axis in ('X','Y'))
        complete=x['accepted'] and y['accepted']
        rows.append({'configuration_id':cfg,'seed':seed,'geometry':data,'complete':complete,
             'status':'ACCEPTED' if complete else 'MECHANICAL_INCOMPLETE',
             'E_y_MPa':y['E_MPa'] if y['accepted'] else None,'E_x_MPa':x['E_MPa'] if x['accepted'] else None,
             'S_y':y['matrix_stress_ratio'][str(q)] if y['accepted'] else None,
             'S_y_diagnostics':y['matrix_stress_ratio'] if y['accepted'] else {},
             'run_keys':{axis:record['mechanical_key'] for axis,(record,_) in native.items()},
             'direction_cache_hits':sum(flag for _,flag in native.values())})
    return {'configuration_id':cfg,'partition':partition,'route':route['route'],'stress_quantile':q,
            'trials':rows,'exact_count':sum((r['geometry'] or {}).get('observation',{}).get('phase_counts')==read(RUN/'f1_reference/AUTHENTICATION.json')['phase_counts'] for r in rows),
            'disposition':dict(Counter(r['status'] for r in rows)),
            'direction_cache_hits':sum(r['direction_cache_hits'] for r in rows)}


def scores(measurements,task,targets,cap=.10,weights=None,stress_quantile=None):
    objective=targets['objectives'][task]
    weight=weights or objective['weights']
    ty=targets['T_y_MPa']
    tx=objective.get('T_x_MPa')
    limit=objective.get('S_limit')
    rows=[]
    for v in measurements['trials']:
        if not v['complete']:
            rows.append({'seed':v['seed'],'scored':False,'loss':cap,'raw':None,'ey':None,'ex':None,'stress':None,'violation':None,'hit_1':False,'hit_2':False})
            continue
        dy=(v['E_y_MPa']-ty)/ty
        dx=(v['E_x_MPa']-tx)/tx if task=='T2' else None
        s=v['S_y_diagnostics'][str(stress_quantile)] if stress_quantile else v['S_y']
        violation=max(0.,s/limit-1) if task=='T3' else None
        raw=abs(dy) if task=='T1' else weight[0]*abs(dy)+weight[1]*(abs(dx) if task=='T2' else violation)
        def hit(band):
            return abs(dy)<=band+1e-12 and (dx is None or abs(dx)<=band+1e-12) and (violation is None or violation<=1e-12)
        rows.append({'seed':v['seed'],'scored':True,'loss':min(raw,cap),'raw':raw,'ey':dy,'ex':dx,'stress':s if task=='T3' else None,
                     'violation':violation,'hit_1':hit(.01),'hit_2':hit(.02)})
    successes=[r for r in rows if r['scored']]
    return {'attempted':len(rows),'accepted':len(successes),'mean_loss':mean(r['loss'] for r in rows),
            'mean_accepted_uncapped_loss':mean(r['raw'] for r in successes) if successes else None,
            'hits_1':sum(r['hit_1'] for r in rows),'hits_2':sum(r['hit_2'] for r in rows),'attempts':rows}


def property_means(measurement):
    valid=[r for r in measurement['trials'] if r['complete']]
    return {k:mean(v[k] for v in valid) for k in ('E_y_MPa','E_x_MPa','S_y')} if len(valid)==len(measurement['trials']) else None


def choose_tasks(evidence,route,qualification):
    means={cfg:prop for cfg,data in evidence.items() if (prop:=property_means(data))}
    if len(means)<3:
        raise ValueError('Too few complete target-calibration configurations')
    ty=int(round(np.quantile([a['E_y_MPa'] for a in means.values()],CANDIDATE_RULES['vertical_percentile'])))
    event={'T_y_MPa':ty,'objectives':{'T1':{'weights':[1.]}}}
    loss={cfg:scores(evidence[cfg],'T1',event) for cfg in means}
    order=sorted(loss,key=lambda cfg:(loss[cfg]['mean_loss'],cfg))
    base=loss[order[0]]['mean_loss']
    priority=[cfg for cfg in order if loss[cfg]['mean_loss']<=base+CANDIDATE_RULES['vertical_competitive_margin_absolute']]
    priority=list(dict.fromkeys(priority+order[:2]))
    task1_hits=sum(x['hits_2'] for x in loss.values())
    task1_ok=0<task1_hits<sum(x['attempted'] for x in loss.values())
    qualifies={'T1':{'qualified':task1_ok,'calibration_hits_2':task1_hits,'best_loss':base}}
    q_values={}
    for name in {k.split('_')[0] for k in qualification if k.endswith('_3_full')}:
        slots=[qualification.get(f'{name}_{axis}_{mesh}_full') for mesh in (2,3) for axis in ('X','Y')]
        if all(s and s['accepted'] for s in slots):
            a,b,c,d=slots
            q_values[name]=abs(a['E_MPa']/b['E_MPa']-c['E_MPa']/d['E_MPa'])
    ratios=[p['E_x_MPa']/p['E_y_MPa'] for p in means.values()]
    rank_corr=float(spearmanr([a['E_x_MPa'] for a in means.values()],[a['E_y_MPa'] for a in means.values()]).statistic)
    solutions=[]
    tx_middle=float(np.median([x['E_x_MPa'] for x in means.values()]))
    for seed_cfg in priority:
        tx=int(round(means[seed_cfg]['E_x_MPa']))
        spec={'weights':CANDIDATE_RULES['task_2_primary_weights'],'T_x_MPa':tx}
        state={**event,'objectives':{**event['objectives'],'T2':spec}}
        joint={cfg:scores(evidence[cfg],'T2',state) for cfg in means}
        alternative=sorted(joint,key=lambda cfg:(joint[cfg]['mean_loss'],cfg))
        rank_changes=sum(i!=j for i,j in zip(order,alternative))
        hit=sum(x['hits_2'] for x in joint.values())
        if hit and rank_changes>=CANDIDATE_RULES['min_visible_directional_reorders']:
            solutions.append((-rank_changes,joint[alternative[0]]['mean_loss'],abs(tx-tx_middle),seed_cfg,spec,hit))
    xspan=max(ratios)-min(ratios)
    shift=max(q_values.values()) if q_values else None
    # If H3 is unavailable, record H2/H1 ratio resolution and keep H2 findings explicitly conditional.
    if shift is None:
        shifts=[]
        for name in {k.split('_')[0] for k in qualification if k.endswith('_1_full')}:
            r=[qualification.get(f'{name}_{a}_{m}_full') for m in (1,2) for a in ('X','Y')]
            if all(v and v['accepted'] for v in r):
                shifts.append(abs(r[0]['E_MPa']/r[1]['E_MPa']-r[2]['E_MPa']/r[3]['E_MPa']))
        shift=max(shifts) if shifts else None
    ok2=bool(solutions and shift is not None and xspan>shift and np.isfinite(rank_corr) and abs(rank_corr)<CANDIDATE_RULES['rank_condition_max_abs_spearman'])
    qualifies['T2']={'qualified':ok2,'correlation':rank_corr if np.isfinite(rank_corr) else None,
                     'catalog_directional_ratio_spread':xspan,'observed_mesh_ratio_difference':shift,
                     'calibration_candidate_targets':len(solutions)}
    if ok2:
        best=min(solutions)
        event['objectives']['T2']=best[4]
        qualifies['T2']['joint_calibration_hits']=best[5]
    q=route['primary_stress_quantile_if_qualified']
    v=[means[cfg]['S_y'] for cfg in priority]
    slimit=float(np.quantile(v,CANDIDATE_RULES['stress_quantile_of_competitive_means']))
    spread=(max(v)-min(v))/slimit
    numeric=max((t['stress_relative_differences'][str(q)] for t in route['H2_vs_H3_matrix_stress']),default=None) if q else None
    stress_ok=bool(q and numeric is not None and spread>numeric and min(v)<slimit<max(v))
    if stress_ok:
        option={'weights':CANDIDATE_RULES['task_3_primary_weights'],'S_limit':slimit,'quantile':q}
        state={**event,'objectives':{**event['objectives'],'T3':option}}
        hit=sum(scores(evidence[cfg],'T3',state)['hits_2'] for cfg in means)
        stress_ok=hit>0
        if stress_ok:
            event['objectives']['T3']=option
    qualifies['T3']={'qualified':stress_ok,'stress_quantile':q,'competitive_relative_stress_spread':spread,
                    'paired_refinement_relative_stress_difference':numeric,'prospective_candidate_limit':slimit}
    event.update(qualification=qualifies,vertical_competitive=priority,mean_response=means)
    if not task1_ok:
        del event['objectives']['T1']
    return event


def calibrate():
    if TARGETS.exists():
        raise FileExistsError('Tasks are frozen')
    rules=read(RULES)
    if rules['functions_sha256']!=sha(__file__) or rules['catalog_sha256']!=sha(CATALOG):
        raise ValueError('Target selection code or catalog changed')
    evidence=read(TARGET_OBS) if TARGET_OBS.exists() else {}
    for name in read(CATALOG)['entries']:
        if name not in evidence:
            evidence[name]=cohort(name,'target')
            write(TARGET_OBS,evidence)
    native=read(RUN/'mechanical_qualification/OBSERVED.json')['results']
    proposals=choose_tasks(evidence,read(ROUTE),native)
    private=RUN/'target_registration/PRIVATE_SELECTION_DIAGNOSTICS.json'
    write(private,proposals)
    summary={k:proposals[k] for k in ('T_y_MPa','objectives','qualification')}
    write(TARGETS,{**summary,'frozen_utc':now(),'scoring_caps':CANDIDATE_RULES['caps'],
                   'bands':CANDIDATE_RULES['target_bands'],'selection_rules_sha256':sha(RULES),
                   'private_observations_sha256':sha(TARGET_OBS),'private_decision_sha256':sha(private)})
    print('F1 TASKS FROZEN',summary,flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('register','calibrate'))
    globals()[cli.parse_args().stage]()
