"""Regenerate the revised article, supplement, and source-linked v0.8.2 panels."""
import argparse
import csv
from itertools import combinations
from statistics import mean, median, stdev

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from scripts import v080_build, v081_figures
from scripts.v079_discovery import csv_write
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, read, table, write
from scripts.v081_baseline import references
from scripts.v081_results import paired
from scripts.v082_native import RUN
from scripts.v082_audit import AUDIT

PAPER=ROOT/'manuscript/v0.8.2'
EVIDENCE=RUN/'publication'
D2=RUN/'differentiable/heldout/GEOMETRY.json'
COLORS=('#246479','#2b8b78','#a25070','#ca872f','#665e97')


def slots(name):
    path=RUN/name/'NATIVE_RESULTS.json'
    return read(path)['observations'] if path.exists() else []


def figsave(fig,number):
    path=PAPER/'figures'/f'fig{number}.pdf'
    fig.savefig(path,dpi=288,metadata={'CreationDate':None,'ModDate':None})
    plt.close(fig)


def format_num(x,scale=1):
    return '--' if x is None else f'{x*scale:.3f}'


def data():
    historical=read(AUDIT/'AUDIT.json')
    outcomes=read(D2)['observations']
    stats=[]
    for name in dict.fromkeys(row['field'] for row in outcomes):
        rr=[row for row in outcomes if row['field']==name]
        materialized=[r for r in rr if r.get('array')]
        ok=[r for r in rr if r['eligible']]
        arrays=[np.load(ROOT/r['array'],allow_pickle=False) for r in materialized]
        group_mean=lambda values: mean(values) if values else None
        avg=lambda path: group_mean([r[path] for r in materialized])
        stats.append({'field':name,'assigned':len(rr),'executed':len(materialized),'eligible':len(ok),
          'exact_quota':sum(r['projected_counts']==r['counts_target'] for r in materialized),
          'native_exact':sum(r['native_counts']==r['counts_target'] for r in materialized),
          'changed_mean':avg('changed_pixels'),'seconds_mean':avg('seconds'),
          'peak_wset_bytes':max((r.get('process_peak_working_set_bytes') or 0 for r in materialized),default=None),
          'first_loss_mean':avg('first_callback_loss'),'final_loss_mean':avg('last_callback_loss'),
          'minimum_hamming':min((np.mean(a!=b) for a,b in combinations(arrays,2)),default=None),
          'failure_adjusted_historical':mean(r['strict_loss'] if r['strict_loss'] is not None else 5 for r in rr),
          'failure_adjusted_independent':mean(r['strict_independent_all_attempt'] if r['strict_independent_all_attempt'] is not None else 5 for r in rr),
          'native_morphology':sum(not r['native_diagnostics']['shape_failures'] for r in materialized),
          'projected_visible':group_mean([d['visible'] for r in materialized if (d:=r['projected_diagnostics'])['visible'] is not None]),
          'native_visible':group_mean([d['visible'] for r in materialized if (d:=r['native_diagnostics'])['visible'] is not None]),
          'projected_historical':group_mean([d['historical_withheld'] for r in materialized if (d:=r['projected_diagnostics'])['historical_withheld'] is not None]),
          'native_historical':group_mean([d['historical_withheld'] for r in materialized if (d:=r['native_diagnostics'])['historical_withheld'] is not None]),
          'eligible_conditional_independent':group_mean([d['strict_independent'] for r in ok if (d:=r['projected_diagnostics'])['strict_independent'] is not None])})
    fixed=paired(slots('fixed_fiber'),('FIXED_NEUTRAL','FIXED_RANKED_GATED'))
    h3=paired(slots('mesh_verification'),('FIXED_NEUTRAL','FIXED_RANKED_GATED'))
    csv_write(EVIDENCE/'DIFFERENTIABLE_SUMMARY.csv',stats)
    if fixed:
        csv_write(EVIDENCE/'FIXED_FIBER_PAIRED.csv',fixed)
    if h3:
        csv_write(EVIDENCE/'FIXED_FIBER_H3.csv',h3)
    data={'geometry':stats,'fixed':fixed,'h3':h3,'differentiable_mechanics':slots('differentiable_mechanics'),
          'rng':historical['rng'],'figure9':historical['figure9']}
    write(EVIDENCE/'SUMMARY.json',data)
    return data,outcomes


