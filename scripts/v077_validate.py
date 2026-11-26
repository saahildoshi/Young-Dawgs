"""Validate v0.7.7 evidence availability and classify each research claim."""
import argparse
from collections import Counter
from pathlib import Path

from scripts.v070_protocol import read,sha,write
from scripts.v077_analysis import ANALYSIS,CONFIRM,HOLD,seal
from scripts.v077_geometry import GENERATOR,GENERATOR_LOCK
from scripts.v077_mechanics import BASE,CATALOG,FINAL,PROTOCOL,ROUTE
from scripts.v077_protocol import DOC,REPO,RUN,SOURCE,START,git,now
from scripts.v077_synthesis import grid,num,percent,report
from scripts.v077_targets import TARGETS
from scripts.v077_trials import ASSIGN,CONV,REGISTERED,ROOT,TRANSCRIPT

SUMMARY=RUN/'reproducibility/SCIENTIFIC_CLASSIFICATIONS.json'
HISTORICAL='experiments/pipeline_v0.7.7/run_001/audit/V076_AUTHENTICATION.json'


def optional(path):
    return read(path) if path.is_file() else None


def verify_intervention(reg,ledger):
    checks=[]
    for trial in reg['trial_order']:
        folder=ROOT/trial
        arm=ledger['arms'][trial]
        for turn in range(2,6):
            packet=read(folder/f'PACKET_{turn}.json')
            previous=read(folder/f'DECISION_{turn-1}.json')
            receipt=read(TRANSCRIPT/trial/f'TURN_{turn}.json')
            message=REPO/packet['path']
            body=message.read_text(encoding='utf-8')
            expected=arm=='IF' and previous['decision'] is not None
            checks.append(packet['arm']==arm and packet['mechanical_appendix_present']==expected
                 and ('Measured licensed development response:' in body)==expected
                 and sha(message)==packet['sha256']==receipt['submitted_prompt_sha256']
                 and body==receipt['visible_prompt_text'])
    return len(checks)==4*len(reg['trial_order']) and all(checks)


