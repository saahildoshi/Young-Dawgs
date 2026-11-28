"""Replot revised manuscript panels from authenticated compact data."""
import csv
from hashlib import sha256
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np

from scripts.v078_cohort import COHORT
from scripts.v078_structure import reference_labels
from scripts.v080_recalculate import ROOT, campaign, read, table
from scripts.v081_native import RUN

PAPER=ROOT/'manuscript/v0.8.1'
OUT=PAPER/'figures'
HIST=ROOT/'manuscript/v0.8.0'
RECALC=ROOT/'experiments/pipeline_v0.8.0/run_001/independent_recalculations/RECALCULATED.json'
COLORS=('#246479','#2b8b78','#a25070','#ca872f','#665e97')
F1=ListedColormap(['#e6decf','#236779','#652941'])
P3=ListedColormap(['#e6decf','#236779'])


def label(ax,letter):
    ax.text(.01,.98,'('+letter+')',transform=ax.transAxes,ha='left',va='top',fontsize=8,
            weight='bold',bbox={'facecolor':'white','edgecolor':'none','alpha':.82,'pad':.3})


def export(fig,name):
    path=name if isinstance(name,Path) else OUT/f'fig{name}.pdf'
    fig.savefig(path,metadata={'CreationDate':None,'ModDate':None},dpi=320)
    plt.close(fig)


def image(ax,data,title,cmap,letter):
    ax.imshow(data,cmap=cmap,vmin=0,vmax=len(cmap.colors)-1,interpolation='nearest')
    ax.set_title(title)
    ax.set_axis_off()
    label(ax,letter)


def workflow():
    f,ax=plt.subplots(figsize=(7.3,1.0),layout='constrained')
    names=('Reference\nannotations','Procedural or\ndirect synthesis','Feasibility and\ndescriptors',
           'Native directional\nmechanics','Held-out\ncomparison')
    for i,name in enumerate(names):
        ax.text(i,0,name,ha='center',va='center',fontsize=8,bbox=dict(boxstyle='round,pad=.32',ec=COLORS[0],fc='#f5f9f8'))
        if i:
            ax.annotate('',(i-.39,0),(i-.61,0),arrowprops={'arrowstyle':'->','color':COLORS[0]})
    ax.set(xlim=(-.51,4.51),ylim=(-.35,.35))
    ax.axis('off')
    export(f,1)


def pilot(d):
    f,axes=plt.subplots(2,3,figsize=(7.15,4.35),layout='constrained',gridspec_kw={'width_ratios':[1,1,2.3]})
    base=campaign(0)
    for i,(row,family,cmap) in enumerate(zip(axes,('P3','F1'),(P3,F1),strict=True)):
        ref=np.load(base/f'references/{family}/evaluation_only_labels.npy')
        sample=sorted((base/f'llm_trials/{family}_C_02/evaluation_r1_held').rglob('*.npy'))[0]
        example=np.load(sample)
        image(row[0],ref==5 if family=='P3' else ref,f'{family} annotation',cmap,'ad'[i])
        image(row[1],example==5 if family=='P3' else example,'Generated, first seed',cmap,'be'[i])
        for j,key in enumerate(('visible','withheld')):
            values=[d['conditions'][family+'_'+a][key] for a in ('A_0','B_0','C_0','C_1')]
            row[2].plot([0,1],values[:2],'o',color=COLORS[j],label=key.title())
            row[2].plot([2.2,3.2],values[2:],'-o',color=COLORS[j])
        row[2].axvline(1.6,color='#888',lw=.6,ls=':')
        row[2].set(xticks=[0,1,2.2,3.2],xticklabels=['Image','Descriptors','Before','After'],
                   ylabel='Descriptor loss',ylim=(0,None))
        label(row[2],'cf'[i])
    axes[0,2].legend(frameon=False,fontsize=8)
    export(f,2)


def effects(data):
    f,axes=plt.subplots(1,3,figsize=(7.15,2.8),layout='constrained')
    for i,(ax,name,rows) in enumerate(zip(axes,('P3 code revision','P3 catalog','F1 catalog'),
            ({'H1':data['v075']['H1_main_0.1']},data['v076']['by_task'],data['v077']['by_task']),strict=True)):
        offset=1
        effects=[]
        for j,(task,group) in enumerate(rows.items()):
            values=[100*x for x in group['pairs']]
            ax.scatter(range(offset,offset+len(values)),values,color=COLORS[j],s=20,
                       label={'A':'1640 MPa','B':'1740 MPa','T1':'Vertical','T2':'Joint'}.get(task,task))
            effects+=values
            offset+=len(values)
        ax.axhline(0,color='#777',lw=.7)
        ax.axhline(mean(effects),color=COLORS[2],lw=1.2)
        ax.set(title=name,xlabel='Matched pair',ylabel='IF minus control (pp)')
        label(ax,'abc'[i])
        if i:
            ax.legend(frameon=False,fontsize=6,loc='lower right')
    export(f,4)


