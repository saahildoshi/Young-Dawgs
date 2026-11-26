"""Fixed F1 decision protocols, matched allocation, and exact conversation capture."""
import argparse
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from statistics import mean, stdev
from time import perf_counter
from urllib.parse import urlsplit

import numpy as np

from scripts.v070_protocol import REPO,read,sha,write
from scripts.v077_geometry import GENERATOR,GENERATOR_LOCK,POLICY
from scripts.v077_mechanics import CATALOG,FINAL,PREREG,PROTOCOL,ROUTE
from scripts.v077_optimizers import METHODS,POLICY as OPTIMIZERS,run_trajectory
from scripts.v077_protocol import RUN,SOURCE,now
from scripts.v077_targets import RULES,TARGETS,cohort,scores

REGISTERED=RUN/'protocol/EXPERIMENT_FROZEN.json'
ROOT=RUN/'llm_trials'
FIRST=RUN/'randomized_assignment/PRETREATMENT_FROZEN.json'
ASSIGN=RUN/'randomized_assignment/ASSIGNMENT_FROZEN.json'
CONV=RUN/'conventional_optimizers/TRAJECTORIES_FROZEN.json'
TRANSCRIPT=RUN/'conversation_capture'
RNG_SEED=77171
TASK_KEYS={'T1':('vertical_modulus',),'T2':('vertical_modulus','horizontal_modulus'),
           'T3':('vertical_modulus','matrix_stress_concentration')}
PROPERTIES={'T1':('E_y_MPa',),'T2':('E_y_MPa','E_x_MPa'),'T3':('E_y_MPa','S_y')}
SCHEMA_VALUES=('increase','decrease','similar','uncertain')
COMMON_FIELDS=('fiber.complete','fiber.diameter_mean_px','fiber.diameter_sd_px',
               'fiber.window_32px_fraction_sd','fiber.S2_x_minus_y_lag8',
               'void.largest_component_fraction','void.window_32px_fraction_sd',
               'fiber_void.fiber_pixels_within_2px_of_void_fraction')


def write_text(path,body):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8',newline='\n') as stream:
        stream.write(body)


def rel(path):
    return path.relative_to(REPO).as_posix()


def schema(task):
    names=', '.join(f'"{n}"' for n in TASK_KEYS[task])
    return ('Return exactly one JSON object containing "configuration_id", "rationale", and "expected_change". '
       '"configuration_id" is one allowed F1 configuration ID. "rationale" is one short scientific explanation. '
       f'"expected_change" has exactly these keys: {names}. Each value is "increase", "decrease", "similar", or '
       '"uncertain" relative to your most recent valid configuration or F00 if you lack one. Select only one '
       'allowed ID. Use no external tools, extra evaluations, code, or competing choices.')


def task_text(task,target):
    ey=target['T_y_MPa']; p=target['objectives'][task]
    if task=='T1':
        objective=f'Match apparent vertical modulus Ey to {ey} MPa. The per-realization loss is absolute relative vertical target error.'
    elif task=='T2':
        objective=f'Match apparent vertical modulus Ey to {ey} MPa and horizontal modulus Ex to {p["T_x_MPa"]} MPa. The loss is the equally weighted mean of the two absolute relative errors.'
    else:
        objective=(f'Match apparent vertical modulus Ey to {ey} MPa and keep matrix stress index Sy at or below '
          f'{p["S_limit"]:.17g}. Sy is matrix element area-weighted von Mises Q{p["quantile"]} divided by nominal '
          'Y compressive stress magnitude. The loss equally weights absolute relative vertical modulus error and '
          'the positive part of Sy divided by the limit minus one. Below-limit stress is not penalized.')
    return objective+' Average all four fixed cohort attempts. Cap per-attempt loss at 10%, and give failed attempts 10% loss. A modulus hit is within 2% of its target.'