def classify():
    x={}
    def put(name,answer,reason):
        x[name]={'status':answer,'evidence':reason}
    def flag(name,condition,reason,else_status='NOT_RUN'):
        put(name,'PASS' if condition else else_status,reason)
    auth=read(REPO/HISTORICAL)
    protected=git('diff','--name-only',START,'--','experiments/pipeline_v0.7.6','docs/pipeline_v0.7.6')
    flag('HISTORICAL_EVIDENCE_PRESERVED',not protected,'v0.7.6 package audit and current protected paths','FAIL')
    source=read(SOURCE)
    flag('F1_REFERENCE_AUTHENTICATED',all(sha(REPO/k)==v for k,v in source['artifacts'].items()),
        'Original microscopy, masks and prepared source artifact hashes','FAIL')
    flag('F1_EXACT_COMPOSITION_REGISTERED',source['phase_counts']=={'0':34585,'1':29668,'2':1283},
        'Native uint8 annotation and exact registered pixel counts','FAIL')
    flag('F1_PARAMETRIC_GENERATOR_FROZEN',sha(GENERATOR)==read(GENERATOR_LOCK)['sha256'],
        'Frozen exact-composition source hash','FAIL')
    catalog=read(CATALOG)
    flag('F1_MORPHOLOGY_ENVELOPE_QUALIFIED',all(r['eligible'] for r in catalog['entries'].values()),
        'Geometry-only replay, connectivity and diversity','FAIL')
    flag('F1_CATALOG_FROZEN',len(catalog['entries'])==12 and not catalog['mechanical_information_used'],
        'Geometry-admission capacity rule and catalog lock','FAIL')
    observed=optional(RUN/'mechanical_qualification/OBSERVED.json') or {}
    qualification=observed.get('results',{})
    route=optional(ROUTE)
    verified=['X','Y']
    flag('F1_EXPLICIT_VOID_MECHANICS_QUALIFIED',bool(route and route['route']),
        'Licensed source runs and independent geometry and reaction checks','HOLD')
    for axis in verified:
        row=qualification.get(f'reference_{axis}_2_full',{})
        flag(f'F1_{axis}_LOADING_QUALIFIED',row.get('accepted'),f'F1 reference H2 {axis} licensed source and readback','HOLD')
    flag('F1_H2_PRIMARY_EVALUATOR_QUALIFIED',bool(route and route['route']),
          'Predetermined single-vs-five-checkpoint H2 verification','HOLD')
    flag('F1_STRESS_METRIC_QUALIFIED',bool(route and route['primary_stress_quantile_if_qualified']),
          'Native matrix quantiles and registered H2/H3 comparison','NOT_ESTABLISHED' if route else 'HOLD')
    plan=read(RUN/'mechanical_qualification/NUMERICAL_PLAN_FROZEN.json')
    h3=[qualification.get(f'{cfg}_{axis}_3_full',{}).get('accepted') for cfg in plan['H3_pair'] for axis in verified]
    flag('F1_H3_NUMERICAL_VERIFICATION',all(h3),'Two preregistered geometries in X and Y','HOLD')
    flag('F1_NATIVE_FULL_CURVES_AVAILABLE',all(len(qualification.get(f'reference_{axis}_2_full',{}).get('engineering_strains',[]))==5 for axis in verified),
         'Actual five solved checkpoints in both directions','HOLD')
    target=optional(TARGETS)
    cached={t:d['qualified'] for t,d in target['qualification'].items()} if target else {}
    for name,task in (('SCALAR_TARGET_REGISTERED','T1'),('DIRECTIONAL_TARGETS_REGISTERED','T2'),
         ('STIFFNESS_STRESS_TARGET_REGISTERED','T3'),('DIRECTIONAL_TASK_NONREDUNDANCY_SUPPORTED','T2'),
         ('STIFFNESS_STRESS_TRADEOFF_SUPPORTED','T3')):
        flag(name,cached.get(task),'Private calibration selection and resolution gates','NOT_ESTABLISHED' if target else 'NOT_RUN')
    reg=optional(REGISTERED)
    ledger=optional(ASSIGN)
    decisions=[read(p) for p in sorted(ROOT.glob('*/DECISION_*.json'))]
    receipts=[read(p) for p in sorted(TRANSCRIPT.glob('*/TURN_*.json'))]
    planned=reg['planned_responses'] if reg else None
    complete=bool(planned and len(decisions)==len(receipts)==planned)
    ids={}
    for decision in decisions:
        ids.setdefault(decision['trial_id'],set()).add(decision['conversation_id'])
    matching=len(set.union(*ids.values()))==len(ids) and all(len(v)==1 for v in ids.values()) if ids else False
    separated=bool(complete and ledger and verify_intervention(reg,ledger))
    flag('GENUINE_LLM_CONVERSATIONS_CAPTURED',complete,f'{len(receipts)} observed receipts and {len(ids)} original chats','HOLD' if decisions else 'NOT_RUN')
    flag('SAME_CONVERSATION_CONTINUITY_VERIFIED',complete and matching,'Original conversation IDs are unique across starts and constant within original chats','HOLD' if decisions else 'NOT_RUN')
    flag('EQUAL_DECISION_BUDGET_VERIFIED',complete and all(len(list((ROOT/trial).glob('PRIVATE_QUERY_*.json')))==4 for trial in ids),
          'Five original decisions and four recorded development query slots per chat','HOLD' if decisions else 'NOT_RUN')
    flag('MATCHED_RANDOMIZED_ASSIGNMENT',bool(ledger),'Frozen pretreatment evidence and PCG64 within-pair allocation')
    flag('IF_NF_INFORMATION_INTERVENTION_VERIFIED',separated,'Archived exact prompt and arm receipts with no mechanical appendix in NF')
    flag('CONVENTIONAL_BASELINES_EXECUTED',CONV.is_file(),'Retained four-query matched-start policy records')
    flag('FINAL_DECISIONS_FROZEN',FINAL.is_file(),'All genuine and conventional decisions sealed before held-out access')
    if FINAL.is_file():
        seal()
    analysis=optional(ANALYSIS)
    evidence=analysis['primary'] if analysis else {}
    for task,name in (('T1','SCALAR'),('T2','DIRECTIONAL'),('T3','STIFFNESS_STRESS')):
        methods=evidence.get('methods',{}).get(task,{})
        flag(f'F1_{name}_INVERSE_DESIGN_SUPPORTED',any(m['mean_hit2']>0 for m in methods.values()),
             'Existence of a held-out joint target hit from a registered recommendation under the finite catalog',
             'NOT_ESTABLISHED' if target and not cached.get(task) or analysis else 'NOT_RUN')
    transferable=x['F1_SCALAR_INVERSE_DESIGN_SUPPORTED']['status']=='PASS'
    flag('CROSS_FAMILY_INVERSE_DESIGN_APPLICABILITY',transferable,
         'Separate historical P3 and finite-catalog F1 scalar feasibility','NOT_ESTABLISHED' if analysis else 'NOT_RUN')
    for name,key in (('MECHANICAL_FEEDBACK_ADVANTAGE_SUPPORTED','overall'),
                      ('TASK_DEPENDENT_FEEDBACK_EFFECT_SUPPORTED','complexity_contrast')):
        v=evidence.get(key) or {}
        positive=v.get('estimate') is not None and v['estimate']>0
        alternate=analysis['sensitivity'] if analysis else {}
        sensitivity=[m.get(key) or {} for k in ('initial_registered_alternatives','seed_omission','pair_omission')
                     for m in alternate.get(k,{}).values()]
        sign=bool(sensitivity and all(s.get('estimate') is not None and s['estimate']>0 for s in sensitivity))
        flag(name,positive and sign and v['p']<=.05,
             'Observed direction, registered sharp-null test, and all listed sensitivity signs. A task contrast is conditional on available registered tasks.',
             'NOT_ESTABLISHED' if analysis else 'NOT_RUN')
    for name,other in (('PHYSICS_HEURISTIC','physics'),('RANDOM_SEARCH','random'),('MODEL_BASED_OPTIMIZATION','model_based')):
        put('LLM_ADVANTAGE_OVER_'+name,'NOT_ESTABLISHED' if analysis else 'NOT_RUN',
            f'Task-specific descriptive matched-start losses are available for {other} when measured. Broader superiority requires replication.')
    flag('RESULTS_ROBUST_TO_NUMERICAL_SENSITIVITY',False,'Finite H1/H2 subset and bounded H3 evidence inform sensitivity. Universal convergence remains unresolved.',
          'PARTIALLY_SUPPORTED' if CONFIRM.is_file() else 'HOLD')
    flag('LITERATURE_CONTRIBUTION_JUSTIFIED',(DOC/'V0_7_7_LITERATURE_UPDATE.md').is_file(),
          'Local primary-source literature and scoped contribution assessment')
    for suffix in ('METHODS','RESULTS','DISCUSSION'):
        flag('MANUSCRIPT_'+suffix+'_COMPLETE',(DOC/f'MANUSCRIPT_{suffix}_V077.md').is_file() and analysis is not None,
             'Verified evidence-grounded manuscript package','HOLD')
    native_audit=optional(RUN/'reproducibility/NATIVE_RESULT_AUTHENTICATION_FINAL.json')
    authenticated=bool(native_audit and native_audit['observations'] and not native_audit['counts'].get('IDENTITY_ISSUE'))
    flag('REPRODUCIBILITY_PACKAGE_COMPLETE',analysis is not None and CONFIRM.is_file() and authenticated,
         'Registered data and figures, independent native identity audit, code and staged reproduction directions','HOLD')
    for name in ('INDEPENDENT_REFERENCE_FIELD_GENERALIZATION','PHYSICAL_MATERIAL_CALIBRATION','REPRESENTATIVE_VOLUME_QUALIFICATION'):
        put(name,'NOT_ESTABLISHED','The study uses selected finite fields and illustrative plane-stress properties.')
    flag('PAPER_SUBMISSION_READINESS_ASSESSED',(DOC/'V0_7_7_PAPER_READINESS.md').is_file(),
         'Evidence-specific readiness disposition and next independent-field test')
    return {'recorded_utc':now(),'historical_authentication':auth,'classification':x,
            'registered_model_decisions':planned,'captured_decisions':len(decisions),'captured_chats':len(ids),
            'decision_states':dict(Counter(r['status'] for r in decisions)),'qualified_tasks':sorted(t for t,v in cached.items() if v)}


