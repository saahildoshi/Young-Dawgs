"""Aggregate registered v0.8.1 outcomes and write publication tables."""
import csv
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean, median, stdev

import numpy as np

from scripts.v079_discovery import csv_write
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, read, table, write
from scripts.v081_native import RUN, RAW

PAPER=ROOT/'manuscript/v0.8.1'
PROSE=PAPER/'sections/followup_results.tex'
FOR_PAPER=RUN/'manuscript_figures/MEASUREMENT_SUMMARY.json'


def records(stage, filename='NATIVE_RESULTS.json'):
    path=RUN/stage/filename
    return read(path)['observations'] if path.is_file() else []


def group(rows,key):
    by=defaultdict(list)
    for row in rows:
        by[key(row)].append(row)
    return by


def baseline():
    out=[]
    for field,rows in sorted(group(records('visible_exchange_baseline','GEOMETRY.json'),lambda row:row['field']).items()):
        arrays=[]
        for row in rows:
            source=ROOT/row['array']
            assert sha(source)==row['sha256']
            arrays.append(np.load(source,allow_pickle=False))
        hamming=min((float(np.mean(x!=y)) for x,y in combinations(arrays,2)),default=None)
        out.append({'field':field,'slots':len(rows),'accepted':sum(r['eligible'] for r in rows),
                    'strict_loss':mean(r['strict_loss'] for r in rows),'visible':mean(r['visible_loss'] for r in rows),
                    'minimum_pairwise_hamming':hamming,'seconds':mean(r['seconds'] for r in rows),
                    'mechanical':next((r['joint_error'] for r in records('visible_exchange_baseline')
                                        if r['field']==field),None)})
    return out


def paired(rows,arms=('ORIGINAL','RANKED_VOID')):
    results=[]
    for (field,seed,mesh),rr in sorted(group(rows,lambda x:(x['field'],x['seed'],x['mesh'])).items()):
        arms_index={r['arm']:r for r in rr}
        if not all(k in arms_index for k in arms):
            continue
        a,b=(arms_index[k] for k in arms)
        results.append({'field':field,'seed':seed,'mesh':mesh,
            'original_complete':a['complete'],'active_complete':b['complete'],
            'original_error':a['joint_error'],'active_error':b['joint_error'],
            'original_structure':a['strict_loss'],'active_structure':b['strict_loss'],
            'mechanical_delta':a['loss_by_cap']['0.1']-b['loss_by_cap']['0.1'],
            'complete_delta':a['joint_error']-b['joint_error'] if a['complete'] and b['complete'] else None,
            'structural_delta':a['strict_loss']-b['strict_loss'],
            'original_hit2':a['joint_hit_2'],'active_hit2':b['joint_hit_2'],
            'directions_original':a['direction_status'],'directions_active':b['direction_status']})
    return results


def pair_summary(rows):
    output=[]
    for field, observations in sorted(group(rows,lambda r:r['field']).items()):
        vals=[p['mechanical_delta'] for p in observations]
        complete=[p['complete_delta'] for p in observations if p['complete_delta'] is not None]
        output.append({'field':field,'pairs':len(vals),'complete_pairs':len(complete),
                      'mean_delta':mean(vals),'median_delta':median(vals),'sd_delta':stdev(vals) if len(vals)>1 else None,
                      'active_favorable':sum(v>0 for v in vals),'neutral_favorable':sum(v<0 for v in vals),'ties':vals.count(0),
                      'complete_mean':mean(complete) if complete else None,
                      'mean_structural_delta':mean(r['structural_delta'] for r in observations),
                      'original_hits':sum(r['original_hit2'] for r in observations),
                      'active_hits':sum(r['active_hit2'] for r in observations)})
    return output


def summary():
    ext=records('extended_calibration_mechanics')
    extended={key:mean(r['loss_by_cap']['0.1'] for r in rows) for key,rows in group(ext,lambda r:r['field']).items()}
    past=table(campaign(8)/'reproducibility/tables/GENERATED_MECHANICS.csv')
    comparisons=[]
    for field,rows in group(ext,lambda r:r['field']).items():
        seeds={str(r['seed']) for r in rows}
        row={'field':field,'seeds':sorted(map(int,seeds)),'extended':extended[field],
             'complete':sum(r['complete'] for r in rows),'slots':len(rows)}
        for arm in ('A','B','C'):
            ref=[float(r['cap10_loss']) for r in past if r['field']==field and r['condition']==arm and r['seed'] in seeds]
            row[arm]=mean(ref) if ref else None
        comparisons.append(row)
    mechanics=paired(records('multiseed_mechanism'))
    fixed=records('fixed_fiber_counterfactuals')
    paired_fixed=paired(fixed,('FIXED_NEUTRAL','FIXED_RANKED_GATED'))
    strain=paired(records('constitutive_sensitivity'))
    refine=paired(records('mesh_verification'))
    return {'extended':extended,'extended_same_seed':comparisons,'baseline':baseline(),
            'mechanism_pairs':mechanics,'mechanism_summary':pair_summary(mechanics),
            'fixed':fixed,'fixed_pairs':paired_fixed,'strain_pairs':strain,'H3_pairs':refine,
            'prospective':read(RUN/'prospective_porous_fields/FIELDS_FROZEN.json')['status']}


def numbers(x, pct=False):
    return (f'{100*x:.3f}' if pct else f'{x:.3f}') if x is not None else '--'