def field_label(name):
    return name.replace('F1_EXT_', 'F1 field ')


def latex_table(caption,label,columns,entries):
    body=[' & '.join(columns)+r' \\']
    body.extend(' & '.join(row)+r' \\' for row in entries)
    return '\n'.join((r'\begin{table}[tbp]\centering\small',r'\caption{'+caption+'}',r'\label{'+label+'}',
          r'\begin{tabular}{@{}l'+'r'*(len(columns)-1)+'@{}}',r'\toprule',body[0],r'\midrule',
          *body[1:],r'\bottomrule',r'\end{tabular}',r'\end{table}'))


def text(summary):
    geom=summary['geometry']
    n=sum(r['assigned'] for r in geom)
    feasible=sum(r['eligible'] for r in geom)
    exact=sum(r['exact_quota'] for r in geom)
    by_ref=[(field_label(r['field']),str(r['eligible'])+'/'+str(r['assigned']),
             format_num(r['changed_mean']),format_num(r['native_visible']),format_num(r['projected_visible']),
             format_num(r['failure_adjusted_independent']),format_num(r['seconds_mean'])) for r in geom]
    fixed=[r for r in summary['fixed'] if r['complete_delta'] is not None]
    fs=[r['complete_delta']*100 for r in fixed]
    fx_table=[(str(r['seed']),format_num(r['original_error'],100),format_num(r['active_error'],100),
               format_num(r['complete_delta'],100),format_num(r['structural_delta'])) for r in fixed]
    native=[r for r in summary['differentiable_mechanics'] if r['complete']]
    lines=[r'\subsection{Differentiable reconstruction and archived conditional pairs}',
       f"""The official MCRpy benchmark returned {exact} exact-count categorical realizations over {n} assigned slots after explicit projection. {feasible} passed the common morphology and topology gate. Component metrics and failure-aware losses were evaluated independently of the differentiable objective. Soft callback loss, native argmax arrays, and categorical outcomes remain separate. Table~\\ref{{tab:diff82}} reports descriptor and resource outcomes, and Figure~\\ref{{fig:f10}} shows representative frozen seeds.""",
       'All three eligible slots were particle realizations. Fiber fragmentation occurred in all 20 fiber layouts before and after projection. Void fragmentation increased from one of those native argmax fields to all 20 exact-count fields, and five of the projected fields lacked a four-connected solid. Projection altered about one quarter of the pixels on average in field 02. Thus composition correction did not account for every fiber failure, and it changed the void morphology substantially in this setting.',
       latex_table('Differentiable native-objective benchmark. Discrepancies are dimensionless. The independent column retains a loss of five for morphology failures. Runtime is CPU optimization seconds per slot.','tab:diff82',
                  ['Field','Feasible','Changed px','Native vis.','Exact vis.','Independent','Seconds'],by_ref),
       (f'{len(native)} first-seed differentiable mechanical slots yielded accepted X and Y moduli. Their same-field errors are reported as individual observations.' if native else
        'All five predetermined fiber slots failed the common geometry gate before ANSYS. The particle comparison was registered for geometry only, pending a compatible authenticated biaxial reference and within the bounded native budget. The results support a structural and feasibility comparison.'),
       'The separate independent-stream control produced eligible geometries in four of four paired seeds on field 02 and none of four on field 04. The ranked field 04 attempts exhausted their bounded void proposals. In field 02, fiber masks still differed on 23.932--40.488\\% of the 65,536 pixels, even after splitting the random streams. No native mechanics or per-slot runtime was captured for this geometry-only control.',
       latex_table('Independent random-number streams. Differences are neutral minus ranked strict structural losses. The assigned mean retains failures. A complete value needs both eligible geometries.','tab:rng82',
                   ['Field','Generated','Eligible','Assigned mean','Complete mean'],
                   [(field_label(r['field']),str(r['generated_pairs']),str(r['eligible_pairs']),format_num(r['mean_strict_delta_all_attempt']),format_num(r['mean_strict_delta_complete'])) for r in summary['rng'] if r['method']=='INDEPENDENT']),
       '\\fig{10}{Differentiable reconstruction. Top, the first registered field 02 example before and after exact-count projection. Bottom, common feasibility by field, per-seed pixel reassignments, and actual MCRpy objective traces for the same preregistered seed in the two benchmark families. The categorical evaluator uses finite boundaries.}{1}',
       f"""The exact-fiber intervention completed {len(fixed)} archived H2 pairs on field 02. All pixels labeled fiber were identical within each pair, and matrix and void totals matched. Over these admissible anchors, the conditional mechanical changes in joint error averaged {format_num(mean(fs) if fs else None)} percentage points (between-anchor SD {format_num(stdev(fs) if len(fs)>1 else None)}). These are conditional comparisons on one historical field. Field 04 yielded no eligible ranked fixed-fiber masks.""",
       latex_table('Same-reference H2 exact-fiber comparisons on field 02. Mechanical errors are percentages. Positive gain (percentage points) favors ranked pore allocation.','tab:fixed82',
                   ['Seed','Neutral error','Ranked error','Gain','Strict gain'],fx_table),
       'The paired H3 selection was fixed before computing the additional H2 contrasts. '+(
            'The additional pair passed same-mesh refinement.' if any(r['complete_delta'] is not None for r in summary['h3'])
            else 'The paired refinement could not complete under the registered resource reserve. The previously authenticated whole-generator H3 comparison remains a distinct result.'),
       ]
    (PAPER/'sections/v082_results.tex').write_text('\n\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    (PAPER/'sections/v082_abstract_result.tex').write_text(
        f'The official differentiable reconstruction returned exact composition in {exact}/{n} slots after projection. '
        f'{feasible}/{n} met the common morphology and topology gate. '
        f'The {len(fixed)} eligible archived fixed-fiber pairs had conditional responses that are reported separately from the whole-generator comparison.\n',
        encoding='utf-8',newline='\n')
    rows=[r for r in table(AUDIT/'PAIR_EFFECTS.csv') if (r['study']!='v0.7.5' or
           (r['mesh']=='1' and r['scope']=='main' and r['cap']=='0.1'))]
    texts=[r'\section{Differentiable benchmark and exact pair values}',
       r'''The official MCRpy API uses periodic FFT autocorrelation with \(|h_x|,|h_y|\le 15\), its implementation of mean variation, and phase fractions. Their specified loss weights are \(1,100,10\), with an upstream phase-sum and out-of-range penalty multiplier of 1000. Upstream L-BFGS-B runs a single full-resolution stochastic start with a ceiling of 250 SciPy iterations. Callback indices can include additional evaluation and final-report events. Three synthetic fixtures verified independent CPU replay.

For one-hot phase \(p\), circular autocorrelation is \(\sum_{u\in\Omega}I_p(u)I_p((u+h)\bmod\Omega)/|\Omega|\). The soft form replaces the indicators with relaxed phase scores. Finite-domain scoring divides by valid pairs. The independent F1 set excludes pair, interface, and block heterogeneity terms and retains component shape, centroid spacing CV, and fiber--void proximity. The independent P3 set includes centroid spacing mean and CV and matrix largest-component fraction. This condition compares richer target information and a distinct objective.

Native multiphase decoding takes argmax in ascending channel order. The deterministic projection moves each cheapest available surplus pixel to a phase in deficit. Equal costs resolve by row-major position then channel order. For two phases it maximizes the summed assigned score. For three it excludes indirect assignments and guarantees quotas without optimizing the global score. No component repair or raster copying was applied.''']
    pair_lines=[r'\begin{longtable}{@{}llrrrrr@{}}\toprule Study & Pair & IF before & IF after & NF before & NF after & Diff.\\\midrule\endhead']
    for r in rows:
        name=r['pair'].replace('_',r'\_')
        values=' & '.join(f"{float(r[k])*100:.8f}" for k in ('IF_initial','IF_final','NF_initial','NF_final','paired_improvement'))
        pair_lines.append(f"{r['study']} & {name} & {values} "+r'\\')
    pair_lines.append(r'\bottomrule\end{longtable}')
    texts.extend(['\n'.join(pair_lines),
       'The table uses percentage units and retains eight decimals for inspection. The compact CSV carries full precision, task strata, every cap sensitivity, and both clipping and missing-slot components.'])
    controls=[r for r in table(AUDIT/'RNG_SLOT_EFFECTS.csv') if r['method']=='INDEPENDENT']
    def record_value(row,key,scale=1):
        value=row.get(key)
        return format_num(float(value),scale) if value else '--'
    texts.append(latex_table('Independent random streams by seed. Pixel disagreement percentages are over all 65,536 pixels. Joint eligibility and paired strict loss need both realized fields. All slots were geometry-only.',
        'tab:rng82seeds',['Field','Seed','Eligible',r'Fiber (\%)',r'Void (\%)','Strict gain'],
        [(field_label(r['field']),r['seed'],'Yes' if r['eligible_both']=='True' else 'No',
          record_value(r,'fiber_hamming',100),record_value(r,'void_hamming',100),
          record_value(r,'strict_delta_complete')) for r in controls]))
    texts.append(r'''\begin{figure}[tbp]\centering
\includegraphics[width=.92\linewidth]{supplementary/figures/mcrpy_particle.pdf}
\caption{Particle field under the registered first differentiable seed. Native phase label 5 is teal. The exact-count output passed the common categorical gate. Figures 9 and 10 in the article also show the discrete and differentiable controls for the fiber discovery field.}
\end{figure}''')
    (PAPER/'supplementary/generated/v082_results.tex').write_text('\n\n'.join(texts)+'\n',encoding='utf-8',newline='\n')


