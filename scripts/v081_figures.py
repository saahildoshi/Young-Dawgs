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
    f,axes=plt.subplots(1,2,figsize=(7.2,3.0),layout='constrained')
    ax,b=axes
    choose=['ORIGINAL','RANGE_2','RANKED_FIBER','RANKED_VOID','COMBINED']
    values={r['arm']:r['strict_loss'] for r in ablation if r['field']=='F1_EXT_02'}
    loc=np.arange(len(choose))
    ax.bar(loc,[values[n] for n in choose],color=COLORS)
    ax.set(xticks=loc,xticklabels=['Original','Wider\nbounds','Ranked\nfiber','Ranked\nvoid','Combined'],
           ylabel='Strict structural loss',title='Discovery ablations')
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


def provenance():
    files={1:'v0.8.1 study design schematic',2:str(RECALC.relative_to(ROOT)),4:str(RECALC.relative_to(ROOT)),
           6:'v0.7.8 FIELD_COMPARISONS.csv and v0.8.1 extended mechanical records',
           7:'v0.7.9 all ablation arms and native discovery results',
           9:'v0.8.1 measurement summary, field manifest, frozen baseline and fixed-fiber arrays'}
    old=list(csv.DictReader((HIST/'FIGURE_PROVENANCE.csv').open(encoding='utf-8')))
    rows=[]
    for line in old:
        key=line['figure']
        if key in ('3','5','8'):
            rows.append(line)
    for n,src in files.items():
        path=OUT/f'fig{n}.pdf'
        rows.append({'figure':str(n),'panel':'all','source_experiment':'v0.8.1 revised evidence','source_data':src,
                     'source_geometry_or_native_identity':'First registered example and complete registered results as stated in caption',
                     'analysis':'scripts/v081_results.py','plotting':'scripts/v081_figures.py',
                     'selection':'Registered seed or all outcomes','selection_timing':'Source records frozen before rendering',
                     'output_sha256':sha256(path.read_bytes()).hexdigest(),'claims':{1:'C01',2:'C02',4:'C06 C07 C08',6:'C09 C10 C19',7:'C11 C12',9:'C18 C20 C21'}[n]})
    path=PAPER/'supplementary/figures/fixed_pixel_mechanics.pdf'
    rows.append({'figure':'S1','panel':'all','source_experiment':'v0.7.9 discovery numerical fields',
        'source_data':'experiments/pipeline_v0.7.9/run_001/mesh_verification/fixed_pixel_regions',
        'source_geometry_or_native_identity':'F1_EXT_02 reference and paired 11000 realization, H2 Y',
        'analysis':'Historical fixed-pixel diagnostics','plotting':'scripts/v081_figures.py',
        'selection':'Original historical spatial output subset','selection_timing':'Archived before v0.8.1',
        'output_sha256':sha256(path.read_bytes()).hexdigest(),'claims':'C12 C16'})
    rows.sort(key=lambda r:(r['figure']=='S1', int(r['figure']) if r['figure']!='S1' else 0,r['panel']))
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
    provenance()


if __name__=='__main__':
    run()
