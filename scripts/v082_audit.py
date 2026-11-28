"""Recalculate the disputed historical effects without modifying previous releases."""
from hashlib import sha256
from math import fsum
from pathlib import Path
from statistics import mean, stdev

import numpy as np

from scripts.v079_discovery import csv_write
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, catalog_trials, read, table, write
from scripts.v081_native import RUN as OLD
from scripts.v081_reanalysis import p3_failures
from scripts.v081_results import paired
from scripts.v082_native import RUN

AUDIT=RUN/'reconciliation'


def figure9():
    original=table(OLD/'manuscript_figures/MECHANISM_PAIRS.csv')
    raw=read(OLD/'multiseed_mechanism/NATIVE_RESULTS.json')['observations']
    by={(r['field'],r['seed'],r['arm']):r for r in raw}
    observation=[]
    for row in original:
        field,seed=row['field'],int(row['seed'])
        a,b=(by[field,seed,arm] for arm in ('ORIGINAL','RANKED_VOID'))
        error=lambda r: mean(abs(r[p+'_MPa']/r['reference_'+p+'_MPa']-1.) for p in ('Ex','Ey'))
        en,er=error(a),error(b)
        pos=100*(min(.10,en)-min(.10,er))
        assert np.isclose(pos,100*float(row['mechanical_delta']),rtol=0,atol=1e-12)
        observation.append({'field':field,'seed':seed,'neutral_error_pct':100*en,'ranked_error_pct':100*er,
            'neutral_capped_pct':100*min(.10,en),'ranked_capped_pct':100*min(.10,er),
            'plotted_effect_pp':pos,'uncapped_effect_pp':100*(en-er),'cap_active':max(en,er)>.10,
            'old_selected_case_inclusive':seed==11000})
    summary={}
    for field in sorted({r['field'] for r in observation}):
        match=[r for r in observation if r['field']==field]
        values=[r['plotted_effect_pp'] for r in match]
        summary[field]={'pairs':len(values),'mean_pp':mean(values),'sd_pp':stdev(values),
                         'positive':sum(x>0 for x in values),'negative':sum(x<0 for x in values)}
    csv_write(AUDIT/'FIGURE9_OFFSETS.csv',observation)
    return summary


def independent_streams():
    raw=read(OLD/'rng_stream_controls/GEOMETRY.json')['observations']
    pixel=read(OLD/'rng_stream_controls/PIXEL_CONTRASTS.json')['observations']
    comparison=[]
    for p in pixel:
        if p['method'] not in ('OVERALL','INDEPENDENT'):
            continue
        scope=p['method']
        r=[d for d in raw if (d['field'],d['seed'])==(p['field'],p['seed']) and d['arm'].startswith(scope+'_')]
        a,b=sorted(r,key=lambda d:d['arm'])
        comparison.append(p | {'generated_both':bool(a['array'] and b['array']),
             'eligible_both':a['eligible'] and b['eligible'], 'measured_native':False,
             'visible_delta_all_attempt':a['visible_loss']-b['visible_loss'],
             'strict_delta_all_attempt':a['strict_loss']-b['strict_loss'],
             'strict_delta_complete':a['strict_loss']-b['strict_loss'] if a['eligible'] and b['eligible'] else None,
             'visible_delta_complete':a['visible_loss']-b['visible_loss'] if a['eligible'] and b['eligible'] else None,
             'neutral_failures':a['failures'],'ranked_failures':b['failures'],'runtime_seconds':None})
    summary=[]
    for key in sorted({(r['field'],r['method']) for r in comparison}):
        rr=[r for r in comparison if (r['field'],r['method'])==key]
        subset=[r for r in rr if r['eligible_both']]
        masks=[r['fiber_hamming'] for r in rr if r.get('fiber_hamming') is not None]
        summary.append({'field':key[0],'method':key[1],'registered_pairs':len(rr),
                        'generated_pairs':sum(r['generated_both'] for r in rr),'eligible_pairs':len(subset),
                        'native_pairs':0,'mean_visible_delta_all_attempt':mean(r['visible_delta_all_attempt'] for r in rr),
                        'mean_strict_delta_all_attempt':mean(r['strict_delta_all_attempt'] for r in rr),
                        'mean_visible_delta_complete':mean(r['visible_delta_complete'] for r in subset) if subset else None,
                        'mean_strict_delta_complete':mean(r['strict_delta_complete'] for r in subset) if subset else None,
                        'fiber_hamming_minimum':min(masks) if masks else None,'fiber_hamming_maximum':max(masks) if masks else None,
                        'pixel_denominator':256**2,'runtime_disposition':'NOT_CAPTURED_IN_ARCHIVED_RUN'})
    csv_write(AUDIT/'RNG_SLOT_EFFECTS.csv',comparison)
    csv_write(AUDIT/'RNG_SUMMARY.csv',summary)
    return summary


