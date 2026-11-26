"""Authenticate and visualize actual native F1 fields at true deformation scale."""
import argparse
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

from scripts.v070_protocol import read,sha,write
from scripts.v077_analysis import ANALYSIS,HOLD,nondominated
from scripts.v077_mechanics import ROUTE
from scripts.v077_protocol import REFERENCE,REPO,RUN
from scripts.v077_reporting import COLORS,FIG,TABLE,csv_table,export,plt

POLICY=RUN/'protocol/NATIVE_FIELD_INTERPRETATION_FROZEN.json'
COMPACT=RUN/'reproducibility/native_figure_data'


def archive_case(row,source,role):
    if not row['accepted']:
        return {'role':role,'identity':row['identity'],'status':row['status']}
    identity=row['identity']
    if sha(source)!=identity['geometry_array_sha256']:
        raise ValueError('Native case source-array hash differs')
    native=Path(row['independent_reopen_directory'])
    audit=read(native/'READBACK.json')
    field_path=native/'fields.csv'
    node_path=native/'nodes.csv'
    if sha(field_path)!=row['independent_field_sha256'] or not audit['equal']['nodes.csv']:
        raise ValueError('Native field source differs from independent evidence')
    original=Path(row['source_directory'])
    if sha(node_path)!=sha(original/'nodes.csv'):
        raise ValueError('Native nodal displacements differ from authenticated source')
    fields=np.loadtxt(field_path,delimiter=',',ndmin=2)
    nodes=np.loadtxt(node_path,delimiter=',',ndmin=2)
    subdivision={1:1,2:2,3:4}[identity['mesh_level']]
    physical=np.flipud(np.load(source,allow_pickle=False))
    fine=np.repeat(np.repeat(physical,subdivision,axis=0),subdivision,axis=1)
    occupied=fine!=2
    if not np.array_equal(fields[:,1],fine[occupied]+1):
        raise ValueError('Native field ordering or material mapping differs')
    seqv=np.full(fine.shape,np.nan)
    seqv[occupied]=fields[:,5]
    distance=distance_transform_edt(occupied)/subdivision
    matrix=fine==0
    close=seqv[matrix & (distance<=2)]
    away=seqv[matrix & (distance>=8)]
    outlines=[]
    for axis in (1,2):
        for side in (0.,1.):
            line=nodes[np.isclose(nodes[:,axis],side,rtol=0,atol=1e-12)]
            line=line[np.argsort(line[:,3-axis])]
            gap=np.flatnonzero(np.diff(line[:,3-axis])>1.01/fine.shape[0])+1
            for segment in np.split(line,gap):
                if len(segment)<2:
                    continue
                xy=segment[:,1:3]
                outlines.append(np.column_stack((xy,xy+segment[:,3:5])))
    extent=np.concatenate(outlines)
    COMPACT.mkdir(parents=True,exist_ok=True)
    path=COMPACT/(identity['configuration_id']+'_'+identity['partition']+'.npz')
    np.savez_compressed(path,stress_MPa=np.float32(seqv),labels=fine,exterior_native=extent,
                        exterior_extents=np.cumsum([len(v) for v in outlines]))
    return {'role':role,'identity':identity,'status':'ACCEPTED','compact':path.relative_to(REPO).as_posix(),
            'compact_sha256':sha(path),'native_field_sha256':sha(field_path),'native_nodes_sha256':sha(node_path),
            'modulus_MPa':row['E_MPa'],'phase_results':row['phase_results'],'stress_ratio':row['matrix_stress_ratio'],
            'near_matrix_element_count':int(close.size),'far_matrix_element_count':int(away.size),
            'near_matrix_mean_MPa':float(close.mean()) if close.size else None,
            'far_matrix_mean_MPa':float(away.mean()) if away.size else None,
            'peak_abs_UX':float(np.max(abs(nodes[:,3]))),'peak_abs_UY':float(np.max(abs(nodes[:,4])))}


def archive_curves():
    data=[]
    for basename in read(POLICY)['qualification_native_full']:
        path=RUN/'directional_mechanics'/f'{basename}.json'
        if not path.is_file():
            continue
        result=read(path)
        for strain,signed in zip(result.get('engineering_strains',[]),result.get('nominal_MPa',[])):
            i=result['identity']
            data.append({'case':basename,'configuration':i['configuration_id'],'direction':i['direction'],
                         'mesh':i['mesh_level'],'engineering_strain':strain,'nominal_stress_MPa':signed,
                         'native_result_sha256':result['native_result_sha256'],'status':result['status']})
    csv_table(TABLE/'NATIVE_FIVE_CHECKPOINTS.csv',data)