def plot(summary,records):
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
    fig, axes=plt.subplots(2,3,figsize=(7.3,4.8),layout='constrained')
    ref=references()['F1_EXT_02']
    example=next(r for r in records if r['field']=='F1_EXT_02')
    for i,(axis,title,array) in enumerate(zip(axes[0],('Reference','MCRpy argmax','Exact-count projection'),
        (ref,np.load(ROOT/example['native_array'],allow_pickle=False),np.load(ROOT/example['array'],allow_pickle=False)),strict=True)):
        v081_figures.image(axis,array,title,v081_figures.F1,'abc'[i])
    fields=[r['field'] for r in summary['geometry']]
    ids=['P3','F1','01','02','03','04']
    a,b,c=axes[1]
    a.bar(ids,[r['eligible'] for r in summary['geometry']],color=COLORS[0])
    a.set(ylim=(0,4.4),yticks=range(5),ylabel='Eligible of four',xlabel='Field')
    b.boxplot([[r['changed_pixels'] for r in records if r['field']==f and 'changed_pixels' in r] for f in fields])
    b.set(xticks=range(1,7),xticklabels=ids,ylabel='Pixels reassigned',xlabel='Field')
    for i,field in enumerate(('P3','F1_EXT_02')):
        r=next(r for r in records if r['field']==field)
        h=np.asarray(r['history'])
        c.semilogy(h[:,0],h[:,1],color=COLORS[i],label=field_label(field))
    c.set(xlabel='Upstream callback index',ylabel='MCRpy loss')
    c.legend(frameon=False,fontsize=6)
    for a,l in zip(axes[1],'def',strict=True):
        v081_figures.label(a,l)
    figsave(fig,10)
    example=next(r for r in records if r['field']=='P3')
    fig,axes=plt.subplots(1,3,figsize=(7.1,2.35),layout='constrained')
    particle=(references()['P3'],np.load(ROOT/example['native_array'],allow_pickle=False)==5,
              np.load(ROOT/example['array'],allow_pickle=False)==5)
    for axis,array,title,letter in zip(axes,particle,('Reference','MCRpy argmax','Exact-count projection'),'abc',strict=True):
        v081_figures.image(axis,array,title,v081_figures.P3,letter)
    v081_figures.export(fig,PAPER/'supplementary/figures/mcrpy_particle.pdf')
    old_run=ROOT/'experiments/pipeline_v0.8.1/run_001'
    old=read(old_run/'manuscript_figures/MEASUREMENT_SUMMARY.json')
    v081_figures.OUT=PAPER/'figures'
    v081_figures.new_experiments(old)
    tidy_historical_figures()


