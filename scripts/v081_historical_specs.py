"""Recover cold-start outcomes and exact registered gates without new evaluation."""
from collections import defaultdict
from statistics import mean
from pathlib import Path

from scripts.v079_discovery import csv_write
from scripts.v080_recalculate import ROOT, campaign, read, table, truth, write
from scripts.v081_native import RUN


def p3_catalog():
    base=campaign(6)
    rows=table(base/'analysis/TRAJECTORY_TABLE.csv')
    outcomes=read(base/'heldout_evaluation/COHORTS.json')['heldout_cohorts']
    ret=[]
    for task,target in [('A',1640),('B',1740)]:
        admitted={}
        for identifier,result in outcomes.items():
            admitted[identifier]=mean(.10 if row.get('apparent_modulus_MPa') is None else
                min(.10,abs(row['apparent_modulus_MPa']/target-1)) for row in result['attempts'])
        optimum=min(admitted.values())
        for policy in ('IF','NF','random','model_based'):
            cohort=[row for row in rows if row['target']==task and row['method']==policy]
            ret.append({'campaign':'P3','task':str(target),'method':policy,'query_budget':2,
                'shared_initial_loss':mean(float(row['heldout_initial_loss']) for row in cohort),
                'final_loss':mean(float(row['heldout_final_loss']) for row in cohort),'heldout_catalog_optimum':optimum})
    return ret


def f1_catalog():
    base=campaign(7)/'reproducibility/tables'
    rows=table(base/'HELDOUT_TASK_OUTCOMES.csv')
    native=defaultdict(list)
    for record in table(base/'HELDOUT_MECHANICAL_RESPONSES.csv'):
        native[record['configuration']].append(record)
    ret=[]
    for task in ('T1','T2'):
        def loss(case):
            if not truth(case['complete']):
                return .1
            y=abs(float(case['E_y_MPa'])/2078-1)
            return min(.1,y if task=='T1' else (y+abs(float(case['E_x_MPa'])/2063-1))/2)
        optimum=min(mean(map(loss,observations)) for observations in native.values())
        for policy in ('IF','NF','random','model_based','physics'):
            cohort=[r for r in rows if r['task']==task and r['method']==policy]
            ret.append({'campaign':'F1','task':task,'method':policy,'query_budget':4,
                'shared_initial_loss':mean(float(row['initial_loss']) for row in cohort),
                'final_loss':mean(float(row['final_loss']) for row in cohort),'heldout_catalog_optimum':optimum})
    return ret


def interfaces():
    patterns={0:'llm_trials/*/RECEIPT_r*.json',2:'llm_trials/*/RECEIPT*.json',
              4:'llm_trials/*/RECEIPT*.json',5:'llm_trials/*/RECEIPT*.json',
              6:'llm_trials/*/DECISION*.json',7:'conversation_capture/*/TURN_*.json',
              8:'conversation_capture/*/TURN_*.json'}
    observed=[]
    for version,pattern in patterns.items():
        metadata=[]
        for path in campaign(version).glob(pattern):
            row=read(path)
            metadata.append(row | row.get('metadata',{}))
        labels={d.get('visible_model') or d.get('model_identity') or d.get('exposed_model') for d in metadata}-{None}
        effort={d.get('visible_effort') or d.get('effort_label') or d.get('exposed_effort') for d in metadata}-{None}
        dates=sorted({str(d['captured_utc'])[:10] for d in metadata if d.get('captured_utc')})
        observed.append({'campaign':f'0.7.{version}','records':len(metadata),
            'visible_label':'; '.join(sorted(labels)) or 'Unrecorded in capture metadata',
            'effort':'; '.join(sorted(effort)) or 'Unrecorded in capture metadata',
            'earliest_capture':dates[0] if dates else 'Unrecorded',
            'latest_capture':dates[-1] if dates else 'Unrecorded'})
    return observed


def run():
    path=RUN/'statistical_reanalysis'
    starts=p3_catalog()+f1_catalog()
    write(path/'COLD_START_AND_GATES.json',{'cold_start':starts,'P3_gate':read(campaign(3)/'target_selection/TARGET_FROZEN.json'),
        'F1_gate':read(campaign(7)/'target_registration/TASKS_FROZEN.json'),
        'interface_metadata':interfaces(),
        'scope':'Metadata only, no new chat or simulation requests.'})
    csv_write(path/'COLD_START.csv',starts)
    csv_write(path/'INTERFACE_OBSERVED.csv',interfaces())
    print('Cold-start rows:',len(starts),flush=True)


if __name__=='__main__':
    run()
