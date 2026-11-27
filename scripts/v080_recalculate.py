"""Independent manuscript arithmetic from frozen attempt and response records."""
from __future__ import annotations

import argparse
import csv
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'experiments/pipeline_v0.8.0/run_001'
OUT = RUN / 'independent_recalculations'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def table(path):
    with path.open(encoding='utf-8-sig', newline='') as source:
        return list(csv.DictReader(source))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n', encoding='utf-8', newline='\n')


def campaign(version):
    parent = ROOT / f'experiments/pipeline_v0.7.{version}'
    return parent / ('run_001' if version else 'run_002_real_microscopy')


def close(value, reported, tolerance=1e-9):
    if abs(value - reported) > tolerance:
        raise ValueError(f'Observed {value}; registered {reported}; tolerance {tolerance}')


def truth(value):
    return value is True or value == 'True'


def grouped(rows, fields):
    partitions = defaultdict(list)
    for row in rows:
        partitions[tuple(row[k] for k in fields)].append(row)
    return partitions


def capped(error, cap=.10):
    return cap if error is None else min(cap, error)


def pair_test(effects):
    observed = abs(mean(effects))
    orbit = [abs(mean([v * sign for v, sign in zip(effects, signs, strict=True)]))
             for signs in itertools.product((-1, 1), repeat=len(effects))]
    return {'mean': mean(effects), 'p': sum(x >= observed - 1e-13 for x in orbit) / len(orbit),
            'pairs': list(effects), 'assignments': len(orbit)}


def xy(x, y, ref_x, ref_y):
    directional = [abs(value / ref - 1) for value, ref in ((x, ref_x), (y, ref_y))]
    return mean(directional), max(directional)


def pilot():
    rows = [r for r in read(campaign(0) / 'analysis/SCRIPT_LEVEL_COMPARISON.json') if r['partition'] == 'held']
    result = {}
    for (family, cond, rev), members in grouped(rows, ('family','condition','revision')).items():
        result[f'{family}_{cond}_{rev}'] = {
            'scripts': len(members), 'visible': mean(r['visible_error_mean'] for r in members),
            'withheld': mean(r['hidden_error_mean'] for r in members),
            'valid': sum(r['valid_outputs'] for r in members),
            'attempts': sum(r['requested_seeds'] for r in members)}
    return {'initial': len({r['trial_id'] for r in rows if r['revision'] == 0}),
            'replies': len(rows), 'conditions': result}


def mechanics_baseline():
    rows = table(campaign(1) / 'summary/MECHANICAL_RESPONSE.csv')
    values = {}
    for (name,), members in grouped(rows, ('specimen_id',)).items():
        if len(members) != 5:
            continue
        x, y = ([float(r[k]) for r in members] for k in ('strain','nominal_stress_MPa'))
        xbar, ybar = mean(x), mean(y)
        values[name] = {'modulus_MPa': sum((a-xbar)*(b-ybar) for a,b in zip(x,y,strict=True)) /
                        sum((a-xbar)**2 for a in x),
                        'checkpoints': len(x), 'max_relative_reaction_residual': max(
                            abs(float(r['top_reaction_N']) + float(r['bottom_reaction_N'])) /
                            abs(float(r['top_reaction_N'])) for r in members),
                        'max_relative_energy_residual': max(abs(float(r['elastic_energy_Nmm']) -
                            float(r['strain'])*float(r['nominal_stress_MPa'])/2) /
                            float(r['elastic_energy_Nmm']) for r in members)}
    return values


