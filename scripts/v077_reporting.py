"""Scientific F1 figures and tables built directly from archived observations."""
import argparse
import csv
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np

from scripts.v070_protocol import read,sha,write
from scripts.v077_analysis import ANALYSIS,CONFIRM,HOLD
from scripts.v077_catalog import COLOR,LIMITS,value
from scripts.v077_geometry import CALIBRATION_SEEDS,MORPHOLOGY,POLICY,REFERENCE_METRICS
from scripts.v077_mechanics import CATALOG,PROTOCOL,ROUTE
from scripts.v077_protocol import DOC,REPO,REFERENCE,RUN,V076,now
from scripts.v077_targets import TARGETS,TARGET_OBS

FIG=RUN/'manuscript_figures'
TABLE=RUN/'reproducibility/tables'
COLORS=('#264653','#a24633','#168577','#997136','#676092')
LABELS={'IF':'LLM-IF','NF':'LLM-NF','random':'Random','model_based':'Model-based','physics':'Physics'}
PHASES=('Matrix','Fiber cross-sections','Void')


def export(fig,name):
    FIG.mkdir(parents=True,exist_ok=True)
    for fmt in ('png','pdf'):
        fig.savefig(FIG/f'{name}.{fmt}',dpi=200,bbox_inches='tight')
    plt.close(fig)


def doc(name,text):
    target=DOC/name
    target.write_text(text,encoding='utf-8',newline='\n')