def initial_prompt(task,target,entries):
    header='ID | fiber size spread | fiber arrangement | void lobe spread | fiber preference near pores | '+ ' | '.join(COMMON_FIELDS)
    table=[header]
    for name,entry in sorted(entries.items()):
        p=entry['parameters'];m=entry['descriptor_means']
        fields=[p[k] for k in ('fiber_size_spread','fiber_organization','void_dispersion','fiber_void_association')]
        fields.extend(round(m[k],6) for k in COMMON_FIELDS)
        table.append(' | '.join(map(str,(name,*fields))))
    return '\n\n'.join((
       'Choose a design from a fixed F1 microscopy-derived generator catalog for a five-decision materials benchmark. '+task_text(task,target),
       'Each finite 256 by 256 field has 34,585 matrix pixels (0), 29,668 transverse fiber cross-section pixels '
       '(1), and 1,283 void pixels (2). Radius spread changes circular sections and the spatial field organizes '
       'their centers; horizontal or vertical names refer to spatial organization. A larger void spread '
       'separates stochastic void lobes; positive near-pore preference changes fiber-center placement around '
       'those voids. Structural summaries describe geometry-only cohorts. X minus Y is finite-lag pair '
       'probability difference; 32-pixel variation is standard deviation of window fractions.',
       'The model uses small-strain plane stress, perfect solid-phase bonding, explicit traction-free voids, '
       'matrix and fiber-like moduli of 1000 and 10000 MPa, and Poisson ratios of 0.30. X and Y directions use '
       'separate 0.5% compression with one transverse pin and otherwise free lateral movement. The nominal '
       'stress uses the full specimen envelope area. These are illustrative computational properties.',
       '\n'.join(table),
       'Select the first configuration for your first of four development queries. The fifth decision is the final recommendation.',
       schema(task)))


def register(preflight):
    if REGISTERED.exists() or ROOT.exists():
        raise FileExistsError('F1 experiment already registered')
    interface=read(preflight)
    if not interface['ordinary_chatgpt'] or not interface['signed_in'] or not interface['no_study_messages_sent']:
        raise ValueError('An actual ordinary ChatGPT preflight is required before registration')
    targets=read(TARGETS)
    tasks=sorted(targets['objectives'])
    if not tasks:
        raise ValueError('No F1 task qualified')
    pairs=interface.get('pairs_per_task',6)
    if pairs not in (4,6) or (pairs==4 and not interface.get('actual_operational_constraint')):
        raise ValueError('Smaller enrollment requires a prospectively observed operational reason')
    entries=read(CATALOG)['entries']
    identity={f'V077_{task}_{i:02d}':task for i in range(1,2*pairs+1) for task in tasks}
    initial={}
    for task in tasks:
        path=RUN/'sequential_feedback'/f'INITIAL_{task}.txt'
        write_text(path,initial_prompt(task,targets,entries))
        initial[task]={'path':rel(path),'sha256':sha(path)}
    packets=RUN/'sequential_feedback/SCHEMA_FROZEN.json'
    write(packets,{'schema_by_task':{t:schema(t) for t in tasks},'common_fields':COMMON_FIELDS,
                   'IF_fields':{t:PROPERTIES[t] for t in tasks},'NF_mechanics':False,'query_after_turns':[1,2,3,4]})
    stored=RUN/'protocol/CHATGPT_PREFLIGHT.json'
    write(stored,interface)
    artifacts=[GENERATOR,GENERATOR_LOCK,POLICY,SOURCE,CATALOG,PROTOCOL,PREREG,ROUTE,RULES,TARGETS,
          OPTIMIZERS,packets,stored,RUN/'protocol/EVALUATOR_ONLY_SEEDS.json',RUN/'protocol/GEOMETRY_PREQUALIFICATION_AMENDMENT.json',
          RUN/'protocol/NATIVE_FIELD_INTERPRETATION_FROZEN.json']
    source_codes=[REPO/'scripts'/f'v077_{item}.py' for item in ('trials','optimizers','targets','mechanics','analysis','capture_transfer')]
    write(REGISTERED,{'frozen_utc':now(),'trial_task':identity,'trial_order':list(identity),
          'pairs_per_task':pairs,'planned_responses':5*len(identity),'initial_prompts':initial,
          'primary_effect':'Within-task matched IF minus NF held-out improvement, then equal-task mean.',
          'task_dependence':'0.5*(delta_T2+delta_T3)-delta_T1 if all three tasks qualify; exact sign swap test of sharp zero treatment-effect null',
          'sensitivity':['cap/penalty 5% and 20%','accepted-only','1% modulus hit','25/75 and 75/25 weights',
                         'leave pair out','leave seed out','strict original-protocol subset','H1/H2 cases','Q90 and Q99 diagnostic'],
          'blocking_design':'Within each task pair exact initial valid ID first in stable trial order. For remaining trials, sort by initial loss, decreasing structural feasibility, decreasing mechanical completeness and ID. Retain invalid original trials in denominators.',
          'randomization':'One deterministic PCG64 integer per stable pair. Each task balanced.', 'randomization_seed':RNG_SEED,
           'dispatch_order':'Round robin across tasks for initial decisions. Continuations alternate arms within matched pairs and interleave tasks before advancing to the next pair.',
          'precision':{'historical_pair_SD_percentage_points':.470,
             'per_task_SD_over_sqrt_N_if_prior_transferred':.470/math_sqrt(pairs),
             'assumption':'Scale illustration only. P3 low-dimensional outcomes need not transfer to F1.'},
          'decision_budget':5,'logical_query_budget':4,
          'exact_capture':'Signed-in ordinary ChatGPT, standalone. Verify identical frozen prompts as dispatched and reflected in UI, capture rendered assistant content, same canonical conversation each turn.',
          'artifacts':{rel(p):sha(p) for p in (*artifacts,*source_codes)}})


