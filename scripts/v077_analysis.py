"""Freeze order, native held-out evaluation, and conversation-level F1 inference."""
import argparse
from collections import Counter
from statistics import mean,median,stdev

import numpy as np

from scripts.v070_protocol import REPO,read,sha,write
from scripts.v077_mechanics import BASE,CATALOG,FINAL,PROTOCOL,ROUTE,solve_case
from scripts.v077_protocol import RUN,SEEDS,now
from scripts.v077_targets import TARGETS,cohort,scores
from scripts.v077_trials import ASSIGN,CONV,ROOT,TRANSCRIPT,verify

HOLD=RUN/'heldout_evaluation/RESULTS.json'
CONFIRM=RUN/'mesh_sensitivity/BALANCED_OUTCOME_CONFIRMATION.json'
ANALYSIS=RUN/'statistical_analysis/MEASURED_RESULTS.json'
CONFIRM_RULE={'max_unique_configurations':4,'max_H1_configurations':3,
              'seed_index':0,'ensures':'Stable first valid final choice within every method-task stratum. For more than four candidate IDs, greedily cover the most unrepresented strata, stable ID ties.',
              'H1_rule':'First three distinct configuration IDs in the selected order; confirm with the same held-out source and both axes.'}


def seal():
    reg=verify()
    final=read(FINAL)
    if any(sha(REPO/p)!=h for p,h in final['decision_files'].items()):
        raise ValueError('Sealed decision provenance changed')
    return reg,final


def trajectories(reg,frozen):
    assigned=read(ASSIGN)['arms']
    result=[]
    for trial,decisions in frozen['llm_designs'].items():
        receipts=[read(TRANSCRIPT/trial/f'TURN_{turn}.json') for turn in range(1,6)]
        same_id=len({p['observed_url'] for p in receipts})==1
        exact_model=len(set((p['visible_model'],p['visible_effort']) for p in receipts))==1
        strict=same_id and exact_model and all(not p.get('deviation') for p in receipts)
        row={'trial_id':trial,'task':reg['trial_task'][trial],'method':assigned[trial],'decisions':decisions,
             'strict':strict,'queries':[read(ROOT/trial/f'PRIVATE_QUERY_{i}.json') for i in (1,2,3,4)],
             'response_status':[read(ROOT/trial/f'DECISION_{i}.json')['status'] for i in range(1,6)]}
        result.append(row)
    for row in read(CONV)['trajectory_records']:
        result.append({**row,'strict':True})
    return result


def confirmation_selection(trials):
    strata={}
    for task in sorted({r['task'] for r in trials}):
        for method in ('IF','NF','random','model_based','physics'):
            valid=[r for r in trials if r['task']==task and r['method']==method and r['decisions'][-1] is not None]
            if valid:
                first=min(valid,key=lambda r:r['trial_id'])
                strata[f'{task}/{method}']={'trial':first['trial_id'],'configuration':first['decisions'][-1]}
    uncovered=set(strata)
    selected=[]
    while uncovered and len(selected)<CONFIRM_RULE['max_unique_configurations']:
        occurrences=Counter(strata[k]['configuration'] for k in uncovered)
        winner=min(occurrences,key=lambda n:(-occurrences[n],n))
        selected.append(winner)
        uncovered={k for k in uncovered if strata[k]['configuration']!=winner}
    return {'selected':selected,'strata':strata,'deferred_strata':sorted(uncovered),
            'basis':CONFIRM_RULE,'maximum_source_solves':len(selected)*2+min(len(selected),3)*2}