def csv_table(path,rows,keys=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not rows:return
    if keys is None:keys=list(rows[0])
    with path.open('w',encoding='utf-8',newline='') as f:
        csv.DictWriter(f,fieldnames=keys,lineterminator='\n').writeheader()
        writer=csv.DictWriter(f,fieldnames=keys,lineterminator='\n')
        writer.writerows(rows)


def structure():
    study=read(CATALOG)
    entries=study['entries']
    seed=CALIBRATION_SEEDS[0]
    fig,axes=plt.subplots(3,5,figsize=(12,8.1),layout='constrained')
    axes=axes.ravel()
    for a in axes:a.set_axis_off()
    axes[0].imshow(plt.imread(REFERENCE/'microscopy_input.png'))
    axes[0].set_title('Original F1 microscopy',fontsize=9)
    cmap=ListedColormap(COLOR/255)
    axes[1].imshow(np.load(REFERENCE/'evaluation_only_labels.npy',allow_pickle=False),cmap=cmap,vmin=0,vmax=2,interpolation='nearest')
    axes[1].set_title('Evaluator-only annotation',fontsize=9)
    for a,(name,entry) in zip(axes[2:],entries.items()):
        field=np.load(MORPHOLOGY/'calibration'/name/f'seed_{seed}.npy',allow_pickle=False)
        a.imshow(field,cmap=cmap,vmin=0,vmax=2,interpolation='nearest')
        p=entry['parameters']
        a.set_title(f'{name}  {p["fiber_organization"]}\nSize {p["fiber_size_spread"]:g}  Pore spread {p["void_dispersion"]:g}',fontsize=9)
    axes[-1].scatter([.10]*3,[.65,.50,.35],c=COLOR/255,s=90,marker='s')
    for y,s in zip((.65,.50,.35),PHASES):axes[-1].text(.20,y,s,va='center',fontsize=9)
    axes[-1].set(xlim=(0,1),ylim=(0,1))
    fig.suptitle('Transverse F1 microscopy and the fixed-composition design catalog')
    export(fig,'02_F1_reference_and_catalog')
    metrics={'fiber.complete':'Complete fiber regions','fiber.diameter_sd_px':'Fiber diameter SD (px)',
             'void.largest_component_fraction':'Largest void fraction of void area',
             'fiber.window_32px_fraction_sd':'Fiber packing variation across 32 px windows'}
    fig,panels=plt.subplots(2,2,figsize=(11,6),layout='constrained')
    rows=[]
    for ax,(name,label) in zip(panels.ravel(),metrics.items()):
        obs=[[value(read(path)['observation'],name) for path in sorted((MORPHOLOGY/'calibration'/cfg).glob('seed_*.json'))]
             for cfg in entries]
        ax.boxplot(obs,tick_labels=list(entries),patch_artist=True,boxprops={'facecolor':'#a8d0c6'})
        ax.axhline(value(read(REFERENCE_METRICS),name),color='#a24633',lw=1.1,label='F1 annotation')
        low,high=LIMITS[name]
        ax.axhline(low,color='#666666',ls='--',lw=.8)
        ax.axhline(high,color='#666666',ls='--',lw=.8,label='Registered bounds')
        ax.set_title(label)
        ax.tick_params(axis='x',labelrotation=40)
        for cfg,vals in zip(entries,obs):rows.append({'configuration_id':cfg,'metric':name,'observed_mean':mean(vals),'low':low,'high':high})
    panels[0,0].legend(frameon=False,fontsize=8)
    fig.suptitle('Geometry-only calibration across twelve realizations per design')
    export(fig,'03_F1_structural_calibration')
    csv_table(TABLE/'F1_CATALOG.csv',[{'configuration_id':name,'admitted':True,'calibration_attempts':r['attempted'],
         'accepted':r['accepted'],'minimum_pairwise_label_hamming':r['minimum_pairwise_label_hamming'],**r['parameters'],**r['descriptor_means']} for name,r in entries.items()])
    csv_table(TABLE/'F1_STRUCTURAL_FIGURE_DATA.csv',rows)


def nominal_table():
    qualifications=read(RUN/'mechanical_qualification/OBSERVED.json')['results']
    route=read(ROUTE)
    values=[]
    for name,row in sorted(qualifications.items()):
        values.append({'case':name,'axis':row['identity']['direction'],'mesh':row['identity']['mesh_level'],
           'route':row['identity']['route'],'accepted':row['accepted'],'E_MPa':row.get('E_MPa'),
           'matrix_Q90':row.get('matrix_stress_ratio',{}).get('90'),'matrix_Q95':row.get('matrix_stress_ratio',{}).get('95'),
           'matrix_Q99':row.get('matrix_stress_ratio',{}).get('99'),'elements':row.get('mesh_proof',{}).get('elements')})
    csv_table(TABLE/'NATIVE_QUALIFICATION_MESH.csv',values)
    lines=['| Case | Direction | Mesh | Extraction | Verified | Modulus (MPa) | Matrix Q95 ratio |',
          '| --- | --- | ---: | --- | --- | ---: | ---: |']
    for row in values:
        mod=f'{row["E_MPa"]:.3f}' if row['E_MPa'] is not None else 'Unavailable'
        q95=f'{row["matrix_Q95"]:.4f}' if row['matrix_Q95'] is not None else 'Unavailable'
        lines.append(f'| {row["case"].split("_")[0]} | {row["axis"]} | {row["mesh"]} | {row["route"]} | {row["accepted"]} | {mod} | {q95} |')
    doc('V0_7_7_MECHANICAL_QUALIFICATION.md',
        '# Licensed F1 explicit-void mechanics\n\n'
        'The original F1 labels carry matrix and fiber-like solids. Void interiors contain no continuum '
        'elements. Their boundary nodes belong to adjoining solid elements. For X loading, the categorical field is rotated 90 degrees counterclockwise '
        'into the already verified Y loading frame. This maps the original positive X direction to positive solver Y '
        'without changing pixel geometry. Nominal stress uses the original full square envelope. Both model directions '
        'retain one transverse pin for the connected F1 solid and otherwise permit free lateral movement.\n\n'
        f"The qualified extraction route is **{route['route']}**. The primary stress metric "
        f"qualified as **Q{route['primary_stress_quantile_if_qualified']}** if a quantile is reported. "
        'Area weighting uses native element volumes at constant thickness, with matrix-only von Mises ETABLE values '
        'and separate native phase energy and axial stress. Each accepted case passed licensed independent readback. '
        'The one-point route retains actual full endpoint fields and the five-point route uses independent solved '
        'equilibria. Mesh changes describe observed numerical sensitivity.\n\n'+'\n'.join(lines)+'\n')
    plain=[(n,r) for n,r in qualifications.items() if r['identity']['route']=='full' and r['accepted']]
    names=sorted({r['identity']['configuration_id'] for _,r in plain})
    fig,axs=plt.subplots(1,3,figsize=(12,3.7),layout='constrained')
    for i,cfg in enumerate(names):
        color=COLORS[i%len(COLORS)]
        for j,axis in enumerate(('X','Y')):
            rows=sorted([r for _,r in plain if r['identity']['configuration_id']==cfg and r['identity']['direction']==axis],
                        key=lambda r:r['identity']['mesh_level'])
            if not rows:continue
            mesh=[r['identity']['mesh_level'] for r in rows]
            axs[j].plot(mesh,[r['E_MPa'] for r in rows],'o-',color=color,label=cfg)
            if axis=='Y':
                axs[2].plot(mesh,[r['matrix_stress_ratio']['95'] for r in rows],'o-',color=color,label=cfg)
    for i,ax in enumerate(axs):
        ax.set_xticks((1,2,3),('H1','H2','H3'))
        ax.set_ylabel(('Horizontal modulus (MPa)','Vertical modulus (MPa)','Matrix Q95 / nominal stress')[i])
    axs[1].legend(frameon=False,fontsize=8)
    fig.suptitle('F1 native sensitivity on identical pixel geometries')
    export(fig,'12_native_mesh_sensitivity')
    assets=[r for n,r in plain if r['identity']['direction']=='Y' and r['identity']['mesh_level']==2][:4]
    if assets:
        fig,axes=plt.subplots(2,len(assets),figsize=(3.5*len(assets),6),layout='constrained',squeeze=False)
        representative=[]
        for i,row in enumerate(assets):
            fpath=Path(row['native_field_path'])
            if sha(fpath)!=row['independent_field_sha256']:
                raise ValueError('Native field authentication failed for rendering')
            # Element rows follow occupied Cartesian pixel-subcell positions in solver orientation.
            identity=row['identity']
            if identity['partition']=='source_reference':
                labels=np.load(REFERENCE/'evaluation_only_labels.npy',allow_pickle=False)
            else:
                labels=np.load(MORPHOLOGY/'calibration'/identity['configuration_id']/f"seed_{identity['realization']}.npy",allow_pickle=False)
            fine=np.repeat(np.repeat(np.flipud(labels),2,axis=0),2,axis=1)
            f=np.loadtxt(fpath,delimiter=',',usecols=(1,5))
            field=np.full(fine.shape,np.nan)
            occupied=fine!=2
            field[occupied]=f[:,1]
            vmax=np.nanpercentile(field,99)
            im=axes[0,i].imshow(field,origin='lower',cmap='magma',vmin=0,vmax=vmax,interpolation='nearest')
            fig.colorbar(im,ax=axes[0,i],shrink=.75,label='Element von Mises (MPa)')
            axes[0,i].set_title(identity['configuration_id']);axes[0,i].set_axis_off()
            phase=row['phase_results']
            axes[1,i].bar(('Matrix','Fiber-like'),[100*phase[k]['elastic_energy_share'] for k in ('1','2')],color=COLORS[:2])
            axes[1,i].set(ylim=(0,100),ylabel='Elastic strain energy share (%)')
            representative.append({'id':identity['configuration_id'],'field_sha256':sha(fpath),'phase':phase})
        fig.suptitle('Verified Y-loading stress and phase energy at 0.5% strain')
        export(fig,'13_native_stress_and_phase_load_sharing')
        write(FIG/'13_NATIVE_SOURCE.json',{'observations':representative})


def property_space():
    held=read(HOLD)['measurements']
    chosen=read(TARGETS)
    observed=[]
    for cfg,result in held.items():
        if cfg=='INVALID':continue
        for r in result['trials']:
            observed.append({'configuration':cfg,'seed':r['seed'],'complete':r['complete'],'E_y_MPa':r['E_y_MPa'],
                  'E_x_MPa':r['E_x_MPa'],'S_y':r['S_y'],'Y_run':r['run_keys'].get('Y'),'X_run':r['run_keys'].get('X')})
    csv_table(TABLE/'HELDOUT_MECHANICAL_RESPONSES.csv',observed)
    panels=[('E_x_MPa','Horizontal modulus (MPa)','04_directional_response'),
            ('S_y','Matrix stress concentration','05_stiffness_stress_space')]
    for x,label,name in panels:
        fig,ax=plt.subplots(figsize=(7.2,4.7),layout='constrained')
        for cfg in sorted(held):
            objects=[r for r in observed if r['configuration']==cfg and r['complete']]
            if not objects:continue
            X=[r[x] for r in objects];y=[r['E_y_MPa'] for r in objects]
            ax.scatter(X,y,s=20,color=COLORS[0],alpha=.35)
            ax.scatter(mean(X),mean(y),s=35,facecolor='white',edgecolor=COLORS[0])
            ax.annotate(cfg,(mean(X),mean(y)),fontsize=7,xytext=(4,2),textcoords='offset points')
        ax.set(xlabel=label,ylabel='Vertical modulus (MPa)')
        export(fig,name)
    fig,axs=plt.subplots(1,2,figsize=(10.5,4.2),layout='constrained',sharey=True)
    cal=read(TARGET_OBS)
    for ax,(x,label,_) in zip(axs,panels):
        for table,color in ((cal,COLORS[1]),(held,COLORS[0])):
            values=[r for cfg,c in table.items() if cfg!='INVALID' for r in c['trials'] if r['complete']]
            ax.scatter([r[x] for r in values],[r['E_y_MPa'] for r in values],s=16,alpha=.45,color=color,label='Private calibration' if table is cal else 'Held-out')
        ty=chosen['T_y_MPa'];ax.axhspan(.98*ty,1.02*ty,color='#54aa93',alpha=.16)
        opt=chosen['objectives']
        if x=='E_x_MPa' and 'T2' in opt:
            tx=opt['T2']['T_x_MPa'];ax.axvspan(.98*tx,1.02*tx,color='#6074a2',alpha=.15)
        if x=='S_y' and 'T3' in opt:ax.axvline(opt['T3']['S_limit'],color='#555',ls='--')
        ax.set_xlabel(label)
    axs[0].set_ylabel('Vertical modulus (MPa)');axs[0].legend(frameon=False,fontsize=7)
    export(fig,'06_registered_task_geometry')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('structure','nominal_table','property_space'))
    globals()[cli.parse_args().stage]()