def math_sqrt(n):
    return n**.5


def verify():
    reg=read(REGISTERED)
    if any(sha(REPO / k)!=v for k,v in reg['artifacts'].items()):
        raise ValueError('Registered experiment artifacts changed')
    return reg


def parse(text,task,allowed):
    trimmed=text.strip()
    fence=re.fullmatch(r'\x60{3}(?:json)?\s*\n([\s\S]*?)\n\x60{3}',trimmed,re.I)
    if fence:
        trimmed=fence[1].strip()
    def strict(pairs):
        out=dict(pairs)
        if len(out)!=len(pairs):raise ValueError('Duplicate keys')
        return out
    try:
        obj=json.loads(trimmed,object_pairs_hook=strict)
    except (ValueError,TypeError):
        return None,'INVALID_JSON'
    if not isinstance(obj,dict) or set(obj)!= {'configuration_id','rationale','expected_change'}:
        return None,'INVALID_FIELDS'
    cfg=obj['configuration_id']; reason=obj['rationale']; law=obj['expected_change']
    if not isinstance(cfg,str) or cfg not in allowed:
        return None,'UNKNOWN_CONFIGURATION'
    if not isinstance(reason,str) or not reason.strip():
        return None,'INVALID_RATIONALE'
    competitor=[value for value in re.findall(r'(?i)(?:\bor|\balternatively|\balternative)\s+(F\d\d)\b',reason) if value!=cfg]
    if competitor:
        return None,'AMBIGUOUS_CHOICE'
    if not isinstance(law,dict) or set(law)!=set(TASK_KEYS[task]) or any(v not in SCHEMA_VALUES for v in law.values()):
        return None,'INVALID_EXPECTED_CHANGE'
    return obj,'VALID'


def capture(batch):
    reg=verify()
    if FINAL.exists():
        raise FileExistsError('Study decisions already sealed')
    seen={read(p)['conversation_id'] for p in ROOT.glob('*/DECISION_1.json')}
    for row in read(batch):
        trial,turn=row['trial_id'],row['turn']
        task=reg['trial_task'][trial]
        if type(turn)!=int or not 1<=turn<=5:
            raise ValueError('Unknown registered turn')
        dest=ROOT/trial
        given=reg['initial_prompts'][task] if turn==1 else read(dest/f'PACKET_{turn}.json')
        prompt=REPO/given['path']
        body=prompt.read_text(encoding='utf-8')
        if (sha(prompt)!=given['sha256'] or row['submitted_prompt_sha256']!=given['sha256']
            or len(body)!=row['visible_prompt_length'] or row.get('visible_prompt_text')!=body):
            raise ValueError('Visible sent prompt differs from the registered payload')
        url=urlsplit(row['observed_url'])
        found=re.fullmatch(r'/c/([a-f0-9-]{36})/?',url.path)
        if url.netloc!='chatgpt.com' or url.scheme!='https' or not found or not row['ordinary_chatgpt']:
            raise ValueError('Observed standalone identity is missing')
        if not chronology_confirmed(row,trial,turn) or row['pending'] or row['regenerated']:
            raise ValueError('New or unscheduled chronology, generation pending, or regenerated')
        identifier=found[1]
        if turn==1 and identifier in seen:
            raise ValueError('Duplicate initial conversation')
        if turn>1 and read(dest/'DECISION_1.json')['conversation_id']!=identifier:
            raise ValueError('Same-conversation verification failed')
        if turn==1:
            seen.add(identifier)
        response=row['response_text']
        decision,status=parse(response,task,read(CATALOG)['entries'])
        response_path=dest/f'RESPONSE_{turn}.txt'
        write_text(response_path,response)
        evidence=TRANSCRIPT/trial/f'TURN_{turn}.json'
        write(evidence,{**row,'exact_rendered_response_sha256':sha(response_path),'task':task,'status':status})
        write(dest/f'DECISION_{turn}.json',{'recorded_utc':now(),'trial_id':trial,'turn':turn,'task':task,
              'conversation_id':identifier,'original_response_sha256':sha(response_path),
              'browser_capture_sha256':sha(evidence),'status':status,'decision':decision,'researcher_repair':False})
        print(trial,turn,status,decision['configuration_id'] if decision else None,flush=True)


