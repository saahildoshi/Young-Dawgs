"""Licensed direction-specific F1 mechanics and native matrix stress extraction."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil

import numpy as np
import psutil

from metamaterial_eval.simulation.three_phase_elastic import (
    constraints_solid, reopen_solid, solid_mesh, source_solid, validate_solid_mesh, write_solid_mesh,
)
from scripts.v070_protocol import REPO, read, sha, write
from scripts.v077_catalog import CATALOG as STRUCTURAL_CATALOG, realize
from scripts.v077_geometry import CALIBRATION_SEEDS, GENERATOR, MORPHOLOGY, POLICY
from scripts.v077_protocol import BASE, DOC, REFERENCE, RUN, SEEDS, SOURCE, V074, now

PROTOCOL = RUN/'protocol/PROTOCOL.json'
CATALOG = RUN/'design_catalog/STUDY_CATALOG_FROZEN.json'
ROUTE = RUN/'mechanical_qualification/ROUTE_FROZEN.json'
PREREG = RUN/'mechanical_qualification/NUMERICAL_PLAN_FROZEN.json'
FINAL = RUN/'heldout_evaluation/FINAL_DECISIONS_FROZEN.json'
ENGINE_FILES = ('scripts/v071_mechanics.py','metamaterial_eval/simulation/three_phase_elastic.py',
                'metamaterial_eval/simulation/composite_elastic.py')
ROUTES = {'scalar':[.005], 'full':[.001,.002,.003,.004,.005]}
MATERIAL = {1:{'E_MPa':1000.,'nu':.3},2:{'E_MPa':10000.,'nu':.3}}


def weighted_quantile(values,weights,fraction):
    x=np.asarray(values)
    w=np.asarray(weights)
    if (x.ndim!=1 or x.shape!=w.shape or not x.size or not np.isfinite(x).all() or
            not np.isfinite(w).all() or np.any(w<=0) or not 0<=fraction<=1):
        raise ValueError('Invalid area-weighted stress observations')
    order=np.argsort(x,kind='stable')
    cdf=np.cumsum(w[order])
    index=np.searchsorted(cdf,fraction*cdf[-1],side='left')
    return float(x[order[index]])


def load_frame(labels,direction,level):
    if direction not in ('X','Y') or level not in (1,2,3):
        raise ValueError('Unknown direction or mesh level')
    original=np.rot90(labels).copy() if direction=='X' else labels
    # Same pixels and direct quarter-pixel subdivision; inherited mesher uses factor two.
    model=np.repeat(np.repeat(original,2,axis=0),2,axis=1) if level==3 else original
    mesh=solid_mesh(model,min(level,2))
    return mesh, {'axis':direction,'readback_axis':'Y','geometry_transform':'90-degree CCW' if direction=='X' else 'identity',
                  'refinement_per_source_axis':(1,2,4)[level-1]}


def control_array(name,direction):
    a=np.zeros((32,32),dtype=np.uint8)
    materials={mid:props.copy() for mid,props in MATERIAL.items()}
    expected=None
    if name=='homogeneous':
        expected=1000.
    elif name in ('parallel_two_solids','parallel_void'):
        a[:,:16]=1 if name=='parallel_two_solids' else 2
        # The known parallel idealization has zero Poisson contraction.
        if name=='parallel_two_solids':
            for props in materials.values():
                props['nu']=0.
        expected=5500. if name=='parallel_two_solids' else 500.
        if direction=='X':
            a=np.rot90(a,-1).copy()
    elif name=='local_void':
        y,x=np.ogrid[:32,:32]
        a[(x-15)**2+(y-16)**2<=36]=2
        a[(x-24)**2+(y-20)**2<=16]=1
    else:
        raise ValueError('Unknown F1 mechanical control')
    return a,materials,expected


def engine():
    reg=read(PROTOCOL)
    for rel,expected in reg['inherited_code'].items():
        if sha(REPO/rel)!=expected:
            raise ValueError(f'Inherited native evaluator changed: {rel}')
    spec=importlib.util.spec_from_file_location('v077_licensed_engine',REPO/'scripts/v071_mechanics.py')
    native=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    native.RUN,native.BASE,native.DOC=RUN,BASE,DOC
    return native


def source_path(name):
    return RUN/'directional_mechanics'/f'{name}.json'


def paths(identity):
    name=f'{identity["configuration_id"]}_{identity["realization"]}_{identity["direction"]}_H{identity["mesh_level"]}_{identity["route"]}'
    return name,BASE/name


def model_for(identity,array):
    if identity['partition']=='control':
        return control_array(identity['configuration_id'],identity['direction'])
    return np.load(array,allow_pickle=False), MATERIAL, None


def exact_file_hashes(directory, names):
    return {name:sha(directory/name) for name in names}


def extract_verified(source,post,mesh,props,expected,identity):
    steps=ROUTES[identity['route']]
    c=np.loadtxt(post/'curve.csv',delimiter=',',ndmin=2)
    n=np.loadtxt(post/'nodes.csv',delimiter=',',ndmin=2)
    f=np.loadtxt(post/'fields.csv',delimiter=',',ndmin=2)
    conn=np.loadtxt(post/'connectivity.csv',delimiter=',',ndmin=2)
    counts=np.loadtxt(post/'native_counts.csv',delimiter=',',usecols=(0,1,2))
    if c.shape!=(len(steps),12) or n.shape!=(len(mesh['nodes']),5) or f.shape!=(len(mesh['quads']),12):
        raise ValueError('Unexpected native field dimensions')
    inventory=(source/'inventory.txt').read_text(errors='replace')
    material_list={int(mid):{'E_MPa':float(E),'nu':float(nu)} for mid,E,nu in re.findall(
        r'MATERIAL NUMBER\s+(\d+)\s+TEMP\s+EX\s+([+\-\d.Ee]+)\s+TEMP\s+PRXY\s+([+\-\d.Ee]+)',inventory)}
    strains=-c[:,2]
    nominal=-c[:,5] # full signed reaction magnitude divided by 1×1 envelope area
    magnitude=c[-1,5]
    solid_fraction=float(np.mean(mesh['source']!=2))
    slope=float(np.polyfit(strains,nominal,1)[0]) if len(c)>1 else float(nominal[-1]/strains[-1])
    sxx,syy,sxy,seqv=f[:,2:6].T
    volumes,energies=f[:,-1],f[:,-2]
    err=read(post/'READBACK.json')
    mats=np.array([1,2])
    checks={
        'licensed_source_and_readback':all(read(p/'EXECUTION.json')['native_process_ok'] and
             read(p/'EXECUTION.json')['solver_release']=='2024 R1' for p in (source,post)),
        'independent_exports_identical':all(err['equal'].values()) and err['source_unchanged'],
        'native_counts_match':np.array_equal(counts,[len(steps),len(mesh['nodes']),len(mesh['quads'])]),
        'native_nodes':np.array_equal(n[:,0],np.arange(1,len(n)+1)) and np.allclose(n[:,1:3],mesh['nodes'],rtol=0,atol=1e-12),
        'native_elements':np.array_equal(f[:,0],np.arange(1,len(f)+1)) and np.array_equal(f[:,1],mesh['materials']),
        'native_connectivity':conn.shape==(len(f),5) and np.array_equal(conn[:,1:],mesh['quads']+1),
        'finite_native_fields':all(np.isfinite(k).all() for k in (c,n,f)),
        'exact_native_constraints':constraints_solid(inventory,mesh)['passed'],
        'native_material_values':material_list==props,
        'native_plane_stress':bool(re.search(r'KEYOPT\(\s*1-\s*6\)=\s*0\s+0\s+3\s+0\s+0\s+0',inventory)),
        'prescribed_native_displacement':np.allclose(strains,steps,rtol=0,atol=1e-9)
           and np.allclose(c[:,1],steps,rtol=0,atol=1e-9) and np.max(abs(c[:,2]-c[:,3]))<1e-9 and np.max(abs(c[:,4]))<1e-9,
        'positive_stress_energy':all(nominal>0) and all(c[:,8]>0),
        'signed_reaction_and_balance':all(c[:,6]>0) and np.max(abs(c[:,5]+c[:,6])/nominal)<.001,
        'negligible_pin_reaction':np.max(abs(c[:,7])/nominal)<.001,
        'energy_work':np.max(abs(c[:,8]-.5*nominal*strains)/c[:,8])<.001,
        'solid_area_void_excluded':np.allclose(c[:,9],solid_fraction,rtol=0,atol=1e-8) and abs(volumes.sum()-solid_fraction)<1e-8,
        'phase_area_matches_labels':all(abs(volumes[f[:,1]==mid].sum()-np.mean(mesh['source']==mid-1))<1e-8 for mid in mats),
        'envelope_stress_matches_solid_integral':abs(np.sum(syy*volumes)-magnitude)/abs(magnitude)<.001,
        'total_elastic_energy_from_elements':abs(energies.sum()-c[-1,8])/c[-1,8]<.001,
        'linear_from_origin':np.max(abs(nominal-slope*strains))/nominal[-1]<1e-5,
    }
    if expected is not None:
        checks['analytic_control'] = abs(slope-expected)/expected < .005
    phase={}
    for mid,props_i in props.items():
        active=f[:,1]==mid
        if not np.any(active):
            continue
        E,nu=props_i['E_MPa'],props_i['nu']
        strain_hat=np.column_stack(((sxx[active]-nu*syy[active])/E,
            (syy[active]-nu*sxx[active])/E,2*(1+nu)*sxy[active]/E))
        actual=f[active,6:9]
        rel=np.max(abs(actual-strain_hat))/max(np.max(abs(actual)),1e-12)
        checks[f'phase_{mid}_native_constitutive']=rel<1e-4 and np.max(abs(f[active,9]))<1e-6
        phase[str(mid)]={'element_count':int(active.sum()),'solid_area_fraction':float(volumes[active].sum()/volumes.sum()),
            'mean_signed_axial_MPa':float(np.average(syy[active],weights=volumes[active])),
            'mean_axial_strain':float(np.average(actual[:,1],weights=volumes[active])),
            'area_weighted_equivalent_stress_MPa':{str(q):weighted_quantile(seqv[active],volumes[active],q/100) for q in (50,90,95,99)},
            'elastic_energy_share':float(energies[active].sum()/energies.sum()),'constitutive_relative_error':float(rel)}
    ratio={q:val/float(nominal[-1]) for q,val in phase['1']['area_weighted_equivalent_stress_MPa'].items()}
    if identity['configuration_id']=='homogeneous':
        checks['uniform_matrix_stress']=abs(ratio['95']-1)<1e-4 and np.ptp(seqv)<1e-7
    if identity['configuration_id']=='local_void':
        checks['pore_nonuniform_matrix_stress']=ratio['95']>1 and phase['1']['area_weighted_equivalent_stress_MPa']['99']>phase['1']['area_weighted_equivalent_stress_MPa']['50']
    return {'accepted':bool(all(checks.values())),'checks':{k:bool(v) for k,v in checks.items()},
            'E_MPa':slope,'matrix_stress_ratio':ratio,'phase_results':phase,'native_curve':c.tolist(),
            'engineering_strains':strains.tolist(),'nominal_MPa':nominal.tolist(),
            'native_result_sha256':sha(source/'elastic.rst'),'native_database_sha256':sha(source/'model.db'),
            'source_directory':str(source),'independent_reopen_directory':str(post),
            'stress_convention':'native element-associated PLANE182 ETABLE S,EQV; area-weighted inverse CDF of matrix elements only'}


def authorize(identity):
    protocol=read(PROTOCOL)
    if protocol['native_evaluator_sha256']!=sha(__file__) or protocol['catalog_sha256']!=sha(CATALOG):
        raise ValueError('Native evaluator or catalog differs from the registered identity')
    part=identity['partition']
    if part=='heldout':
        if not FINAL.exists():
            raise ValueError('Held-out mechanical response is sealed')
        record=read(FINAL)
        if record['study_protocol_sha256']!=sha(RUN/'protocol/EXPERIMENT_FROZEN.json') or any(
            sha(REPO/p)!=h for p,h in record['decision_files'].items()):
            raise ValueError('Held-out decision seal failed')
    if part in ('target','development','heldout') and int(identity['realization']) not in SEEDS[part]:
        raise ValueError('Wrong seed partition')
    if part=='geometry' and int(identity['realization']) not in CALIBRATION_SEEDS:
        raise ValueError('Wrong seed for geometry proof')


def solve_case(configuration,realization,partition,direction,level,route,array=None):
    identity={'configuration_id':configuration,'realization':str(realization),'partition':partition,
              'direction':direction,'mesh_level':level,'route':route,'protocol_sha256':sha(PROTOCOL),
              'catalog_sha256':sha(CATALOG),'geometry_array_sha256':sha(array) if array else None}
    authorize(identity)
    name,source=paths(identity)
    record=source_path(name)
    key=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    cache=RUN/'mechanical_cache'/f'{key}.json'
    if record.exists():
        old=read(record)
        if old['identity']!=identity or not cache.exists() or read(cache)['record_sha256']!=sha(record):
            raise ValueError(f'Scientific cache identity changed: {name}')
        if old['accepted'] and (sha(source/'elastic.rst')!=old['native_result_sha256'] or sha(source/'model.db')!=old['native_database_sha256']):
            raise ValueError(f'Cached native file changed: {name}')
        return old,True
    if source.exists():
        raise RuntimeError(f'Preserved prior partial native attempt: {name}')
    result={'accepted':False,'identity':identity,'mechanical_key':key,'status':'NATIVE_FAILURE'}
    try:
        limit=read(PROTOCOL)['resource_limits']['raw_storage_budget_bytes']
        if sum(p.stat().st_size for p in BASE.rglob('*') if p.is_file())>=limit:
            raise RuntimeError('Registered raw storage budget reached')
        actual,properties,expected=model_for(identity,array)
        mesh,frame=load_frame(actual,direction,level)
        proof=validate_solid_mesh(mesh)
        source.mkdir(parents=True,exist_ok=False)
        write_solid_mesh(mesh,source/'mesh.inp')
        deck=source_solid(mesh,properties,ROUTES[route])
        (source/'input.inp').write_text(deck,encoding='ascii',newline='\n')
        inputs=exact_file_hashes(source,('input.inp','mesh.inp'))
        write(source/'MODEL.json',{'identity':identity,'frame':frame,'mesh':proof,'materials':properties,'input_hashes':inputs})
        executable=engine()
        if not executable.execute(source):
            raise RuntimeError('Licensed source solve failed')
        post=BASE/(name+'_read01')
        post.mkdir(exist_ok=False)
        originals=exact_file_hashes(source,('elastic.rst','model.db'))
        (post/'input.inp').write_text(reopen_solid(mesh,ROUTES[route],source),encoding='ascii',newline='\n')
        write(post/'MODEL.json',{'read_only':True,'native_originals':originals})
        if not executable.execute(post,True):
            raise RuntimeError('Independent licensed RST reopening failed')
        files=('curve.csv','nodes.csv','fields.csv','connectivity.csv','native_counts.csv')
        exported=exact_file_hashes(source,files)
        independent=exact_file_hashes(post,files)
        proof={'source_unchanged':originals==exact_file_hashes(source,tuple(originals)) and inputs==exact_file_hashes(source,tuple(inputs)),
               'equal':{f:exported[f]==independent[f] for f in files},'export_sha256':independent}
        write(post/'READBACK.json',proof)
        write(RUN/'native_result_manifests'/post.name/'READBACK.json',proof)
        result.update(extract_verified(source,post,mesh,properties,expected,identity))
        compact=RUN/'native_result_manifests'/name
        file_names=(*originals,*inputs,*files,'solver.out')
        write(compact/'NATIVE_ARTIFACTS.json',{fname:{'path':str(source/fname),'sha256':sha(source/fname),
              'bytes':(source/fname).stat().st_size} for fname in file_names})
        shutil.copyfile(post/'curve.csv',compact/'curve.csv')
        result.update(status='ACCEPTED' if result['accepted'] else 'REJECTED_NATIVE_CHECKS',
                      frame=frame,mesh_proof=validate_solid_mesh(mesh), native_field_path=str(post/'fields.csv'),
                      independent_field_sha256=independent['fields.csv'])
    except (ValueError,RuntimeError,FileNotFoundError) as ex:
        result['error']=str(ex)
        if re.search(r'budget|resource|another native|insufficient|disk',str(ex),re.I):
            result['status']='RESOURCE_OR_EXECUTION_HOLD'
    write(record,result)
    write(cache,{'record':record.relative_to(REPO).as_posix(),'record_sha256':sha(record),'identity':identity})
    print(name,result['status'],result.get('E_MPa'),[k for k,v in result.get('checks',{}).items() if not v],flush=True)
    return result,False


def register():
    if PROTOCOL.exists() or PREREG.exists():
        raise FileExistsError('Native qualification already registered')
    structural=read(STRUCTURAL_CATALOG)
    entries=structural['entries']
    admitted=sorted(entries)[:12]
    catalog={**structural,'entries':{cfg:entries[cfg] for cfg in admitted},
             'structural_catalog_sha256':sha(STRUCTURAL_CATALOG),
             'capacity_rule':'First 12 eligible stable IDs in the frozen prospective list; admission is geometry-only.',
             'geometry_eligible_capacity_reserve':sorted(set(entries)-set(admitted)),
             'frozen_utc':now()}
    fund=read(RUN/'protocol/FOUNDATION.json')
    ids=list(catalog['entries'])
    orders={'baseline':next((n for n in ('F00','F01','F02') if n in ids),ids[0]),
            'void_dispersion':next((n for n in ('F06','F13','F05') if n in ids),ids[len(ids)//2]),
            'directional':next((n for n in ('F09','F10','F11','F12') if n in ids),ids[-1])}
    historic={item.name:sha(item) for item in (V074/'f1/mechanical_response').glob('*.json')}
    if len(historic)!=7:
        raise ValueError('Unexpected prior F1 native result count')
    write(CATALOG,catalog)
    write(PREREG,{'recorded_utc':now(),'inherited_F1_source_results_sha256':historic,
        'controls':['homogeneous','parallel_two_solids','parallel_void','local_void'],'controls_both_directions':True,
        'paired_mesh_geometry':orders,'geometry_seed':CALIBRATION_SEEDS[0],
        'H3_pair':['reference',orders['void_dispersion']],'H3_directions':['X','Y'],
        'H2_route_cases':['reference',orders['baseline'],orders['void_dispersion']],
        'route_E_relative_limit':.0005,'route_Q_relative_limit':.001,
        'stress_metric_primary':95,'prospective_fallback':90,'H2_H3_stress_relative_limit':.035,
        'H3_basis':'Exact 4x4 categorical subdivision. H2 257012 elements and H3 1028048. One-direction-at-a-time H3 with native resource supervision. Reserve at least 24 GiB available RAM at launch.'})
    write(PROTOCOL,{**fund,'catalog_sha256':sha(CATALOG),'native_evaluator_sha256':sha(__file__),
          'inherited_code':{name:sha(REPO/name) for name in ENGINE_FILES},'material':MATERIAL,
          'strain_checkpoints':ROUTES['full'],'mechanical_preflight_utc':now(),
          'field_quantile':'Area-weighted lowest empirical value with cumulative matrix area >= quantile',
          'resource_policy':'Registered serial campaign, source and independent native reopen each count separately.'})


def compare_routes():
    if ROUTE.exists():
        raise FileExistsError('Native route already frozen')
    plan=read(PREREG)
    seed=plan['geometry_seed']
    assets={'reference':REFERENCE/'evaluation_only_labels.npy'}
    for cfg in sorted(set(plan['paired_mesh_geometry'].values())):
        assets[cfg]=MORPHOLOGY/'calibration'/cfg/f'seed_{seed}.npy'
    accepted={}
    for c in plan['controls']:
        for axis in ('Y','X'):
            result,_=solve_case(c,'analytic','control',axis,1,'full')
            accepted[f'{c}_{axis}']=result['accepted']
    if not all(accepted.values()):
        write(ROUTE,{'route':None,'controls':accepted,'hold':'A required analytic native control failed'})
        return
    results={}
    for cfg,a in assets.items():
        part='source_reference' if cfg=='reference' else 'geometry'
        realization='original' if cfg=='reference' else seed
        for axis in ('Y','X'):
            levels={1:['full'],2:['full','scalar'] if cfg in plan['H2_route_cases'] else ['full']}
            if cfg in plan['H3_pair'] and psutil.virtual_memory().available>=24*2**30:
                levels[3]=['full']
            for level,routes in levels.items():
                for route in routes:
                    result,_=solve_case(cfg,realization,part,axis,level,route,a)
                    results[f'{cfg}_{axis}_{level}_{route}']=result
                    write(RUN/'mechanical_qualification/OBSERVED.json',{'controls':accepted,'results':results})
    route_pairs=[]
    for cfg in dict.fromkeys(plan['H2_route_cases']):
        for axis in ('X','Y'):
            pair=[results[f'{cfg}_{axis}_2_{r}'] for r in ('full','scalar')]
            both=all(x['accepted'] for x in pair)
            diff_e=abs(pair[0]['E_MPa']-pair[1]['E_MPa'])/pair[0]['E_MPa'] if both else None
            qdiff={q:abs(pair[0]['matrix_stress_ratio'][q]-pair[1]['matrix_stress_ratio'][q])/pair[0]['matrix_stress_ratio'][q]
                   for q in ('90','95','99')} if both else {}
            route_pairs.append({'configuration':cfg,'direction':axis,'E_relative_difference':diff_e,'stress_relative_differences':qdiff})
    h3=[]
    for name in plan['H3_pair']:
        axis='Y'
        h2=results.get(f'{name}_{axis}_2_full')
        fine=results.get(f'{name}_{axis}_3_full')
        if h2 and fine and h2['accepted'] and fine['accepted']:
            h3.append({'case':name,'stress_relative_differences':{q:abs(h2['matrix_stress_ratio'][q]-fine['matrix_stress_ratio'][q])/fine['matrix_stress_ratio'][q]
                       for q in ('90','95','99')}})
    good_q=lambda q:len(h3)==len(plan['H3_pair']) and all(r['stress_relative_differences'][str(q)]<=plan['H2_H3_stress_relative_limit'] for r in h3)
    chosen_q=next((q for q in (plan['stress_metric_primary'],plan['prospective_fallback']) if good_q(q)),None)
    full_ok=all(row['accepted'] for key,row in results.items() if key.endswith('_2_full'))
    scalar_ok=all(r['E_relative_difference'] is not None and r['E_relative_difference']<=plan['route_E_relative_limit']
          and max(r['stress_relative_differences'].values())<=plan['route_Q_relative_limit'] for r in route_pairs)
    write(ROUTE,{'frozen_utc':now(),'route':'scalar' if full_ok and scalar_ok else ('full' if full_ok else None),
                 'primary_stress_quantile_if_qualified':chosen_q,'primary_stress_unresolved':chosen_q is None,
                 'controls':accepted,'one_vs_five':route_pairs,'H2_vs_H3_matrix_stress':h3,
                 'qualification_sha256':sha(RUN/'mechanical_qualification/OBSERVED.json'),
                 'study_direction_qualification':'X is the original positive image-x loading axis after explicit CCW transform; Y is native.'})


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('register','qualify'))
    args=cli.parse_args()
    (register if args.stage=='register' else compare_routes)()