def catalog_pair_rows():
    results=[]
    for version in (6,7):
        root=campaign(version)
        if version==6:
            trials=table(root/'analysis/TRAJECTORY_TABLE.csv')
            pairs=read(root/'assignment/MATCHED_ASSIGNMENT_FROZEN.json')['pairs']
            task,before,after='target','heldout_initial_loss','heldout_final_loss'
        else:
            directory=root/'reproducibility/tables'
            trials=table(directory/'HELDOUT_TASK_OUTCOMES.csv')
            pairs=table(directory/'MATCHED_FEEDBACK_EFFECTS.csv')
            task,before,after='task','initial_loss','final_loss'
        named={(r['trial_id'],r['method']):r for r in trials}
        effects={}
        for pair in pairs:
            a,b=(named[pair[arm],arm] for arm in ('IF','NF'))
            assert a[task]==b[task]==pair[task]
            i,f,j,g=(float(r[k]) for r in (a,b) for k in (before,after))
            effect=(i-f)-(j-g)
            effects.setdefault(pair[task],[]).append(effect)
            results.append({'study':f'v0.7.{version}','task':pair[task],'pair':pair['pair_id'],
                'mesh':2,'scope':'catalog','cap':.1,'IF_initial':i,'IF_final':f,'NF_initial':j,
                'NF_final':g,'paired_improvement':effect,'tie':abs(effect)<=1e-12,
                'accepted_clipping_contribution':None,'failure_contribution':None})
        actual=catalog_trials(version)['by_task']
        assert set(actual)==set(effects)
        for name,values in effects.items():
            assert np.allclose(values,actual[name]['pairs'],atol=1e-12,rtol=0),name
    return results


def statistics():
    failures,decomposition,pair_rows=p3_failures()
    pairs=pair_rows+catalog_pair_rows()
    csv_write(AUDIT/'PAIR_EFFECTS.csv',pairs)
    csv_write(AUDIT/'CONDITIONAL_COUNTS.csv',[r|{'acceptance_fraction':r['complete']/r['total'],
        'unconditional_uncapped_mean':r['uncapped_complete_mean']*r['complete']/r['total']} for r in failures])
    csv_write(AUDIT/'CAP_DECOMPOSITION.csv',decomposition)
    models=read(campaign(9)/'grouped_model_validation/GROUPED_MODEL_RESULTS.json')
    m2=[r for r in models['scores'] if r['endpoint']=='relative' and r['model']=='M2' and not r['omit_F1_EXT_02']]
    value=100*mean(r['mean_joint_MAE'] for r in m2)
    fallback=table(OLD/'statistical_reanalysis/RIDGE_FALLBACK.csv')
    csv_write(AUDIT/'FALLBACK_DENOMINATORS.csv',fallback)
    return {'unrounded_M2_equal_group_MAE_pp':value,
        'rounded_M2_equal_group_MAE_pp':f'{value:.3f}', 'source_M2_fold_averages':m2,
        'tolerance':'Full-precision normalized statistic; see exact frozen implementations by study.',
        'count_of_pair_rows':len(pairs)}


def main():
    summary={'figure9':figure9(),'rng':independent_streams(),'statistics':statistics(),
             'old_figure_sha256':sha(ROOT/'manuscript/v0.8.1/figures/fig9.pdf'),
             'old_porous_status':read(OLD/'prospective_porous_fields/FIELDS_FROZEN.json')['status']}
    write(AUDIT/'AUDIT.json',summary)
    for name in ('figure9','rng','statistics'):
        print(name,summary[name],flush=True)


if __name__=='__main__':
    main()