def chronology_confirmed(row,trial,turn):
    users,assistants=row['visible_user_turns'],row['visible_assistant_turns']
    if users==assistants==turn:
        return True
    # Some long threads virtualize earlier messages. Authenticate the displayed suffix
    # against the original packet and reply receipts captured before this prompt was sent.
    if not 2<=users==assistants<turn:
        return False
    suffix=row.get('prior_visible_suffix',[])
    if len(suffix)!=users-1:
        return False
    folder=TRANSCRIPT/trial
    for previous in range(1,turn):
        if not (folder/f'TURN_{previous}.json').is_file():
            return False
    for offset,visible in enumerate(suffix,start=turn-users+1):
        earlier=read(folder/f'TURN_{offset}.json')
        if visible!={'response_text':earlier['response_text'],
                     'prompt_sha256':earlier['submitted_prompt_sha256']}:
            return False
    return True


def selected(trial,turn):
    path=ROOT/trial
    decision=read(path/f'DECISION_{turn}.json')
    if sha(path/f'RESPONSE_{turn}.txt')!=decision['original_response_sha256'] or sha(
            TRANSCRIPT/trial/f'TURN_{turn}.json')!=decision['browser_capture_sha256']:
        raise ValueError('Original reply or browser capture changed')
    value=decision['decision']
    return value and value['configuration_id']


def query(trial,turn,cfg):
    if turn not in (1,2,3,4) or FINAL.exists():
        raise ValueError('Logical development query budget exceeded')
    path=ROOT/trial/f'PRIVATE_QUERY_{turn}.json'
    if path.exists():
        old=read(path)
        if old['configuration_id']!=cfg:
            raise ValueError('Recorded private query changed')
        return old
    outcome=cohort(cfg,'development')
    write(path,outcome)
    return outcome


def pair_plan(pre,tasks,seed):
    random=np.random.Generator(np.random.PCG64(seed))
    rows=[]
    for task in sorted(tasks):
        group={k:v for k,v in pre.items() if v['task']==task}
        if not group or len(group)%2:
            raise ValueError('Every task must have balanced count')
        by_cfg=defaultdict(list)
        for id,value in sorted(group.items()):
            if value['initial'] is not None:
                by_cfg[value['initial']].append(id)
        exact=[]
        paired=set()
        for _,items in sorted(by_cfg.items()):
            for a,b in zip(items[::2],items[1::2]):
                exact.append((a,b,True));paired.update((a,b))
        loose=sorted(set(group)-paired,key=lambda t:(group[t]['loss'],-group[t]['structural'],-group[t]['complete'],t))
        for i,(a,b,e) in enumerate(exact+[(a,b,False) for a,b in zip(loose[::2],loose[1::2])],1):
            flip=int(random.integers(0,2))
            rows.append({'pair_id':f'{task}_{i:02d}','task':task,'same_start':e,'IF':(a,b)[flip],'NF':(b,a)[flip]})
    return rows


