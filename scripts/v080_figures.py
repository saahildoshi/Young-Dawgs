"""Generate integrated manuscript figures from archived data and regenerated summaries."""
import csv
import hashlib
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np

from scripts.v080_recalculate import ROOT, OUT, campaign, read, table

PAPER = ROOT/'manuscript/v0.8.0'
OUTFIG = PAPER/'figures'
DATA = PAPER/'source_data'
COLORS = ('#246479','#2b8b78','#a25070','#ca872f','#6c6094')
P3 = ListedColormap(['#e6decf','#236779'])
F1 = ListedColormap(['#e6decf','#236779','#652941'])
entries = []


def plot_end(fig, figure, source, rule, claims, panels):
    path = OUTFIG/f'fig{figure}.pdf'
    fig.savefig(path, metadata={'CreationDate':None,'ModDate':None}, dpi=320)
    plt.close(fig)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for panel in panels:
        entries.append({'figure':figure,'panel':panel,'source_data':source,
                        'source_geometry_or_native_identity':'See named rows and source hash in caption and data',
                        'analysis':'scripts/v080_recalculate.py','plotting':'scripts/v080_figures.py',
                        'selection':rule,'selection_timing':'Retrospective figure from frozen observations',
                        'output_sha256':digest,'claims':claims})


def figure(w=7.1,h=2.75,n=2):
    return plt.subplots(1,n,figsize=(w,h),layout='constrained',squeeze=False)


def array(ax,path,title,cmap):
    x=np.load(path,allow_pickle=False)
    ax.imshow(x==5 if cmap is P3 else x,cmap=cmap,vmin=0,vmax=1 if cmap is P3 else 2,interpolation='nearest')
    ax.set_title(title)
    ax.axis('off')