def evaluate_heldout():
    reg,frozen=seal()
    if HOLD.exists():
        raise FileExistsError('Held-out results already frozen')
    rows=trajectories(reg,frozen)
    required={cfg for row in rows for cfg in (row['decisions'][0],row['decisions'][-1]) if cfg is not None}
    secondary={cfg for row in rows for cfg in row['decisions'][1:-1] if cfg is not None}-required
    remaining=set(read(CATALOG)['entries'])-required-secondary
    planned=[sorted(required),sorted(secondary),sorted(remaining)]
    prescription=confirmation_selection(rows)
    out=HOLD.with_name('IN_PROGRESS.json')
    held=read(out) if out.exists() else {}
    limits=read(PROTOCOL)['resource_limits']
    deferred=[]
    for i,group in enumerate(planned):
        for cfg in group:
            if cfg in held:continue
            if i>0:
                receipts=list(BASE.glob('*/process_receipt.json'))
                projected=4*len(SEEDS['heldout'])+2*prescription['maximum_source_solves']
                elapsed=sum(read(p)['runtime_seconds'] for p in receipts)
                if len(receipts)+projected>limits['maximum_native_jobs'] or elapsed+100*projected>limits['native_campaign_seconds']:
                    deferred.append(cfg)
                    continue
            held[cfg]=cohort(cfg,'heldout')
            write(out,held)
    if any(any(x is None for x in row['decisions']) for row in rows):
        held['INVALID']=cohort(None,'heldout')
    write(HOLD,{'experiment_seal_sha256':sha(FINAL),'required_first':planned[0],'secondary_second':planned[1],
         'unselected_optional':planned[2],'deferred_budget':deferred,'catalog_complete':not deferred,
         'confirmation_plan':prescription,'recorded_utc':now(),'measurements':held})
    if out.exists():out.unlink()


def balanced():
    seal()
    if CONFIRM.exists():
        raise FileExistsError('Confirmation already retained')
    held=read(HOLD)
    plan=held['confirmation_plan']
    seed=SEEDS['heldout'][plan['basis']['seed_index']]
    through={}
    for i,cfg in enumerate(plan['selected']):
        case=next(r for r in held['measurements'][cfg]['trials'] if r['seed']==seed)
        if not case['geometry'] or case['geometry']['status']!='ELIGIBLE':
            through[cfg]={'status':'STRUCTURALLY_INELIGIBLE'}
            continue
        source=REPO/case['geometry']['source_array_path']
        record={}
        for level in ([1,2] if i<plan['basis']['max_H1_configurations'] else [2]):
            record[str(level)]={axis:solve_case(cfg,seed,'heldout',axis,level,'full',source)[0] for axis in ('Y','X')}
        through[cfg]=record
    write(CONFIRM,{'recorded_utc':now(),'seed':seed,'selection':plan,'observations':through})


def score_for(held,cfg,seeds,task,targets,cap,weights,stress_q=None):
    key=cfg or 'INVALID'
    if key not in held:return None
    values=[r for r in held[key]['trials'] if r['seed'] in seeds]
    assert len(values)==len(seeds)
    return scores({'trials':values},task,targets,cap,weights,stress_q)


def exact_test(rows,weights):
    grouped={name:[r['effect'] for r in rows if r['task']==name] for name in weights}
    if not grouped or not all(grouped.values()):
        return {'estimate':None,'p':None,'eligible_pairs':sum(map(len,grouped.values()))}
    values=[weights[t]*x/len(grouped[t]) for t in sorted(weights) for x in grouped[t]]
    observed=sum(values)
    possible=np.array([0.])
    for n in values:
        possible=np.concatenate((possible+n,possible-n))
    return {'estimate':observed,'p':float(np.mean(abs(possible)>=abs(observed)-1e-12)),
            'eligible_pairs':len(values),'assignments_considered':len(possible),
            'null':'Sharp null of zero IF treatment effects given the registered matched assignment'}


def nondominated(points):
    names=sorted(points)
    return [name for name in names if not any(all(a<=b for a,b in zip(points[other],points[name])) and
                   any(a<b for a,b in zip(points[other],points[name])) for other in names if other!=name)]