def drift_and_pilot_feedback():
    root = campaign(2) / 'optimization_analysis'
    rows = [r for r in table(root / 'HELDOUT_RESULTS.csv') if r['apparent_modulus_MPa']]
    baseline = {r['seed']: float(r['apparent_modulus_MPa']) for r in rows if r['condition'] == 'BASE'}
    gains = {arm: mean(mean(float(r['apparent_modulus_MPa']) / baseline[r['seed']] - 1 for r in records)
                      for _, records in grouped([r for r in rows if r['condition'] == arm], ('trial_id',)).items())
             for arm in ('MF','NF')}
    for arm in gains:
        close(gains[arm], read(root / 'MF_VERSUS_NF.json')['arms'][arm]['mean_script_gain'])
    data = read(campaign(3) / 'summary/FINAL_SCIENTIFIC_STATUS.json')
    source = campaign(4) / 'target_property_analysis'
    historical = read(source / 'IF_VERSUS_NF.json')
    rows = [r for r in table(source / 'HELDOUT_RESULTS.csv') if r['mesh_level'] == '1']
    target = mean(float(r['apparent_modulus_MPa']) / (1 + float(r['signed_target_error']))
                  for r in rows if r['apparent_modulus_MPa'] and r['signed_target_error'])
    by = {k: mean(abs(float(r['apparent_modulus_MPa']) / target - 1)
                for r in group if r['apparent_modulus_MPa']) for k, group in grouped(rows, ('arm','trial_id','revision')).items()}
    p4 = {}
    for arm in ('IF','NF'):
        trials = sorted({k[1] for k in by if k[0] == arm})
        improvements = {t: by[arm,t,'0'] - by[arm,t,'1'] for t in trials}
        final = mean(by[arm,t,'1'] for t in trials)
        close(final, historical['arms'][arm]['revised_script_errors']['mean'])
        p4[arm] = {'initial': mean(by[arm,t,'0'] for t in trials), 'final': final,
                   'improvement': mean(improvements.values()), 'changes': improvements}
    return gains, {'heldout': data['heldout_outputs'], 'target': data['target_MPa'],
                   'reason': data['registered_stop_reason']}, p4


def randomized_p3():
    base = campaign(5)
    root = base / 'script_level_analysis'
    rows = table(root / 'HELDOUT_ATTEMPTS.csv')
    assignment = read(base / 'assignment/MATCHED_ASSIGNMENT_FROZEN.json')
    pairs = table(root / 'MATCHED_PAIR_OUTCOMES.csv')
    assert {(r['IF'],r['NF']) for r in pairs} == {(r['IF'],r['NF']) for r in assignment['pairs']}
    results = {}
    for level in (1,2):
        cohort = [r for r in rows if int(r['mesh_level']) == level]
        if level == 1:
            cohorts = {'main': cohort, 'matched': [r for r in cohort if int(r['seed']) in (7100,7101,7102)]}
        else:
            cohorts = {'matched': cohort}
        for scope, records in cohorts.items():
            for cap in ((.05,.1,.2) if scope == 'main' else (.1,)):
                values = {}
                for key, slots in grouped(records, ('trial_id','revision')).items():
                    errors = [abs(float(r['apparent_modulus_MPa']) / 1640 - 1)
                              if truth(r['mechanical_accepted']) else None for r in slots]
                    values[key] = mean(capped(v, cap) for v in errors)
                trial_change = {t: values[t,'0']-values[t,'1'] for t in {k[0] for k in values}}
                effect = [trial_change[r['IF']] - trial_change[r['NF']] for r in pairs]
                if level == 1 and scope == 'main' and cap == .1:
                    for computed, historical in zip(effect, pairs, strict=True):
                        close(computed, float(historical['pair_effect']))
                results[f'H{level}_{scope}_{cap}'] = pair_test(effect) | {
                    'attempts': len(records), 'accepted': sum(truth(r['mechanical_accepted']) for r in records),
                    'changes': {arm: mean(trial_change[r[arm]] for r in pairs) for arm in ('IF','NF')}}
    return results