def allocate():
    reg=verify()
    if FIRST.exists() or ASSIGN.exists():
        raise FileExistsError('Initial decisions already paired')
    target=read(TARGETS)
    pre={}
    for trial in reg['trial_order']:
        task=reg['trial_task'][trial]
        choice=selected(trial,1)
        data=query(trial,1,choice)
        score=scores(data,task,target)
        pre[trial]={'task':task,'initial':choice,'loss':score['mean_loss'],
                   'structural':sum((r['geometry'] or {}).get('status')=='ELIGIBLE' for r in data['trials']),
                   'complete':score['accepted'],'query_sha256':sha(ROOT/trial/'PRIVATE_QUERY_1.json')}
    write(FIRST,pre)
    pairs=pair_plan(pre,target['objectives'],reg['randomization_seed'])
    write(ASSIGN,{'frozen_utc':now(),'pretreatment_sha256':sha(FIRST),'pairs':pairs,
                  'arms':{p[arm]:arm for p in pairs for arm in ('IF','NF')}})


def factual_geometry(cohort_row):
    values=[]
    for row in cohort_row['trials']:
        observed=(row['geometry'] or {}).get('observation')
        if observed is None:
            values.append(None)
            continue
        descriptions={}
        for key in COMMON_FIELDS:
            prefix,name=key.split('.',1)
            if key=='fiber.S2_x_minus_y_lag8':
                metric=observed['fiber']['S2_x'][2]-observed['fiber']['S2_y'][2]
            else:
                metric=observed[prefix][name]
            descriptions[key]=round(metric,6) if metric is not None else None
        values.append(descriptions)
    measured={key:round(mean(v[key] for v in values if v and v[key] is not None),6)
                    if any(v and v[key] is not None for v in values) else None for key in COMMON_FIELDS}
    return {'configuration_id':cohort_row['configuration_id'],'attempted':len(values),
            'exact_composition':cohort_row['exact_count'],'eligible_geometry':sum(
                (r['geometry'] or {}).get('status')=='ELIGIBLE' for r in cohort_row['trials']),'means':measured}


def feedback_payload(task,evidence,target):
    scored=scores(evidence,task,target)
    samples=[];props=PROPERTIES[task]
    for outcome,result in zip(evidence['trials'],scored['attempts']):
        samples.append({k:round(outcome[k],7) if outcome[k] is not None else None for k in props} |
            {'y_relative_error':_rounded(result['ey']), 'x_relative_error':_rounded(result['ex']),
             'stress_violation':_rounded(result['violation']), 'loss':_rounded(result['loss'])})
        if task!='T2':del samples[-1]['x_relative_error']
        if task!='T3':del samples[-1]['stress_violation']
    stats={}
    for key in props:
        values=[v[key] for v in samples if v[key] is not None]
        stats[key]={'mean':_rounded(mean(values)) if values else None,
                    'sample_sd':_rounded(stdev(values)) if len(values)>1 else None}
    return {'measured_cohort_in_registered_order':samples,'component_summaries':stats,
            'jointly_accepted':scored['accepted'],'all_attempt_loss':_rounded(scored['mean_loss']),'target_hits_2pct':scored['hits_2']}


def _rounded(value):
    return None if value is None else round(value,7)


def prepare_packet(trial,turn):
    reg=verify()
    if turn not in (2,3,4,5) or FINAL.exists():
        raise ValueError('Unexpected continuation')
    record=read(ASSIGN)
    if record['pretreatment_sha256']!=sha(FIRST):
        raise ValueError('Pretreatment evidence changed')
    arm=record['arms'][trial]
    task=reg['trial_task'][trial]
    cfg=selected(trial,turn-1)
    data=query(trial,turn-1,cfg)
    target=read(TARGETS)
    common=task_text(task,target)+'\n\n'
    if cfg is None:
        common+='The preceding decision had no valid configuration. No valid mechanical query was executed.'
    else:
        common+='Structural evaluation of your last selection:\n'+json.dumps(factual_geometry(data),sort_keys=True,separators=(',',':'))
    mechanical='\n\nMeasured licensed development response:\n'+json.dumps(
       feedback_payload(task,data,target),sort_keys=True,separators=(',',':')) if cfg and arm=='IF' else ''
    next_action='Select your final recommendation. There are no additional development queries.' if turn==5 else (
            f'Select the configuration for development query {turn} of four. You may keep an earlier selection.')
    body=common+mechanical+'\n\n'+next_action+'\n\n'+schema(task)
    path=ROOT/trial/f'PROMPT_{turn}.txt'
    write_text(path,body)
    write(ROOT/trial/f'PACKET_{turn}.json',{'path':rel(path),'sha256':sha(path),'arm':arm,'task':task,'turn':turn,
          'common_base_sha256':hashlib.sha256(common.encode()).hexdigest(),
          'mechanical_appendix_present':bool(mechanical),'private_query_sha256':sha(ROOT/trial/f'PRIVATE_QUERY_{turn-1}.json')})