def run():
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
    OUTFIG.mkdir(parents=True,exist_ok=True)
    DATA.mkdir(parents=True,exist_ok=True)
    data=read(OUT/'RECALCULATED.json')
    fig,grid=figure(n=1,h=1.5)
    ax=grid[0,0]
    names=['Source field\\nand annotations','Procedural\\ngenerator','Descriptor and\\nfeasibility screen',
           'Native X/Y\\nresponse','Held-out\\ncomparison']
    for i,name in enumerate(names):
        ax.text(i,0,name.replace('\\n','\n'),ha='center',va='center',bbox=dict(boxstyle='round,pad=.42',
                ec=COLORS[0],fc='#f5f9f8'))
        if i: ax.annotate('',xy=(i-.38,0),xytext=(i-.64,0),arrowprops={'arrowstyle':'->'})
    ax.set(xlim=(-.55,4.55),ylim=(-.5,.5))
    ax.axis('off')
    plot_end(fig,1,'Registered experimental designs','Schematic','C01','a')

    base=campaign(0)
    fig,axes=plt.subplots(2,3,figsize=(7.15,4.35),layout='constrained',gridspec_kw={'width_ratios':[1,1,2.3]})
    for axrow,fam,cmap in zip(axes,('P3','F1'),(P3,F1),strict=True):
        array(axrow[0],base/f'references/{fam}/evaluation_only_labels.npy',f'{fam} annotation',cmap)
        sample=sorted((base/f'llm_trials/{fam}_C_02/evaluation_r1_held').rglob('*.npy'))[0]
        array(axrow[1],sample,'Generated, first seed',cmap)
        arms=('A_0','B_0','C_0','C_1')
        for key,color in zip(('visible','withheld'),COLORS,strict=False):
            axrow[2].plot(range(4),[data['v070']['conditions'][fam+'_'+a][key] for a in arms],
                          '-o',color=color,label=key.title())
        axrow[2].set(xticks=range(4),xticklabels=['Image','Descriptors','Before','After'],ylabel='Descriptor loss',ylim=(0,None))
    axes[0,2].legend(frameon=False)
    plot_end(fig,2,'v0.7.0 script-level comparison and prepared NPY labels','First frozen held-out NPY for C02 r1 in each family','C02','abcdef')

    base=campaign(2)/'optimization_analysis'
    rows=table(base/'POSTHOC_FAMILY_DIAGNOSTICS.csv')
    fig,axes=figure(n=3)
    a,b,c=axes[0]
    for plot, row, title in [(a, next(r for r in rows if r['trial_id']=='BASE'),'Initial, seed 2000'),
                             (b,next(r for r in rows if r['trial_id'] not in ('BASE','REFERENCE') and r['seed']=='2000'),'Optimized, seed 2000')]:
        array(plot,ROOT/row['array_path'],title,P3)
    c.bar(['Feedback','Control'],[100*data['v072'][k] for k in ('MF','NF')],color=COLORS[:2])
    c.set(ylabel='Mean paired gain (%)',ylim=(0,120))
    plot_end(fig,3,'v0.7.2 held-out response and family diagnostics','First archived eligible optimized trial at common seed 2000','C04','abc')

    fig,axes=figure(n=3,h=2.65)
    entries_m=[('P3 code revision',data['v075']['H1_main_0.1']),('P3 catalog',data['v076']['overall']),
               ('F1 catalog',data['v077']['overall'])]
    for ax,(name,out) in zip(axes[0],entries_m,strict=True):
        vals=[100*x for x in out['pairs']]
        ax.scatter(np.arange(1,len(vals)+1),vals,color=COLORS[0],s=18)
        ax.axhline(0,color='#777',lw=.7)
        ax.axhline(mean(vals),color=COLORS[2],lw=1.45)
        ax.set(title=name,xlabel='Matched pair',ylabel='IF minus control (pp)')
    plot_end(fig,4,'v0.7.5 through v0.7.7 matched assignments and held-out mechanical rows','All assigned pairs per design, separate scales','C06 C07 C08','abc')

    fig,axes=figure()
    for ax,(key,tasks,methods) in zip(axes[0],[('v076',['A','B'],['IF','NF','random','model_based']),
                                     ('v077',['T1','T2'],['IF','NF','random','model_based','physics'])],strict=True):
        for j,m in enumerate(methods):
            ax.bar(np.arange(2)+(j-(len(methods)-1)/2)*.15,
                   [data[key]['losses'][t+'_'+m]*100 for t in tasks],.145,color=COLORS[j],label=m.replace('_',' '))
        ax.set(xticks=[0,1],xticklabels=['1640 MPa','1740 MPa'] if key=='v076' else tasks,
               title='P3' if key=='v076' else 'F1',ylabel='Final mean loss (%)')
    axes[0,1].legend(frameon=False,fontsize=7,ncols=2)
    plot_end(fig,5,'v0.7.6 and v0.7.7 recorded decisions and held-out catalog','Every recorded decision under its own task loss','C07 C08','ab')

    fig,axes=figure()
    root=campaign(8)/'reproducibility/tables'
    field_rows=table(root/'FIELD_COMPARISONS.csv')
    for ax,key,ylabel,scale in zip(axes[0],('structural_loss','mechanical_loss'),
                                   ('Strict structural loss','Capped joint mechanical loss (%)'),(1,100),strict=True):
        for j, cond in enumerate(('A','B','C','B_EXTENDED')):
            data_rows=sorted([r for r in field_rows if r['condition']==cond and r[key]],key=lambda r:r['field'])
            if data_rows:
                ax.plot(range(1,5),[float(r[key])*scale for r in data_rows],'-o',color=COLORS[j],label=cond.replace('_',' '))
        ax.set(xticks=[1,2,3,4],xlabel='F1 external field',ylabel=ylabel,ylim=(0,None))
    axes[0,0].legend(frameon=False,ncols=2,fontsize=7)
    plot_end(fig,6,'v0.7.8 four-field structural and mechanical records','Show every field; B extended has no generated mechanics','C09 C10','ab')

    fig,axes=figure()
    a,b=axes[0]
    hs=data['v079']
    a.bar(['Original','Wider range','Combined'],[hs['discovery_strict'][k] for k in ('ORIGINAL','RANGE_2','COMBINED')],color=COLORS[:3])
    a.set(ylabel='Strict structural loss',title='Discovery seed cohort')
    for idx,arm in enumerate(('ORIGINAL','RANKED_VOID')):
        r=sorted([r for r in hs['active'] if r['arm']==arm and r['field']=='F1_EXT_02'],key=lambda r:r['mesh'])
        b.plot([r['mesh'] for r in r],[100*r['error'] for r in r],'-o',label=arm.replace('_',' ').title(),color=COLORS[idx])
    b.set(xticks=[2,3],xticklabels=['H2','H3'],ylabel='Joint mechanical error (%)',ylim=(0,None),title='One paired discovery seed')
    b.legend(frameon=False)
    plot_end(fig,7,'v0.7.9 registered ablation outcomes and reopened discovery mechanics','F1_EXT_02 selected historical discovery case','C11 C12','ab')

    fig,axes=figure()
    a,b=axes[0]
    a.bar(['Standard','Enhanced','Informed'],[100*hs['predictions'][k] for k in ('M1','M2','M4')],color=COLORS[:3])
    a.set(ylabel='Group-mean MAE (pp)',title='Held-out discovery scan groups')
    for idx,field in enumerate(sorted({r['field'] for r in hs['prospective_rows']})):
        rows=[r for r in hs['prospective_rows'] if r['field']==field]
        unique={r['geometry']:r['error'] for r in rows}
        b.scatter([idx+.06*(i-len(unique)/2) for i in range(len(unique))],
                  [100*x for x in unique.values()],s=32,color=COLORS[idx])
    b.axhline(2,ls='--',color='#666',lw=.8)
    b.set(xticks=[0,1],xticklabels=['Field 01','Field 02'],ylabel='Joint error (%)',ylim=(0,8),title='Prospective distinct geometries')
    plot_end(fig,8,'v0.7.9 discovery training rows and prospective held-out directional outcomes',
             'All unique final geometries per field. Displaced points only for legibility.','C13 C14','ab')
    supplement = PAPER/'supplementary/figures/fixed_pixel_mechanics.pdf'
    entries.append({'figure':'S1','panel':'a-f',
                    'source_data':'experiments/pipeline_v0.7.9/run_001/mesh_verification/fixed_pixel_regions/FIXED_PIXEL_VALIDATION.json',
                    'source_geometry_or_native_identity':'F1_EXT_02 paired discovery reference, original and ranked void, H2',
                    'analysis':'Historical fixed source-pixel aggregation',
                    'plotting':'Archived v0.7.9 vector panel retained verbatim',
                    'selection':'Historical paired discovery subset',
                    'selection_timing':'Archived before manuscript assembly',
                    'output_sha256':hashlib.sha256(supplement.read_bytes()).hexdigest(),'claims':'C12 C16'})
    with (PAPER/'FIGURE_PROVENANCE.csv').open('w',encoding='utf-8',newline='') as destination:
        writer=csv.DictWriter(destination,fieldnames=list(entries[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(entries)


if __name__=='__main__':
    run()
