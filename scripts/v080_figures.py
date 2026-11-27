"""Generate integrated manuscript figures from archived data and regenerated summaries."""
import csv
import hashlib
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
SOURCES = {
    1: ((0,'protocol'),(8,'protocol'),(9,'frozen_methods')),
    2: ((0,'analysis/SCRIPT_LEVEL_COMPARISON.json'),),
    3: ((2,'optimization_analysis/HELDOUT_RESULTS.csv'),(3,'envelope_calibration/seed_3000.json')),
    4: ((5,'script_level_analysis/HELDOUT_ATTEMPTS.csv'),(6,'analysis/TRAJECTORY_TABLE.csv'),
        (7,'reproducibility/tables/HELDOUT_MECHANICAL_RESPONSES.csv')),
    5: ((6,'analysis/TRAJECTORY_TABLE.csv'),(7,'reproducibility/tables/HELDOUT_MECHANICAL_RESPONSES.csv')),
    6: ((8,'reproducibility/tables/FIELD_COMPARISONS.csv'),
        (8,'reproducibility/tables/GENERATED_MECHANICS.csv')),
    7: ((9,'mechanism_ablations/ABLATION_OUTCOMES.json'),
        (9,'mechanism_ablations/native/DISCOVERY_NATIVE_RESULTS.json')),
    8: ((9,'grouped_model_validation/GROUPED_MODEL_RESULTS.json'),
        (9,'generated_mechanics/RESULTS.json'),
        (9,'calibration_methods/confirmation/SELECTIONS_FROZEN.json')),
}


def identity(path):
    return f"{path.relative_to(ROOT).as_posix()} [sha256={hashlib.sha256(path.read_bytes()).hexdigest()}]"



def plot_end(fig, figure, source, rule, claims, panels, identities=None):
    if len(panels)>1:
        for axis,panel in zip(fig.axes,panels,strict=True):
            axis.text(.01,.98,'('+panel+')',transform=axis.transAxes,ha='left',va='top',
                      fontsize=8,weight='bold',
                      bbox={'facecolor':'white','edgecolor':'none','alpha':.85,'pad':.4})
    path = OUTFIG/f'fig{figure}.pdf'
    fig.savefig(path, metadata={'CreationDate':None,'ModDate':None}, dpi=320)
    plt.close(fig)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for panel in panels:
        evidence = ' | '.join((campaign(version)/relative).relative_to(ROOT).as_posix()
                              for version,relative in SOURCES[figure])
        entries.append({'figure':figure,'panel':panel,'source_experiment':source,'source_data':evidence,
                        'source_geometry_or_native_identity':(identities or {}).get(
                            panel,'All named registered outcomes for this panel in the linked sources'),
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
    entries.clear()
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
    layout_sources={}
    for axrow,fam,cmap,panels in zip(axes,('P3','F1'),(P3,F1),('abc','def'),strict=True):
        reference=base/f'references/{fam}/evaluation_only_labels.npy'
        array(axrow[0],reference,f'{fam} annotation',cmap)
        sample=sorted((base/f'llm_trials/{fam}_C_02/evaluation_r1_held').rglob('*.npy'))[0]
        array(axrow[1],sample,'Generated, first seed',cmap)
        layout_sources[panels[0]]=identity(reference)
        layout_sources[panels[1]]=identity(sample)
        arms=('A_0','B_0','C_0','C_1')
        for key,color in zip(('visible','withheld'),COLORS,strict=False):
            axrow[2].plot(range(4),[data['v070']['conditions'][fam+'_'+a][key] for a in arms],
                          '-o',color=color,label=key.title())
        axrow[2].set(xticks=range(4),xticklabels=['Image','Descriptors','Before','After'],ylabel='Descriptor loss',ylim=(0,None))
    axes[0,2].legend(frameon=False)
    plot_end(fig,2,'v0.7.0 script-level comparison and prepared NPY labels','First frozen held-out NPY for C02 r1 in each family','C02','abcdef',layout_sources)

    base=campaign(2)/'optimization_analysis'
    rows=table(base/'POSTHOC_FAMILY_DIAGNOSTICS.csv')
    fig,axes=figure(n=4)
    a,b,c,d=axes[0]
    mechanics=table(base/'HELDOUT_RESULTS.csv')
    paired={(r['trial_id'],r['seed']):r for r in mechanics}
    original=next(r for r in rows if r['trial_id']=='BASE' and r['seed']=='2000')
    improved=next(r for r in rows if r['trial_id'] not in ('BASE','REFERENCE') and r['seed']=='2000'
                  and paired[r['trial_id'],r['seed']]['mechanically_accepted']=='True')
    evidence={}
    for axis,row,title,panel in ((a,original,'Initial\\nseed 2000','a'),
                                 (b,improved,'Optimized\\nseed 2000','b')):
        path=ROOT/row['array_path']
        array(axis,path,title,P3)
        native=paired[row['trial_id'],row['seed']]['native_RST_sha256']
        evidence[panel]=identity(path)+f'; RST sha256={native}'
    stronger=campaign(3)/'envelope_calibration/seed_3000.npy'
    array(c,stronger,'Stronger screen\\nseed 3000',P3)
    evidence['c']=identity(stronger)
    d.bar(['Feedback','Control'],[100*data['v072'][k] for k in ('MF','NF')],color=COLORS[:2])
    d.set(ylabel='Mean paired gain (%)',ylim=(0,120))
    plot_end(fig,3,'v0.7.2 held-out response and v0.7.3 stronger screen',
             'First eligible optimized trial and common seed 2000. First stronger-screen calibration seed.',
             'C04 C05','abcd',evidence)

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
        ax.axvspan(1.91,2.09,color='#d9ddd9',alpha=.65,zorder=0)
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
    entries.append({'figure':'S1','panel':'a-f','source_experiment':'v0.7.9 discovery mesh verification',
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