def external(results):
    f,axes=plt.subplots(1,2,figsize=(7.15,2.75),layout='constrained')
    source=table(campaign(8)/'reproducibility/tables/FIELD_COMPARISONS.csv')
    fields=sorted({r['field'] for r in source})
    for i,ax in enumerate(axes):
        key='structural_loss' if i==0 else 'mechanical_loss'
        for j,(condition,title) in enumerate(zip(('A','B','C','B_EXTENDED'),('A','B','C','B extended'),strict=True)):
            values=[]
            for field in fields:
                r=next(r for r in source if r['field']==field and r['condition']==condition)
                t=r[key]
                if i and condition=='B_EXTENDED':
                    t=results.get(field)
                values.append(float(t)*(100 if i else 1) if t not in ('',None) else np.nan)
            ax.plot(range(1,5),values,'-o',label=title,color=COLORS[j],ms=4)
        ax.axvspan(1.91,2.09,color='#e5e7e5',zorder=0)
        ax.set(xticks=[1,2,3,4],xlabel='External F1 field',ylabel=('Strict structural loss','Capped joint error (%)')[i],ylim=(0,None))
        label(ax,'ab'[i])
    axes[0].legend(frameon=False,fontsize=7,ncols=2)
    export(f,6)


def mechanism(data,ablation):
    f,axes=plt.subplots(1,2,figsize=(7.2,4.2),layout='constrained',gridspec_kw={'width_ratios':[1.65,1]})
    ax,b=axes
    choose=['ORIGINAL','ORIGINAL_6','RETARGET','RANGE_1','RANGE_2','RANGE_3','RANGE_4',
            'RANKED_FIBER','RANKED_VOID','COMBINED','COMBINED_6','C1_R1','C1_R1_6','C2_R1','C2_R1_6']
    values={r['arm']:r['strict_loss'] for r in ablation if r['field']=='F1_EXT_02'}
    loc=np.arange(len(choose))
    fills=[COLORS[1] if n=='RANKED_VOID' else COLORS[2] if n.startswith('COMBINED') else COLORS[0] for n in choose]
    ax.barh(loc,[values[n] for n in choose],color=fills)
    ax.set(yticks=loc,yticklabels=[n.replace('_',' ').title() for n in choose],
           xlabel='Strict structural loss',title='F1 EXT 02 discovery ablations')
    ax.invert_yaxis()
    for i,arm in enumerate(('ORIGINAL','RANKED_VOID')):
        pairs=sorted((r for r in data['active'] if r['field']=='F1_EXT_02' and r['arm']==arm),key=lambda r:r['mesh'])
        b.plot([r['mesh'] for r in pairs],[r['error']*100 for r in pairs],'o-',color=COLORS[i],
               label=('Original','Ranked void')[i])
    b.set(title='Historical seed 11000',ylabel='Joint error (%)',xticks=[2,3],xticklabels=['H2','H3'],ylim=(0,None))
    b.legend(frameon=False,fontsize=7)
    for ax,p in zip(axes,'ab'):label(ax,p)
    export(f,7)


def new_experiments(summary):
    f,axes=plt.subplots(2,3,figsize=(7.35,4.6),layout='constrained')
    field=read(COHORT)['sampled_fields']['F1_EXT_02']
    rows=read(RUN/'visible_exchange_baseline/GEOMETRY.json')['observations']
    raw=read(RUN/'external_reconstruction_baseline/GEOMETRY.json')['observations']
    image(axes[0,0],reference_labels(field),'Reference',F1,'a')
    for ax, cohort, title, p in zip(axes[0,1:],(raw,rows),('Correlation exchange','Visible-only exchange'),'bc',strict=True):
        sample=next(r for r in cohort if r['field']=='F1_EXT_02')
        image(ax,np.load(ROOT/sample['array'],allow_pickle=False),title,F1,p)
    ax=axes[1,0]
    fields=[r['field'] for r in summary['baseline'] if r['field'].startswith('F1_EXT')]
    ax.bar(range(1,len(fields)+1),[next(r['strict_loss'] for r in summary['baseline'] if r['field']==d) for d in fields],color=COLORS[0])
    ax.set(xticks=range(1,len(fields)+1),xlabel='External field',ylabel='Strict loss',ylim=(0,1))
    ax=axes[1,1]
    for j,field in enumerate(('F1_EXT_02','F1_EXT_04')):
        cohort=[r for r in summary['mechanism_pairs'] if r['field']==field]
        if cohort:
            ax.scatter([r['seed']-10999+(j-.5)*.12 for r in cohort],[100*r['mechanical_delta'] for r in cohort],
                label=field[-2:],s=20,color=COLORS[j])
    ax.axhline(0,color='#777',lw=.7)
    ax.set(xticks=range(1,5),xlabel='Registered seed index',ylabel='Neutral minus active (pp)')
    if summary['mechanism_pairs']: ax.legend(frameon=False,fontsize=7)
    ax=axes[1,2]
    field='F1_EXT_02'
    cohort=[r for r in summary['fixed'] if r['field']==field and r['complete'] and r['arm'] in ('FIXED_NEUTRAL','FIXED_RANKED_GATED')]
    if cohort:
        ax.bar(range(len(cohort)),[100*r['joint_error'] for r in cohort],color=COLORS[:len(cohort)])
        ax.set(xticks=range(len(cohort)),xticklabels=['Neutral' if r['arm']=='FIXED_NEUTRAL' else 'Ranked' for r in cohort],
               ylabel='Joint error (%)',title='Fixed-fiber test')
    else:
        ax.set(xlabel='Fixed fiber',ylabel='Joint error (%)')
    for ax,p in zip(axes[1],'def'):
        label(ax,p)
    export(f,9)