def ext_table(result):
    source=table(campaign(8)/'reproducibility/tables/FIELD_COMPARISONS.csv')
    rows=[]
    for field,values in sorted(group(source,lambda r:r['field']).items()):
        obs={r['condition']:r for r in values}
        ext=result['extended'].get(field)
        cells=[field.replace('_',r'\_')]+[f"{float(obs[c]['structural_loss']):.3f}" for c in ('A','B','C','B_EXTENDED')]
        cells.extend(f"{100*float(obs[c]['mechanical_loss']):.3f}" for c in ('A','B','C'))
        cells.append(numbers(ext,True))
        rows.append(' & '.join(cells)+r' \\')
    text=r"""\begin{table}[tbp]\centering\small
\caption{F1 external fields. Structural entries are strict loss. Mechanical entries are capped mean joint error in percent. Extended calibration mechanics use four registered seeds for F1\_EXT\_02 and the first two for the other fields. The original A, B, and C columns retain their historical denominators. Same-seed comparisons accompany the release.}
\label{tab:external}
\begin{tabular}{@{}lrrrrrrrr@{}}
\toprule
& \multicolumn{4}{c}{Structural loss} & \multicolumn{4}{c}{Joint error (\%)}\\
\cmidrule(lr){2-5}\cmidrule(lr){6-9}
Field & A & B & C & B ext. & A & B & C & B ext.\\
\midrule
"""+'\n'.join(rows)+r"""
\bottomrule
\end{tabular}
\end{table}
"""
    (PAPER/'sections/external_table.tex').write_text(text,encoding='utf-8',newline='\n')


def prose(result):
    values=result['baseline']
    total=sum(r['slots'] for r in values)
    accepted=sum(r['accepted'] for r in values)
    observed=next(r for r in values if r['field']=='F1_EXT_02')
    lines=[r'\subsection{Direct reconstruction and controlled mechanism tests}',
           ('Finite-domain correlation exchange preserved composition and produced diverse geometry but failed the common topology or morphology gate in all 24 held-out slots. '
            f'The separate structured-start visible-only exchange passed {accepted} of {total} slots across the particle and fiber benchmarks. '
            f'Its strict loss on F1\\_EXT\\_02 was {observed["strict_loss"]:.3f}, compared with 0.522 for historical extended calibration and 0.178 for the historical adaptation average. '
            'These methods differ in their search primitives and registered seed blocks. Their performance bounds this comparison of direct and procedural representations.')]
    native=[x for x in values if x['mechanical'] is not None]
    if native:
        results=' and '.join(f'{100*r["mechanical"]:.3f}\\% on '+r['field'].replace('_',r'\_') for r in native)
        lines.extend(['',f'The first registered visible-only exchange seed gave native joint errors of {results}. These are two single-realization mechanical diagnostics.'])
    if result['extended_same_seed']:
        for row in result['extended_same_seed']:
            if row['field']=='F1_EXT_02':
                lines.extend(['',f"On F1\\_EXT\\_02 the frozen extended selection had {row['complete']}/{row['slots']} complete paired-axis realizations and a capped joint error of {100*row['extended']:.3f}\\%. On the same seed identities the matched calibration and adaptation values were {100*row['B']:.3f}\\% and {100*row['C']:.3f}\\%, respectively."])
    if result['mechanism_summary']:
        for r in result['mechanism_summary']:
            field=r['field'].replace('_',r'\_')
            lines.extend(['',f"The whole-algorithm comparison on {field} completed {r['complete_pairs']} of {r['pairs']} paired seed slots. "
                f"Mean neutral-minus-active capped mechanical error was {numbers(r['mean_delta'],True)} percentage points "
                f"(between-seed SD {numbers(r['sd_delta'],True)}). Active placement was favored on {r['active_favorable']} slots, neutral on {r['neutral_favorable']}, with {r['ties']} ties. "
                f"The mean neutral-minus-active strict structural contrast was {r['mean_structural_delta']:.3f}."])
    for r in result['fixed_pairs']:
        if r['original_complete'] and r['active_complete']:
            lines.extend(['',f"The topology-gated fixed-fiber follow-up on F1\\_EXT\\_02 changed native joint error from {100*r['original_error']:.3f}\\% to {100*r['active_error']:.3f}\\% with identical fiber pixels. "
                "The result is conditional on this anchor and feasible pore pair. No ranked fixed-fiber follow-up passed eligibility on F1\\_EXT\\_04."])
    for r in result['H3_pairs']:
        if r['complete_delta'] is not None:
            lines.extend(['',f"At H3 on {r['field'].replace('_',r'\_')}, seed {r['seed']} gave a same-mesh neutral-minus-active contrast of {numbers(r['complete_delta'],True)} percentage points."])
    for r in result['strain_pairs']:
        if r['complete_delta'] is not None:
            lines.extend(['',f"Ordinary plane strain on the same F1\\_EXT\\_02 discovery pair and its reference gave {100*r['original_error']:.3f}\\% and {100*r['active_error']:.3f}\\% joint error for the neutral and active cases. This is a same-mesh constitutive sensitivity."])
    lines.extend(['',r'All eligible unaugmented scan groups in the source audit had contributed to earlier studies. Active-mechanism transfer to a new porous scan group and independent physical specimen generalization remain unresolved.',
        '',
        r'\fig{9}{Follow-up reconstruction and mechanism tests. The illustrated arrays are the first registered sample in each direct-exchange condition for the discovery field. Strict losses use all assigned structural slots. The paired mechanics panel uses matched seeds. The fixed-fiber panel compares matrix--void placement at identical fiber pixels when an admissible pair is available.}{1}'])
    PROSE.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')


def run():
    d=summary()
    write(FOR_PAPER,d)
    for caption in ('baseline','extended_same_seed','mechanism_pairs','mechanism_summary','fixed_pairs','strain_pairs','H3_pairs'):
        if d[caption]:
            csv_write(FOR_PAPER.parent/f'{caption.upper()}.csv',d[caption])
    ext_table(d)
    prose(d)


if __name__=='__main__':
    run()