def catalog_trials(version):
    base = campaign(version)
    if version == 6:
        rows = table(base/'analysis/TRAJECTORY_TABLE.csv')
        pairs = read(base/'assignment/MATCHED_ASSIGNMENT_FROZEN.json')['pairs']
        cohorts = read(base/'heldout_evaluation/COHORTS.json')['heldout_cohorts']
        target_key = 'target'
        target_value = {'A':1640, 'B':1740}
        method_key, start_key, final_key = 'method','initial','final'

        def loss(config, target):
            outcomes = cohorts[config]['attempts']
            return mean(capped(abs(r['apparent_modulus_MPa']/target_value[target]-1)
                         if r.get('apparent_modulus_MPa') is not None else None) for r in outcomes)
    else:
        path = base / 'reproducibility/tables'
        rows = table(path/'HELDOUT_TASK_OUTCOMES.csv')
        pairs = table(path/'MATCHED_FEEDBACK_EFFECTS.csv')
        cohorts = grouped(table(path/'HELDOUT_MECHANICAL_RESPONSES.csv'), ('configuration',))
        target_key, method_key = 'task','method'
        start_key, final_key = 'init_configuration','final_configuration'

        def loss(config, target):
            outcomes = cohorts[config,]
            return mean(capped((abs(float(r['E_y_MPa'])/2078-1) if target == 'T1'
                         else xy(float(r['E_x_MPa']),float(r['E_y_MPa']),2063,2078)[0])
                         if truth(r['complete']) else None) for r in outcomes)
    changes, shares = {}, []
    for r in rows:
        task = r[target_key]
        before, after = loss(r[start_key], task), loss(r[final_key], task)
        predicted = float(r['heldout_final_loss' if version == 6 else 'final_loss'])
        close(after, predicted)
        changes[r['trial_id'],r[method_key]] = (task, before-after)
        shares.append({'target':task, 'method':r[method_key], 'final_loss':after, 'configuration':r[final_key]})
    by_task = defaultdict(list)
    for r in pairs:
        group, informative = changes[r['IF'],'IF']
        _, control = changes[r['NF'],'NF']
        by_task[group].append(informative-control)
    return {'overall': pair_test([x for effects in by_task.values() for x in effects]),
            'by_task': {k:pair_test(v) for k,v in by_task.items()},
            'losses': {'_'.join(k): mean(x['final_loss'] for x in values)
                       for k,values in grouped(shares, ('target','method')).items()},
            'trajectories': len(rows)}


def external():
    path = campaign(8) / 'reproducibility/tables'
    rows = table(path/'HELDOUT_STRUCTURAL_OUTCOMES.csv')
    by_field = {'_'.join(key): mean(r['strict_loss'] for r in case)
                for key,case in grouped([r | {'strict_loss':float(r['strict_loss'])} for r in rows],
                                        ('field','condition')).items()}
    fields = sorted({r['field'] for r in rows})
    impact = {f:by_field[f+'_B']-by_field[f+'_C'] for f in fields}
    mechanical = table(path/'GENERATED_MECHANICS.csv')
    normalized = []
    for r in mechanical:
        if truth(r['complete']):
            a,b = json.loads(r['modulus_MPa']), json.loads(r['reference_modulus_MPa'])
            loss, max_dir = xy(a['X'],a['Y'],b['X'],b['Y'])
            close(loss,float(r['joint_error']))
        else:
            loss,max_dir = None,1.
        normalized.append(r | {'error':loss, 'hit':max_dir<=.02})
    econ = {key: mean(capped(r['error']) for r in items)
            for key,items in grouped(normalized, ('field','condition')).items()}
    meshes = table(path/'NUMERICAL_VERIFICATION.csv')
    return {'by_field':by_field, 'contrasts':impact, 'mean':mean(impact.values()),
            'omit_02':mean(v for f,v in impact.items() if not f.endswith('02')),
            'mech_complete':sum(r['error'] is not None for r in normalized), 'mech_slots':len(normalized),
            'hits':dict(Counter(r['condition'] for r in normalized if r['hit'])),
            'B_minus_C_joint':mean(econ[f,'B']-econ[f,'C'] for f in fields),
            'H2_H3_joint_max':max(float(r['absolute_joint_error_shift']) for r in meshes
                                  if r['level']=='3' and r['absolute_joint_error_shift']),
            'references':table(path/'REFERENCE_MECHANICS.csv')}