def spatial():
    root=campaign(9)/'mesh_verification/fixed_pixel_regions'
    data=[]
    for name in ('REF','ORIGINAL','RANKED_VOID'):
        with np.load(root/f'{name}_2_Y.npz',allow_pickle=False) as a:
            total=a['fiber_energy']+a['matrix_energy']
            data.append((a['matrix_equivalent_integral'],np.divide(a['fiber_energy'],total,
                         out=np.zeros_like(total),where=total>0)))
    f,axes=plt.subplots(2,3,figsize=(7.1,4.4),layout='constrained')
    maximum=max(a.max() for a,_ in data)
    for i,(mat,en) in enumerate(data):
        p=axes[0,i].imshow(mat,vmin=0,vmax=maximum,cmap='cividis')
        q=axes[1,i].imshow(en,vmin=0,vmax=1,cmap='viridis')
        axes[0,i].set_title(('Reference','Original','Ranked void')[i])
    for ax in axes.ravel():
        ax.set(xticks=[],yticks=[])
    axes[0,0].set_ylabel('Matrix stress integral')
    axes[1,0].set_ylabel('Fiber energy share')
    f.colorbar(p,ax=axes[0,:].tolist(),fraction=.04,pad=.02)
    f.colorbar(q,ax=axes[1,:].tolist(),fraction=.04,pad=.02)
    export(f,PAPER/'supplementary/figures/fixed_pixel_mechanics.pdf')


def conditional(summary):
    f,axes=plt.subplots(1,3,figsize=(7.1,2.55),layout='constrained')
    cases=summary['fixed']
    pair=next((row for row in summary['fixed_pairs'] if row['complete_delta'] is not None),None)
    if pair:
        for axis,arm,name,letter in zip(axes[:2],('FIXED_NEUTRAL','FIXED_RANKED_GATED'),
                                       ('Neutral pore map','Ranked pore map'),'ab',strict=True):
            row=next(r for r in cases if (r['field'],r['seed'],r['arm'])==(pair['field'],pair['seed'],arm))
            image(axis,np.load(ROOT/row['array'],allow_pickle=False),name,F1,letter)
    else:
        for ax in axes[:2]:
            ax.text(.5,.5,'No accepted native pair',ha='center',va='center',transform=ax.transAxes)
            ax.set_axis_off()
    panel=axes[2]
    strain=next((p for p in summary['strain_pairs'] if p['complete_delta'] is not None),None)
    if strain:
        stress=next(p for p in summary['mechanism_pairs'] if (p['field'],p['seed'])==(strain['field'],strain['seed']))
        for i,(name,key) in enumerate((('Neutral','original_error'),('Ranked','active_error'))):
            panel.plot([0,1],[100*p[key] for p in (stress,strain)],'-o',color=COLORS[i],label=name)
        panel.set(xticks=[0,1],xticklabels=['Plane stress','Plane strain'],ylabel='Joint error (%)',ylim=(0,None))
        panel.legend(frameon=False,fontsize=7)
    else:
        panel.text(.5,.5,'Plane-strain pair unavailable',ha='center',va='center',fontsize=8,transform=panel.transAxes)
        panel.set_axis_off()
    label(panel,'c')
    export(f,PAPER/'supplementary/figures/conditional_checks.pdf')