def tidy_historical_figures():
    original=read(v081_figures.RECALC)
    exporter=v081_figures.export

    def tidy(fig,number):
        if number==2:
            bottom=fig.axes[5]
            bottom.yaxis.labelpad=5
            for label in bottom.texts:
                label.set_position((.065,.96))
        elif number==4:
            panel=fig.axes[1]
            lo,hi=panel.get_ylim()
            panel.set_ylim(lo-.40*(hi-lo),hi)
        exporter(fig,number)

    v081_figures.export=tidy
    try:
        v081_figures.pilot(original['v070'])
        v081_figures.effects(original)
    finally:
        v081_figures.export=exporter

    base=campaign(2)/'optimization_analysis'
    rows=table(base/'POSTHOC_FAMILY_DIAGNOSTICS.csv')
    held={(r['trial_id'],r['seed']):r for r in table(base/'HELDOUT_RESULTS.csv')}
    initial=next(r for r in rows if r['trial_id']=='BASE' and r['seed']=='2000')
    optimized=next(r for r in rows if r['trial_id'] not in ('BASE','REFERENCE') and r['seed']=='2000'
                   and held[r['trial_id'],r['seed']]['mechanically_accepted']=='True')
    fig,axes=plt.subplots(1,4,figsize=(7.1,2.75),layout='constrained')
    paths=(ROOT/initial['array_path'],ROOT/optimized['array_path'],campaign(3)/'envelope_calibration/seed_3000.npy')
    for ax,p,t,l in zip(axes[:3],paths,('Initial','Optimized','Stronger screen'),'abc',strict=True):
        v081_figures.image(ax,np.load(p,allow_pickle=False)==5,t,v081_figures.P3,l)
    ax=axes[3]
    ax.bar(['Feedback','Control'],[100*original['v072'][k] for k in ('MF','NF')],color=COLORS[:2])
    ax.set(ylabel='Mean paired gain (%)',ylim=(0,135))
    ax.text(.08,.95,'(d)',transform=ax.transAxes,va='top',weight='bold',fontsize=8)
    figsave(fig,3)

    fig,axes=plt.subplots(1,2,figsize=(7.1,2.75),layout='constrained')
    groups=(('v076',('A','B'),('IF','NF','random','model_based')),
            ('v077',('T1','T2'),('IF','NF','random','model_based','physics')))
    for ax,(name,targets,methods),letter in zip(axes,groups,'ab',strict=True):
        for i,m in enumerate(methods):
            ax.bar(np.arange(2)+(i-(len(methods)-1)/2)*.15,
                   [100*original[name]['losses'][t+'_'+m] for t in targets],.145,
                   color=COLORS[i],label=m.replace('_',' '))
        ax.set(xticks=[0,1],xticklabels=('1640 MPa','1740 MPa') if name=='v076' else targets,
               ylabel='Final mean loss (%)',title='P3' if name=='v076' else 'F1')
        v081_figures.label(ax,letter)
    axes[1].set_ylim(0,2.50)
    axes[1].legend(frameon=False,fontsize=7,ncols=2)
    figsave(fig,5)


def main():
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    summary,records=data()
    text(summary)
    plot(summary,records)
    v080_build.PAPER=PAPER
    v080_build.RUN=RUN
    v080_build.compile_documents()


if __name__=='__main__':
    main()