def grouped_predictions():
    model = campaign(9)/'grouped_model_validation'
    plan = read(model/'GROUPED_PLAN_FROZEN.json')
    fit = read(model/'GROUPED_MODEL_RESULTS.json')
    rows = read(campaign(9)/'mechanical_training_data/DISCOVERY_H2_DATASET.json')['rows']
    references = {r['field']:r for r in rows if r['representation']=='REF'}
    cultures = sorted({r['group'] for r in rows})
    result = {}
    for mode in ('M1','M2','M4'):
        cols = plan['models'][mode]
        samples = [r for r in rows if r['representation']!='REF']
        x = np.asarray([[r['features'][c]-references[r['field']]['features'][c]
                         if r['features'][c] is not None and references[r['field']]['features'][c] is not None
                         else 0 for c in cols] for r in samples])
        y = np.asarray([[r['properties'][axis]/references[r['field']]['properties'][axis]-1
                         for axis in 'XY'] for r in samples])
        tags = np.asarray([r['group'] for r in samples])
        ma = {}
        for group in cultures:
            test = tags == group
            train_tags = Counter(tags[~test])
            sw = np.sqrt([1/(len(train_tags)*train_tags[g]) for g in tags[~test]])
            scales = np.linalg.norm(x[~test] * sw[:,None],axis=0)
            scales[scales<1e-10] = 1
            lhs = np.vstack((x[~test] / scales * sw[:,None], np.sqrt(plan['alpha'])*np.eye(len(cols))))
            rhs = np.vstack((y[~test]*sw[:,None], np.zeros((len(cols),2))))
            coefficients = np.linalg.lstsq(lhs,rhs,rcond=None)[0]
            ma[group] = float(np.abs(x[test] / scales @ coefficients - y[test]).mean())
            quoted = next(r['mean_joint_MAE'] for r in fit['scores'] if r['endpoint']=='relative'
                          and r['model']==mode and r['group']==group and not r['omit_F1_EXT_02'])
            close(ma[group],quoted)
        result[mode] = mean(ma.values())
    return result


def hybrid():
    base = campaign(9)
    a = read(base/'mechanism_ablations/ABLATION_OUTCOMES.json')['observations']
    f = [r for r in a if r['field']=='F1_EXT_02']
    metrics = {m:mean(r['strict_loss'] for r in f if r['method']==m)
               for m in ('ORIGINAL','RANGE_2','COMBINED','COMBINED_6')}
    active = read(base/'mechanism_ablations/native/DISCOVERY_NATIVE_RESULTS.json')['observations']
    out = []
    for r in active:
        loss,_ = xy(r['Ex_MPa'],r['Ey_MPa'],r['reference_Ex_MPa'],r['reference_Ey_MPa'])
        close(loss,r['joint_error'])
        out.append({k:r[k] for k in ('field','arm','mesh','seed','strict_loss')}|{'error':loss})
    prospective = read(base/'generated_mechanics/RESULTS.json')
    obs = []
    for r in prospective['outcomes']:
        loss,max_dir = xy(r['Ex_MPa'],r['Ey_MPa'],r['reference_Ex_MPa'],r['reference_Ey_MPa'])
        close(loss,r['joint_error'])
        obs.append({'method':r['method'],'field':r['field'],'geometry':r['key'],
                    'error':loss,'max_directional_error':max_dir,'strict':r['new_withheld_loss']})
    losses = [r['error'] for r in obs]
    selection = read(base/'calibration_methods/confirmation/SELECTIONS_FROZEN.json')['selections']
    outcomes = {(r['field'],r['method']):r['geometry'] for r in obs}
    for field, decisions in selection.items():
        for rep in ('R0','R1'):
            assert decisions[rep+'_O0']['candidate']==decisions[rep+'_O2']['candidate']
            assert not decisions[rep+'_O0']['flags'].get('ranked_void')
        if (field,'DIRECT') in outcomes:
            assert outcomes[field,'DIRECT']==outcomes[field,'R0_O0']
    return {'discovery_strict':metrics, 'active':out, 'predictions':grouped_predictions(),
            'prospective_rows':obs,'prospective':{'slots':len(obs),'unique_geometry':len(set(outcomes.values())),
            'mean':mean(losses),'median':median(losses),'max':max(losses),'min':min(losses),
            'within2':sum(r['max_directional_error']<=.02 for r in obs),
            'within1':sum(r['max_directional_error']<=.01 for r in obs),'saturated':sum(v>=.1 for v in losses)},
            'primary_paired_mesh':{m:prospective['refinement']['R0_O0'][m]['joint_error'] for m in ('H2','H3')}}


def execute():
    gain, stop, feedback = drift_and_pilot_feedback()
    results = {'v070':pilot(), 'v071':mechanics_baseline(), 'v072':gain, 'v073':stop,
               'v074':feedback, 'v075':randomized_p3(), 'v076':catalog_trials(6),
               'v077':catalog_trials(7),'v078':external(),'v079':hybrid()}
    write(OUT/'RECALCULATED.json', results)
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    results = execute()
    print('Independently recalculated', ', '.join(results))