def compare(rows,pairs,held,targets,seeds,cap=.1,weight=None,strict=False,stress_q=None):
    tasks=sorted(targets['objectives'])
    by_trial={}
    table={}
    for task in tasks:
        table[task]={}
        for name in held:
            if name=='INVALID':continue
            table[task][name]=score_for(held,name,seeds,task,targets,cap,weight,stress_q)
    for row in rows:
        task=row['task']
        values=[score_for(held,cfg,seeds,task,targets,cap,weight,stress_q) for cfg in row['decisions']]
        if values[0] is None or values[-1] is None:
            raise ValueError('Required held-out configuration outcome missing')
        loss=[record['mean_loss'] if record is not None else None for record in values]
        best=min(v['mean_loss'] for v in table[task].values())
        q=[scores(source,task,targets,cap,weight,stress_q)['mean_loss'] for source in row['queries']]
        item={k:v for k,v in row.items() if k!='queries'}|{'heldout_decision_losses':loss,
             'development_query_losses':q,'development_cache_hits':sum(r['direction_cache_hits'] for r in row['queries']),
             'initial_metrics':values[0],'final_metrics':values[-1],'improvement':loss[0]-loss[-1],
             'catalog_regret':loss[-1]-best,
             'repeat_flags':[cfg is not None and cfg in row['decisions'][:i] for i,cfg in enumerate(row['decisions'][:4])],
             'final_previously_queried':row['decisions'][-1] is not None and row['decisions'][-1] in row['decisions'][:4],
             'development_incumbent_improvement':q[0]-min(q),
             'accepted_only_improvement':values[0]['mean_accepted_uncapped_loss']-values[-1]['mean_accepted_uncapped_loss']
                if all(values[i]['mean_accepted_uncapped_loss'] is not None for i in (0,-1)) else None}
        by_trial[(row['trial_id'],row['method'])]=item
    comparisons=[]
    for pair in pairs:
        informative=by_trial[(pair['IF'],'IF')]
        control=by_trial[(pair['NF'],'NF')]
        if strict and not (informative['strict'] and control['strict']):continue
        comparisons.append({**pair,'effect':informative['improvement']-control['improvement'],
            'IF_improvement':informative['improvement'],'NF_improvement':control['improvement'],
            'final_IF_advantage':control['heldout_decision_losses'][-1]-informative['heldout_decision_losses'][-1]})
    per_task={}
    methods={}
    for task in tasks:
        e=[r for r in comparisons if r['task']==task]
        vals=[r['effect'] for r in e]
        per_task[task]=exact_test(e,{task:1.})|{'median':median(vals) if vals else None,'SD':stdev(vals) if len(vals)>1 else None,
            'IF_favor':sum(x>1e-12 for x in vals),'NF_favor':sum(x<-1e-12 for x in vals),'ties':sum(abs(x)<=1e-12 for x in vals)}
        methods[task]={}
        for method in ('IF','NF','random','model_based','physics'):
            trials=[r for r in by_trial.values() if r['task']==task and r['method']==method]
            if not trials:continue
            methods[task][method]={'trajectories':len(trials),'distinct_final_configurations':len({r['decisions'][-1] for r in trials}),
                    'mean_final_loss':mean(r['heldout_decision_losses'][-1] for r in trials),
                    'mean_improvement':mean(r['improvement'] for r in trials),
                    'mean_hit1':mean(r['final_metrics']['hits_1']/r['final_metrics']['attempted'] for r in trials),
                    'mean_hit2':mean(r['final_metrics']['hits_2']/r['final_metrics']['attempted'] for r in trials),
                    'mean_regret':mean(r['catalog_regret'] for r in trials)}
    return {'trajectory_rows':list(by_trial.values()),'matched_pairs':comparisons,'task_effects':per_task,'methods':methods,
            'overall':exact_test(comparisons,{t:1/len(tasks) for t in tasks}),
            'complexity_contrast':exact_test(comparisons,{'T1':-1.,'T2':.5,'T3':.5}) if tasks==['T1','T2','T3'] else None,
            'catalog_scores':table,'n_seeds':len(seeds),'cap':cap,'weight':weight,'stress_quantile':stress_q,
            'strict_only':strict}