def provenance():
    def relative(path):
        return path.relative_to(ROOT).as_posix()

    ext=relative(campaign(8)/'reproducibility/tables/FIELD_COMPARISONS.csv')
    calc=relative(RECALC)
    figures={
        '1':[('a',relative(RUN/'protocol/REGISTRATION.json'),'Design schematic','C01')],
        '4':[(p,calc,selection,'C06 C07 C08') for p,selection in zip('abc',(
            'Every assigned v0.7.5 H1 code-revision pair',
            'Every assigned v0.7.6 pair by target threshold',
            'Every assigned v0.7.7 pair by loading task'),strict=True)],
        '6':[('a',ext,'All four historical external structural means','C09 C10'),
             ('b',ext+' | '+relative(RUN/'tables/EXTENDED_CALIBRATION.csv'),
              'All original external means and registered extended same-reference responses','C09 C10 C19')],
        '7':[('a',relative(RUN/'statistical_reanalysis/ABLATION_ALL_ARMS.csv'),'All 15 ablation arms for F1_EXT_02','C11'),
             ('b',calc,'Historical F1_EXT_02 seed 11000 matched mesh pair','C12')],
    }
    old=list(csv.DictReader((HIST/'FIGURE_PROVENANCE.csv').open(encoding='utf-8')))
    rows=[r for r in old if r['figure'] in ('3','5','8')]
    figures['2']=[(r['panel'],r['source_data'],r['source_geometry_or_native_identity'],'C02')
                  for r in old if r['figure']=='2']
    ref=read(COHORT)['sampled_fields']['F1_EXT_02']
    direct=[]
    for stage in ('external_reconstruction_baseline','visible_exchange_baseline'):
        manifest=RUN/stage/'GEOMETRY.json'
        sample=next(r for r in read(manifest)['observations'] if r['field']=='F1_EXT_02')
        direct.append((relative(manifest),sample['array']+' [sha256='+sample['sha256']+']'))
    figures['9']=[('a',relative(COHORT),ref['categorical_array_path']+' [sha256='+ref['categorical_array_sha256']+']','C18'),
                  ('b',*direct[0],'C18'),('c',*direct[1],'C18'),
                  ('d',relative(RUN/'manuscript_figures/BASELINE.csv'),'All registered held-out external exchange structures','C18'),
                  ('e',relative(RUN/'manuscript_figures/MECHANISM_PAIRS.csv'),'All registered archived seed pairs','C20'),
                  ('f',relative(RUN/'tables/COUNTERFACTUALS.csv'),'First admitted fixed-fiber native pair','C21')]
    old_spatial=campaign(9)/'mesh_verification/fixed_pixel_regions'
    figures['S1']=[(phase+'-'+name.lower(),relative(old_spatial/f'{name}_2_Y.npz'),
                    f'F1_EXT_02 {name} H2 Y spatial fixed-pixel aggregation','C12 C16')
                   for phase in ('matrix','fiber') for name in ('REF','ORIGINAL','RANKED_VOID')]
    figures['S2']=[(p,relative(RUN/'tables/COUNTERFACTUALS.csv'),arm+' on the first admitted fixed anchor','C21')
                   for p,arm in (('a','Fixed neutral'),('b','Fixed ranked'))]
    figures['S2'].append(('c',relative(RUN/'tables/CONSTITUTIVE_SENSITIVITY.csv'),
                          'F1_EXT_02 seed 11000, paired with its same-formulation reference','C23'))
    spatial_names={'S1':'fixed_pixel_mechanics.pdf','S2':'conditional_checks.pdf'}
    for number,panels in figures.items():
        path=PAPER/'supplementary/figures'/spatial_names[number] if number in spatial_names else OUT/f'fig{number}.pdf'
        digest=sha256(path.read_bytes()).hexdigest()
        for panel,source,identity,claims in panels:
            rows.append({'figure':number,'panel':panel,'source_experiment':'Revised evidence or archived observations',
                         'source_data':source,'source_geometry_or_native_identity':identity,
                         'analysis':'scripts/v081_results.py','plotting':'scripts/v081_figures.py',
                         'selection':'Registered seed subset or all listed outcomes',
                         'selection_timing':'Source cohort fixed before rendering','output_sha256':digest,'claims':claims})
    rows.sort(key=lambda r:(r['figure'].startswith('S'),int(r['figure'].lstrip('S')),r['panel']))
    with (PAPER/'FIGURE_PROVENANCE.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def run():
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
    original=read(RECALC)
    audit=read(RUN/'statistical_reanalysis/AUDIT.json')
    summary=read(RUN/'manuscript_figures/MEASUREMENT_SUMMARY.json')
    workflow()
    pilot(original['v070'])
    effects(original)
    external(summary['extended'])
    mechanism(original['v079'],audit['ABLATION_ALL_ARMS'])
    new_experiments(summary)
    spatial()
    conditional(summary)
    provenance()


if __name__=='__main__':
    run()
