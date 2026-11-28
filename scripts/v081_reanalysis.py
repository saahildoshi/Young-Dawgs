"""Read-only reconstruction of historical reviewer-requested aggregates."""
from collections import Counter, defaultdict
from itertools import product
import json
from statistics import mean, median, stdev

from scripts.v079_discovery import csv_write
from scripts.v080_recalculate import campaign, read, table, truth, write, catalog_trials, randomized_p3, pilot
from scripts.v081_native import RUN


def pvalue(values):
    absolute=abs(sum(values))
    universe=list(product((-1,1),repeat=len(values)))
    return sum(abs(sum(w*x for w,x in zip(weights,values,strict=True))) >= absolute-1e-12
               for weights in universe)/len(universe)


def describe(values):
    return {'pairs':len(values),'nonzero':sum(x!=0 for x in values),'ties':values.count(0),
            'mean_fraction':mean(values),'median_fraction':median(values),
            'sd_fraction':stdev(values) if len(values)>1 else None,
            'positive':sum(x>0 for x in values),'negative':sum(x<0 for x in values),
            'exact_weak_tail':pvalue(values),'reduced_exact_weak_tail':pvalue([x for x in values if x])}


def p3_failures():
    base=campaign(5)
    rows=table(base/'script_level_analysis/HELDOUT_ATTEMPTS.csv')
    pairs=read(base/'assignment/MATCHED_ASSIGNMENT_FROZEN.json')['pairs']
    sections=defaultdict(list)
    byslot={}
    for row in rows:
        mesh=int(row['mesh_level'])
        trial,stage,seed=row['trial_id'],int(row['revision']),int(row['seed'])
        error=(abs(float(row['apparent_modulus_MPa'])/1640-1) if truth(row['mechanical_accepted']) else None)
        byslot[mesh,trial,stage,seed]=error
        sections[mesh,row['arm'],stage].append((row,error))
    failures=[]
    for (mesh,arm,stage),items in sorted(sections.items()):
        complete=[v for _,v in items if v is not None]
        status=Counter(row['status'] for row,value in items if value is None)
        failures.append({'mesh':mesh,'arm':arm,'revision':stage,'total':len(items),'complete':len(complete),
            'failures':dict(status),'uncapped_complete_mean':mean(complete) if complete else None})
    decomposition=[]
    pair_rows=[]
    for mesh,scope,seeds in [(1,'main',range(7100,7106)),(1,'matched',range(7100,7103)),(2,'matched',range(7100,7103))]:
        mutually_complete=[]
        for pair in pairs:
            for seed in seeds:
                x,y,z,w=(byslot[mesh,pair[arm],revision,seed] for arm in ('IF','NF') for revision in (0,1))
                if None not in (x,y,z,w):
                    mutually_complete.append((x-y,z-w))
        for cap in (.05,.10,.20):
            contrast=[[],[],[]]
            for pair in pairs:
                def components(arm,stage):
                    errors=[byslot[mesh,pair[arm],stage,s] for s in seeds]
                    return (mean(v or 0 for v in errors),
                            -mean(max(0,v-cap) if v is not None else 0 for v in errors),
                            mean(cap if v is None else 0 for v in errors))
                a,b,c,d=(components(arm,stage) for arm in ('IF','NF') for stage in (0,1))
                effects=[x-y-z+w for x,y,z,w in zip(a,b,c,d,strict=True)]
                for target,change in zip(contrast,effects,strict=True):
                    target.append(change)
                pair_rows.append({'study':'v0.7.5','task':'1640 MPa','pair':pair['pair_id'],'mesh':mesh,
                    'scope':scope,'cap':cap,'IF_initial':sum(a),'IF_final':sum(b),'NF_initial':sum(c),'NF_final':sum(d),
                    'paired_improvement':sum(effects),'tie':sum(effects)==0,
                    'accepted_clipping_contribution':effects[1],'failure_contribution':effects[2]})
            means=list(map(mean,contrast))
            decomposition.append({'mesh':mesh,'scope':scope,'cap':cap,
                'accepted_error_component':means[0],'accepted_clipping_component':means[1],
                'missing_penalty_component':means[2],'total':sum(means),
                'paired_complete_seed_slots':len(mutually_complete),
                'paired_complete_IF_improvement':mean(a for a,b in mutually_complete),
                'paired_complete_NF_improvement':mean(b for a,b in mutually_complete)})
    return failures,decomposition,pair_rows