def selections(stage):
    plan=read(POLICY)
    route=read(ROUTE) if stage!='qualification' else {}
    results=[]
    for chosen in plan['geometry_interpretation']:
        cfg,part,seed=(chosen[k] for k in ('configuration_id','partition','realization'))
        if part=='target' and stage=='qualification':
            continue
        mode=route['route'] if part=='target' else 'full'
        source=(REFERENCE/'evaluation_only_labels.npy' if part=='source_reference' else
                RUN/('morphology_qualification/calibration' if part=='geometry' else 'target_mechanics/geometry')/cfg/f'seed_{seed}.npy')
        path=RUN/'directional_mechanics'/f'{cfg}_{seed}_Y_H2_{mode}.json'
        if path.is_file():
            results.append((read(path),source,chosen['role']))
    if stage!='final':
        return results
    held=read(HOLD)['measurements']
    primary=read(ANALYSIS)['primary']
    selected=set()
    for task in ('T2','T3'):
        task_rows=primary['catalog_scores'].get(task,{})
        points={}
        for cfg,data in task_rows.items():
            valid=[v for v in data['attempts'] if v['scored']]
            if valid:
                points[cfg]=[float(np.mean([abs(v['ey']) for v in valid])),float(np.mean([
                    abs(v['ex']) if task=='T2' else v['violation'] for v in valid]))]
        for cfg in nondominated(points):
            case=held[cfg]['trials'][0]
            if not case['complete']:
                continue
            if cfg not in selected:
                source=REPO/case['geometry']['source_array_path']
                path=RUN/'directional_mechanics'/f'{cfg}_{case["seed"]}_Y_H2_{route["route"]}.json'
                results.append((read(path),source,f'{task} observed nondominated representative'))
                selected.add(cfg)
            break
    return results


def render(records):
    accepted=[v for v in records if v['status']=='ACCEPTED']
    if not accepted:return
    values=[]
    for r in accepted:
        path=REPO/r['compact']
        if sha(path)!=r['compact_sha256']:
            raise ValueError('Compact native image has changed')
        with np.load(path,allow_pickle=False) as src:
            values.append({k:src[k] for k in src.files})
    limit=float(np.nanpercentile(np.concatenate([v['stress_MPa'].reshape(-1) for v in values]),99))
    fig,axes=plt.subplots(2,len(values),figsize=(3.0*len(values),5.5),squeeze=False,layout='constrained')
    for i,(item,arrays) in enumerate(zip(accepted,values)):
        stress=arrays['stress_MPa']
        im=axes[0,i].imshow(stress,origin='lower',cmap='magma',vmin=0,vmax=limit,interpolation='nearest',extent=(0,1,0,1))
        axes[0,i].set_title(item['identity']['configuration_id']+'\n'+item['identity']['partition'].replace('_',' '),fontsize=9)
        axes[0,i].set_xticks([]);axes[0,i].set_yticks([])
        start=0
        for stop in arrays['exterior_extents']:
            outline=arrays['exterior_native'][start:stop]
            axes[0,i].plot(outline[:,0],outline[:,1],color='white',alpha=.65,lw=.6)
            axes[0,i].plot(outline[:,2],outline[:,3],color='#70ddd1',lw=.85)
            start=stop
        phases=item['phase_results']
        axes[1,i].bar(('Matrix','Fiber-like'),[100*phases[k]['elastic_energy_share'] for k in ('1','2')],color=COLORS[:2])
        axes[1,i].set_ylim(0,100)
        if not i:axes[1,i].set_ylabel('Elastic strain energy (%)')
    fig.colorbar(im,ax=axes[0,:],shrink=.78,label='Element von Mises stress (MPa)')
    fig.suptitle('Native Y-loading fields at 0.5% strain. Cyan lines show true-scale outer deformation.')
    export(fig,'13_native_stress_and_phase_load_sharing')


def build(stage):
    previous=FIG/'13_NATIVE_SOURCE.json'
    if stage=='replot':
        render(read(previous)['observations'])
        return
    archive_curves()
    records=[archive_case(*entry) for entry in selections(stage)]
    summaries=[]
    for r in records:
        if r['status']!='ACCEPTED':continue
        p=r['phase_results']
        summaries.append({'configuration':r['identity']['configuration_id'],'partition':r['identity']['partition'],
                          'role':r['role'],'modulus_MPa':r['modulus_MPa'],'near_matrix_mean_MPa':r['near_matrix_mean_MPa'],
                          'far_matrix_mean_MPa':r['far_matrix_mean_MPa'],'near_matrix_element_count':r['near_matrix_element_count'],
                          'far_matrix_element_count':r['far_matrix_element_count'],'matrix_energy_share':p['1']['elastic_energy_share'],
                          'fiber_energy_share':p['2']['elastic_energy_share'],'native_field_sha256':r['native_field_sha256']})
    write(previous,{'stage':stage,'selection_policy_sha256':sha(POLICY),'observations':records})
    csv_table(TABLE/'NATIVE_PHASE_STRESS_AND_VOID_DISTANCE.csv',summaries)
    render(records)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('qualification','target','final','replot'))
    build(cli.parse_args().stage)