def scheduled_trials(reg,turn):
    if turn==1:
        return reg['trial_order']
    by_task=defaultdict(list)
    for pair in read(ASSIGN)['pairs']:
        by_task[pair['task']].append(pair)
    order=[]
    for i in range(reg['pairs_per_task']):
        for arm in (('IF','NF') if (turn+i)%2==0 else ('NF','IF')):
            order.extend(by_task[task][i][arm] for task in sorted(by_task))
    return order


def packets(turn):
    for trial in scheduled_trials(verify(),turn):
        path=ROOT/trial/f'PACKET_{turn}.json'
        if path.is_file():
            existing=read(path)
            if sha(REPO/existing['path'])!=existing['sha256']:
                raise ValueError('Prepared packet differs from its frozen hash')
            continue
        prepare_packet(trial,turn)


def conventional():
    reg=verify()
    if CONV.exists() or FINAL.exists() or not ASSIGN.exists():
        raise ValueError('Conventional stage is unavailable')
    all_choices={trial:[selected(trial,turn) for turn in range(1,6)] for trial in reg['trial_order']}
    target=read(TARGETS)
    entries=read(CATALOG)['entries']
    rows=[]
    for trial,v in all_choices.items():
        if v[0] is None:
            continue
        task=reg['trial_task'][trial]
        for method in METHODS:
            records=[]
            start=perf_counter()
            def observe(cfg):
                if len(records)>=4:
                    raise ValueError('Conventional query budget exceeded')
                data=cohort(cfg,'development')
                records.append(data)
                ok=[r for r in data['trials'] if r['complete']]
                means={k:mean(r[k] for r in ok) for k in PROPERTIES[task]} if ok else None
                return {'loss':scores(data,task,target)['mean_loss'],'mean_properties':means}
            row=run_trajectory(method,task,trial,v[0],observe,entries,target)
            rows.append(row|{'queries':records,'elapsed_seconds':perf_counter()-start})
            write(CONV.with_name('IN_PROGRESS.json'),rows)
    write(CONV,{'frozen_utc':now(),'trajectory_records':rows,
                'missing_matched_starts':[trial for trial,v in all_choices.items() if v[0] is None]})
    tmp=CONV.with_name('IN_PROGRESS.json')
    if tmp.exists():tmp.unlink()


def freeze():
    reg=verify()
    if FINAL.exists():
        raise FileExistsError('All optimizer decisions are already frozen')
    files=[CONV,ASSIGN,FIRST,REGISTERED,TARGETS,PREREG]
    llm={}
    for trial in reg['trial_order']:
        values=[]
        for turn in range(1,6):
            values.append(selected(trial,turn))
            files.extend((ROOT/trial/f'DECISION_{turn}.json',ROOT/trial/f'RESPONSE_{turn}.txt',TRANSCRIPT/trial/f'TURN_{turn}.json'))
            if turn>1:files.extend((ROOT/trial/f'PACKET_{turn}.json',ROOT/trial/f'PROMPT_{turn}.txt'))
            if turn<5:files.append(ROOT/trial/f'PRIVATE_QUERY_{turn}.json')
        llm[trial]=values
    record={'frozen_utc':now(),'study_protocol_sha256':sha(REGISTERED),'llm_designs':llm,
            'conventional_trajectory_sha256':sha(CONV),'decision_files':{rel(p):sha(p) for p in files}}
    write(FINAL.with_name('ALL_V077_OPTIMIZATION_DECISIONS_FROZEN.json'),record)
    write(FINAL,record)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    command=cli.add_subparsers(dest='stage',required=True)
    command.add_parser('register').add_argument('preflight',type=Path)
    command.add_parser('capture').add_argument('batch',type=Path)
    packet=command.add_parser('packet')
    packet.add_argument('trial')
    packet.add_argument('turn',type=int)
    command.add_parser('packets').add_argument('turn',type=int,choices=(2,3,4,5))
    for name in ('allocate','conventional','freeze'):command.add_parser(name)
    args=vars(cli.parse_args());stage=args.pop('stage')
    (prepare_packet if stage=='packet' else globals()[stage])(**args)