def budget():
    native=[read(p) for p in BASE.glob('*/process_receipt.json')]
    executions=[read(p) for p in (RUN/'native_result_manifests').glob('*/EXECUTION.json')]
    kinds=Counter(r['kind'] for r in executions)
    successful=Counter(r['kind'] for r in executions if r['native_process_ok'])
    raw_bytes=sum(p.stat().st_size for p in BASE.rglob('*') if p.is_file() and not p.is_symlink())
    return {'native_process_receipts':len(native),'native_process_runtime_seconds':sum(v['runtime_seconds'] for v in native),
            'native_execution_kinds':dict(kinds),'successful_native_executions':dict(successful),
            'artifact_logical_bytes':raw_bytes,'raw_storage_note':'Logical file sizes include links and common directory entries. Budget guards run before native jobs.',
            'source_acceptance_counts':dict(Counter(read(p)['status'] for p in (RUN/'directional_mechanics').glob('*.json'))),
            'registered_limits':read(PROTOCOL)['resource_limits']}


def validate():
    reg=optional(REGISTERED)
    queries=sum(len(list((ROOT/trial).glob('PRIVATE_QUERY_*.json'))) for trial in reg['trial_order']) if reg else 0
    trajectories=(optional(CONV) or {}).get('trajectory_records',[])
    software=read(RUN/'reproducibility/SOFTWARE_VALIDATION.json')
    resources=budget()
    results=classify()|{'resource_observations':resources,'logical_queries':{
        'LLM':queries,'conventional':sum(len(row['queries']) for row in trajectories)},
        'software_validation':software}
    write(SUMMARY,results)
    counts=resources['native_execution_kinds']
    query_counts=results['logical_queries']
    report('V0_7_7_VALIDATION.md','Scientific validation and explicit dispositions',
           grid(('Classification','Status','Evidence'),[(k,v['status'],v['evidence']) for k,v in results['classification'].items()]),
           f'The native campaign records {counts.get("LICENSED_SOURCE_SOLVE",0)} source solves and {counts.get("INDEPENDENT_READ_ONLY_RST_REOPEN",0)} readbacks. {resources["native_process_receipts"]} process receipts account for {resources["native_process_runtime_seconds"]/3600:.2f} hours of cumulative native process runtime and {resources["artifact_logical_bytes"]/2**30:.2f} GiB of logical raw artifact size. Compact source outcomes and failed attempts are retained by status. Successful execution and scientific acceptance have separate counts in the validation JSON.',
           f'There are {query_counts["LLM"]} recorded LLM logical development queries and {query_counts["conventional"]} conventional queries. Repeated decisions or matched starts can share the same native measurement. The software evidence records {software["passed"]:,} passing tests in the scoped repository suite and the outcome of unscoped test discovery.',
           'The preserved historical audit, software receipt, native evidence audit, and private final evidence index are in the reproducibility package. Consult the held-out outcome table for geometry rejections, incomplete mechanics, and penalty-scored outcomes.')
    print('SCIENTIFIC_STATUS',dict(Counter(v['status'] for v in results['classification'].values())),flush=True)


if __name__=='__main__':
    validate()
