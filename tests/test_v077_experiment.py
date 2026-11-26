"""Scientific scoring and design-process regression fixtures, separate from evidence."""
from collections import Counter

import pytest

from scripts.v070_protocol import read,write
from scripts.v077_analysis import exact_test,nondominated
from scripts.v077_mechanics import CATALOG
from scripts.v077_optimizers import METHODS,run_trajectory
from scripts.v077_targets import scores
from scripts import v077_trials
from scripts.v077_trials import chronology_confirmed,feedback_payload,pair_plan,parse,scheduled_trials

TARGET={'T_y_MPa':2000,'objectives':{'T1':{'weights':[1]},
        'T2':{'weights':[.5,.5],'T_x_MPa':2100},
        'T3':{'weights':[.5,.5],'S_limit':1.4}}}


def measurement(ey=2000,ex=2100,s=1.4,complete=True):
    return {'seed':-5,'complete':complete,'E_y_MPa':ey,'E_x_MPa':ex,'S_y':s,
            'S_y_diagnostics':{'90':.9*s,'95':s,'99':1.1*s} if s is not None else {}}


def test_task_losses_and_common_complete_attempts():
    y=measurement(1960,2142,1.47)
    failed=measurement(None,None,None,False)
    data={'trials':[y,failed]}
    t=[scores(data,k,TARGET) for k in ('T1','T2','T3')]
    assert t[0]['mean_loss']==pytest.approx(.06)
    assert t[1]['mean_loss']==pytest.approx(.06)
    assert t[2]['mean_loss']==pytest.approx(.0675)
    assert [v['hits_2'] for v in t]==[1,1,0]
    good={'trials':[measurement(s=1.3)]}
    assert scores(good,'T3',TARGET)['mean_loss']==0
    assert scores({'trials':[failed]},'T2',TARGET,cap=.05)['mean_loss']==.05


def test_exact_response_protocol_and_no_wrong_task_fields():
    original='{"configuration_id":"F00","rationale":"Use the reference-like packing.","expected_change":{"vertical_modulus":"uncertain"}}'
    assert parse(original,'T1',{'F00'})[1]=='VALID'
    assert parse(original,'T2',{'F00'})[1]=='INVALID_EXPECTED_CHANGE'
    assert parse(original+original,'T1',{'F00'})[1]=='INVALID_JSON'
    assert parse(original.replace('packing','packing or F01'),'T1',{'F00','F01'})[1]=='AMBIGUOUS_CHOICE'
    assert parse(original.replace('"configuration_id"','"rationale":"Extra","configuration_id"'),'T1',{'F00'})[1]=='INVALID_JSON'


def test_feedback_payload_has_only_own_task_response_components():
    data={'trials':[measurement(1980,2140,1.45)]}
    expect={'T1':{'E_y_MPa'},'T2':{'E_y_MPa','E_x_MPa'},'T3':{'E_y_MPa','S_y'}}
    for k,fields in expect.items():
        packet=feedback_payload(k,data,TARGET)
        assert set(packet['component_summaries'])==fields
        row=packet['measured_cohort_in_registered_order'][0]
        assert set(row)&{'E_y_MPa','E_x_MPa','S_y'}==fields
        assert 'seed' not in row


def test_every_conventional_policy_has_four_distinct_queries():
    entries=read(CATALOG)['entries']
    for task in TARGET['objectives']:
        for method in METHODS:
            order=[]
            keys={'T1':{'E_y_MPa':2010},'T2':{'E_y_MPa':2010,'E_x_MPa':2080},
                  'T3':{'E_y_MPa':2010,'S_y':1.35}}
            def measured(name):
                assert name in entries and name not in order
                order.append(name)
                return {'loss':.01,'mean_properties':keys[task]}
            result=run_trajectory(method,task,'trial_7','F00',measured,entries,TARGET)
            assert order==result['decisions'][:4]
            assert result['logical_queries']==4 and result['decisions'][-1] in entries


def test_pair_assignment_and_task_dependence_exact_randomization():
    record={f'{t}_{i}':{'task':t,'initial':'F00' if i<2 else 'F01',
            'loss':i/10,'structural':4,'complete':4} for t in TARGET['objectives'] for i in range(4)}
    p=pair_plan(record,TARGET['objectives'],77171)
    assert len(p)==6 and all(r['same_start'] for r in p)
    assert Counter(r['task'] for r in p)=={'T1':2,'T2':2,'T3':2}
    assert p==pair_plan(dict(reversed(list(record.items()))),TARGET['objectives'],77171)
    p=[{'task':t,'effect':value} for t,value in zip(TARGET['objectives'],(.01,.03,.05))]
    contrast=exact_test(p,{'T1':-1,'T2':.5,'T3':.5})
    assert contrast['estimate']==pytest.approx(.03)
    assert contrast['assignments_considered']==8
    assert exact_test(p[:2],{'T1':-1,'T2':.5,'T3':.5})['estimate'] is None
    assert nondominated({'A':[1.,3.],'B':[2.,2.],'C':[2.,3.]})==['A','B']


def test_virtualized_history_requires_exact_prior_displayed_suffix(tmp_path,monkeypatch):
    monkeypatch.setattr(v077_trials,'TRANSCRIPT',tmp_path)
    trial='V077_T1_01'
    for i in range(1,5):
        write(tmp_path/trial/f'TURN_{i}.json',{'response_text':f'Answer {i}','submitted_prompt_sha256':f'hash{i}'})
    shown={'visible_user_turns':2,'visible_assistant_turns':2,
           'prior_visible_suffix':[{'response_text':'Answer 4','prompt_sha256':'hash4'}]}
    assert chronology_confirmed(shown,trial,5)
    assert not chronology_confirmed(shown,trial,4)
    assert not chronology_confirmed({**shown,'visible_assistant_turns':1},trial,5)
    assert not chronology_confirmed(shown,trial,6)


def test_continuations_interleave_task_and_randomized_pair_arm(tmp_path,monkeypatch):
    assignment=tmp_path/'assignment.json'
    monkeypatch.setattr(v077_trials,'ASSIGN',assignment)
    pairs=[{'task':t,'IF':f'{t}_IF','NF':f'{t}_NF'} for t in ('T1','T2','T3')]
    write(assignment,{'pairs':pairs})
    reg={'pairs_per_task':1,'trial_order':['first','second']}
    assert scheduled_trials(reg,1)==['first','second']
    assert scheduled_trials(reg,2)==[p[a] for a in ('IF','NF') for p in pairs]
    assert scheduled_trials(reg,3)==[p[a] for a in ('NF','IF') for p in pairs]