def analyze():
    reg,frozen=seal()
    records=read(HOLD)
    if records['experiment_seal_sha256']!=sha(FINAL):
        raise ValueError('Held-out records differ from the locked optimizer decisions')
    targets=read(TARGETS)
    pair_rows=read(ASSIGN)['pairs']
    trials=trajectories(reg,frozen)
    held=records['measurements']
    seeds=SEEDS['heldout']
    def run(sub=seeds,**kwargs):return compare(trials,pair_rows,held,targets,sub,**kwargs)
    primary=run()
    def endpoints(record):
        return {k:record[k] for k in ('overall','task_effects','complexity_contrast','methods')}
    tasks=sorted(targets['objectives'])
    contrast_weights={'T1':-1.,'T2':.5,'T3':.5}
    accepted_only={}
    for t in tasks:
        accepted_only[t]={}
        for method in primary['methods'][t]:
            group=[r for r in primary['trajectory_rows'] if r['task']==t and r['method']==method]
            accuracy=[r['final_metrics']['mean_accepted_uncapped_loss'] for r in group]
            values=[v for v in accuracy if v is not None]
            accepted_only[t][method]={'mean_across_trajectories':mean(values) if values else None,
                'trajectories_with_accepted_attempt':len(values),'registered_trajectories':len(group),
                'accepted_attempts':sum(r['final_metrics']['accepted'] for r in group),
                'total_attempts':sum(r['final_metrics']['attempted'] for r in group)}
    pair_omission={}
    for pair in pair_rows:
        remains=[r for r in primary['matched_pairs'] if r['pair_id']!=pair['pair_id']]
        pair_omission[pair['pair_id']]={'overall':exact_test(remains,{t:1/len(tasks) for t in tasks}),
            'omitted_task_effect':exact_test(remains,{pair['task']:1.}),
            'complexity_contrast':exact_test(remains,contrast_weights) if tasks==['T1','T2','T3'] else None}
    alternatives={k:endpoints(run(**kwargs)) for k,kwargs in (
        ('cap_5',{'cap':.05}),('cap_20',{'cap':.20}),('weights_25_75',{'weight':[.25,.75]}),
        ('weights_75_25',{'weight':[.75,.25]}),('strict',{'strict':True}))}
    sensitivity={'initial_registered_alternatives':alternatives,'accepted_only':accepted_only,
                 'stress_quantile':{str(v):endpoints(run(stress_q=v)) for v in (90,99)} if 'T3' in tasks else None,
                 'seed_omission':{str(s):endpoints(run(sub=[v for v in seeds if v!=s])) for s in seeds},
                 'pair_omission':pair_omission}
    points={}
    for cfg,d in held.items():
        r=[a for a in d['trials'] if a['complete']]
        if cfg=='INVALID' or not r:continue
        p=[mean(abs(v['E_y_MPa']-targets['T_y_MPa'])/targets['T_y_MPa'] for v in r)]
        if 'T2' in targets['objectives']:
            tx=targets['objectives']['T2']['T_x_MPa']
            p.append(mean(abs(v['E_x_MPa']-tx)/tx for v in r))
        if 'T3' in targets['objectives']:
            p.append(mean(v['S_y'] for v in r))
        points[cfg]=p
    write(ANALYSIS,{'recorded_utc':now(),'source_sha256':sha(HOLD),'primary':primary,'sensitivity':sensitivity,
         'empirical_pareto':{'coordinates':points,'nondominated':nondominated(points),'catalog_complete':records['catalog_complete']},
         'replication':'A conversation is an independent assignment unit. Mechanical geometries and exact outcomes are shared by configuration.'})


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('evaluate_heldout','balanced','analyze'))
    globals()[cli.parse_args().stage]()