def catalog_pair_rows():
    output=[]
    for version in (6,7):
        base=campaign(version)
        if version==6:
            results=table(base/'analysis/TRAJECTORY_TABLE.csv')
            pairs=read(base/'assignment/MATCHED_ASSIGNMENT_FROZEN.json')['pairs']
            initial,final='heldout_initial_loss','heldout_final_loss'
        else:
            results=table(base/'reproducibility/tables/HELDOUT_TASK_OUTCOMES.csv')
            pairs=table(base/'reproducibility/tables/MATCHED_FEEDBACK_EFFECTS.csv')
            initial,final='initial_loss','final_loss'
        lookup={r['trial_id']:r for r in results}
        for p in pairs:
            a,b=lookup[p['IF']],lookup[p['NF']]
            i,f,j,g=(float(row[key]) for row in (a,b) for key in (initial,final))
            effect=(i-f)-(j-g)
            output.append({'study':f'v0.7.{version}','task':p['target' if version==6 else 'task'],
                'pair':p['pair_id'],'mesh':2,'scope':'catalog','cap':.1,'IF_initial':i,'IF_final':f,
                'NF_initial':j,'NF_final':g,'paired_improvement':effect,'tie':effect==0,
                'accepted_clipping_contribution':None,'failure_contribution':None})
    return output


def historical():
    base=campaign(8)
    mech=table(base/'reproducibility/tables/GENERATED_MECHANICS.csv')
    structural=table(base/'reproducibility/tables/HELDOUT_STRUCTURAL_OUTCOMES.csv')
    trajectories=[]
    for name in sorted({r['case'] for r in structural if r['field']=='F1_EXT_02'}):
        s=[r for r in structural if r['case']==name]
        m=[r for r in mech if r['case']==name]
        c=[float(x['cap10_loss']) for x in m]
        trajectories.append({'case':name,'condition':s[0]['condition'],'structural_slots':len(s),
            'eligible':sum(truth(r['accepted']) for r in s),'strict_loss':mean(float(x['strict_loss']) for x in s),
            'mechanical_slots':len(m),'complete':sum(truth(r['complete']) for r in m),
            'mechanical_loss':mean(c) if c else None,
            'eligible_only_strict':mean(float(x['strict_loss']) for x in s if truth(x['accepted'])),
            'visible_loss':mean(float(x['visible_loss']) for x in s)})
    rows=read(campaign(9)/'mechanism_ablations/ABLATION_OUTCOMES.json')
    mechanisms=[{'field':field,'arm':arm,**obs} for field,values in rows['summary'].items() for arm,obs in values.items()]
    return trajectories,mechanisms


def fallback():
    rows=read(campaign(9)/'calibration_methods/confirmation/SELECTIONS_FROZEN.json')
    out=[]
    for field,representations in rows['candidate_summaries'].items():
        for rep,candidates in representations.items():
            eligible=[r for r in candidates if r['eligible']]
            chosen=rows['selections'][field][rep+'_O2']
            winner=next(r for r in candidates if r['candidate']==chosen['candidate'])
            out.append({'field':field,'representation':rep,'registered_candidates':len(candidates),
                'eligible_candidates':len(eligible),'valid_candidate_slots':sum(r['valid'] for r in candidates),
                'fallback_valid_slots':sum(r['outside_discovery_slots'] for r in candidates),
                'eligible_slots':sum(r['valid'] for r in eligible),
                'fallback_eligible_slots':sum(r['outside_discovery_slots'] for r in eligible),
                'chosen_candidate':winner['candidate'],'winner_fallback_slots':winner['outside_discovery_slots'],
                'winner_valid_slots':winner['valid']})
    return out


def run():
    stats={}
    for label,result in randomized_p3().items():
        stats['P3_revision_'+label]=describe(result['pairs'])
    for version,label in ((6,'P3_catalog'),(7,'F1_catalog')):
        data=catalog_trials(version)
        stats[label]=describe(data['overall']['pairs'])
        stats.update({label+'_'+task:describe(r['pairs']) for task,r in data['by_task'].items()})
    assert all(row['exact_weak_tail']==row['reduced_exact_weak_tail'] for row in stats.values())
    weights=[100,90,80,70,60,1]
    assert pvalue(weights)==2/64 and pvalue(weights[:-1]+[-1])==4/64
    failures,decomposition,pair_rows=p3_failures()
    story,ablations=historical()
    root=RUN/'statistical_reanalysis'
    sets={'MATCHED_TESTS':[{'comparison':k,**v} for k,v in stats.items()],
          'P3_FAILURE_COMPONENTS':failures,'P3_CAP_DECOMPOSITION':decomposition,
          'F1_EXT02_TRAJECTORIES':story,'ABLATION_ALL_ARMS':ablations,'RIDGE_FALLBACK':fallback(),
          'MATCHED_PAIR_LOSSES':pair_rows+catalog_pair_rows()}
    for key,rows in sets.items():
        csv_write(root/f'{key}.csv',rows)
    write(root/'AUDIT.json',sets|{'PILOT':pilot(),
        'EXACT_TEST_CHECK':{'all_positive_minimum':2/64,'five_one_example':4/64,
          'mixed_sign_lower_bound_at_n6':4/64,
          'basis':'All-plus and all-minus are strictly more extreme for nonzero mixed signs. The observed pattern and its global negative also enter the inclusive tail.'}})
    print({k:len(v) for k,v in sets.items()},flush=True)


if __name__=='__main__':
    run()
