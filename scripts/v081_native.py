"""Run registered v0.8.1 geometry slots through the qualified licensed route."""
import argparse
from pathlib import Path
from time import perf_counter

import psutil

from metamaterial_eval.simulation.mesh_artifacts import artifact_root
from scripts.v077_geometry import load_generator
from scripts.v078_mechanics import ENGINE, ENGINE_FILES, accepted_modulus, phase_summary, score_pair
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, read, table, write

RUN = ROOT / 'experiments/pipeline_v0.8.1/run_001'
PLAN = RUN / 'protocol/REGISTRATION.json'
PROTOCOL = RUN / 'protocol/PROTOCOL.json'
RAW = artifact_root() / 'solver/v081/run_001'
GIB = 2**30
AXES = ('X', 'Y')


def register():
    cfg = read(PLAN)
    historic = campaign(8) / 'reproducibility/tables/HELDOUT_STRUCTURAL_OUTCOMES.csv'
    ablations = campaign(9) / 'mechanism_ablations/ABLATION_OUTCOMES.json'
    ext = {(r['field'], int(r['seed'])): r for r in table(historic) if r['condition']=='B_EXTENDED'}
    items = []
    for field, seeds in cfg['extended'].items():
        for seed in seeds:
            row = ext[field, seed]
            items.append(slot(field, 'B_EXTENDED', seed, row['geometry_path'], row['array_sha256'],
                              row['accepted']=='True', float(row['strict_loss'])))
    lookup = {(r['field'], r['method'], r['seed']):r for r in read(ablations)['observations']}
    cohort = cfg['mechanism']
    for seed in cohort['archived_seeds']:
        for field in cohort['fields']:
            for arm in cohort['arms']:
                row = lookup[field,arm,seed]
                items.append(slot(field,arm,seed,row.get('array'),row.get('array_sha256'),
                                  row['eligible'],row.get('strict_loss')))
    index = RUN/'protocol/HISTORICAL_NATIVE_COHORT.json'
    if index.exists():
        raise FileExistsError(index)
    for row in items:
        if row['array']:
            assert sha(ROOT/row['array'])==row['sha256']
    write(index,{'registration_sha256':sha(PLAN),'observations':items,
                 'archived_heldout_sha256':sha(historic),'archived_ablation_sha256':sha(ablations)})
    limits=cfg['native']
    write(PROTOCOL,{'registration_sha256':sha(PLAN),'evaluator_sha256':sha(ENGINE),
        'inherited_code':{f:sha(ROOT/f) for f in ENGINE_FILES},
        'resource_limits':{'raw_storage_budget_bytes':limits['raw_GiB']*GIB,
         'disk_reserve_bytes':limits['reserve_GiB']*GIB,'maximum_native_jobs':2*limits['max_source'],
         'native_campaign_seconds':limits['minutes']*60,'solve_timeout_s':1800,'readback_timeout_s':900}})
    print('Authenticated historical native slots:',len(items),flush=True)


def slot(field, arm, seed, array, digest, eligible, loss, mesh=2, reference=False):
    return {'field':field,'arm':arm,'seed':seed,'array':array,'sha256':digest,
            'eligible':eligible,'strict_loss':loss,'mesh':mesh,'reference':reference}


def prior_cache():
    records={}
    for base in (campaign(7),campaign(8),campaign(9)):
        for path in sorted((base/'directional_mechanics').glob('*.json')):
            row=read(path)
            if not row.get('accepted'):
                continue
            key=row['identity']
            if key['route']=='scalar':
                records.setdefault((key['geometry_array_sha256'],key['direction'],key['mesh_level']),path)
    return records


def verify_prior(path):
    record=read(path)
    original=Path(record['source_directory'])
    for p,key in ((original/'elastic.rst','native_result_sha256'),
                  (original/'model.db','native_database_sha256'),
                  (Path(record['native_field_path']),'independent_field_sha256')):
        if not p.is_file() or sha(p)!=record[key]:
            return None
    return record


def referenced(field, mesh):
    refs={}
    for axis in AXES:
        path=campaign(8)/'directional_mechanics'/f'{field}_REF_reference_{axis}_H{mesh}_scalar.json'
        if path.is_file():
            row=verify_prior(path)
            if row:
                refs[axis]=row
    return refs


def resources(mesh, options, directions=1):
    free=psutil.disk_usage(str(RAW)).free
    used=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file())
    receipt_count=len([p for p in RAW.glob('*/process_receipt.json') if '_read01' not in p.parent.name])
    estimate=(1.05 if mesh==2 else 4.1)*GIB*directions
    return (receipt_count+directions<=options['max_source'] and used+estimate<=options['raw_GiB']*GIB
            and free-estimate>=options['reserve_GiB']*GIB and psutil.virtual_memory().available>=options['memory_GiB']*GIB)


def evaluate(name, index, arms=None, *, strain=False):
    output=RUN/name/'NATIVE_RESULTS.json'
    payload=read(index)
    config=read(PLAN)
    policy=read(PROTOCOL)
    assert policy['evaluator_sha256']==sha(ENGINE) and policy['registration_sha256']==sha(PLAN)
    assert payload['registration_sha256']==sha(PLAN)
    rows=[r for r in payload['observations'] if arms is None or r['arm'] in arms]
    lookup={} if strain else prior_cache()
    prefix='V081PS_' if strain else 'V081_'
    RAW.mkdir(parents=True,exist_ok=True)
    engine=load_generator(ENGINE)
    engine.RUN, engine.DOC, engine.BASE, engine.PROTOCOL, engine.CATALOG = RUN, ROOT/'docs/pipeline_v0.8.1', RAW, PROTOCOL, index
    if strain:
        from scripts.v081_strain import source, extract
        engine.source_solid,engine.extract_verified=source,extract
    results=read(output)['observations'] if output.is_file() else []
    completed={(r['field'],r['arm'],r['seed'],r['mesh']) for r in results}
    known={}
    phase_refs={}
    blocked=set()
    if name in ('mesh_verification','constitutive_sensitivity'):
        for field in {r['field'] for r in rows}:
            subset=[r for r in rows if r['field']==field and r['eligible']]
            missing=set()
            for row in subset:
                for axis in AXES:
                    key=(row['sha256'],axis,row['mesh'])
                    part=prefix+row['sha256'][:20]
                    compact=engine.source_path(f"{part}_{row['seed']}_{axis}_H{row['mesh']}_scalar")
                    if key not in lookup and not compact.exists():
                        missing.add(key)
            if missing and not resources(subset[0]['mesh'],config['native'],len(missing)):
                blocked.add(field)

    authorized={}
    for r in rows:
        if r['eligible']:
            key=prefix+r['sha256'][:20]
            authorized[key,r['seed'],r['mesh']]=r['sha256']

    def check(identity):
        token=(identity['configuration_id'],int(identity['realization']),identity['mesh_level'])
        if (authorized.get(token)!=identity['geometry_array_sha256']
                or identity['direction'] not in AXES or identity['route']!='scalar'):
            raise ValueError('Native request is outside the registered cohort')
    engine.authorize=check

    def measure(row,axis):
        key=(row['sha256'],axis,row['mesh'])
        if key in known:
            return known[key]
        if key in lookup:
            path=lookup[key]
            old=verify_prior(path)
            if old:
                known[key]=(old,'AUTHENTICATED_EXACT_REUSE',path.relative_to(ROOT).as_posix())
                return known[key]
        path=ROOT/row['array']
        assert sha(path)==row['sha256']
        case=prefix+row['sha256'][:20]
        identity={'configuration_id':case,'realization':str(row['seed']),'direction':axis,
                  'mesh_level':row['mesh'],'route':'scalar'}
        stem,_=engine.paths(identity)
        compact=engine.source_path(stem)
        if not compact.is_file() and (row['field'] in blocked or not resources(row['mesh'],config['native'])):
            return None,'RESOURCE_HOLD',None
        native,cached=engine.solve_case(case,row['seed'],name,axis,row['mesh'],'scalar',path)
        result=(native,'LOCAL_EXACT_REUSE' if cached else native['status'],compact.relative_to(ROOT).as_posix())
        known[key]=result
        return result

    for row in rows:
        slot_id=(row['field'],row['arm'],row['seed'],row['mesh'])
        if slot_id in completed:
            continue
        ref_key=(row['field'],row['mesh'])
        if ref_key not in phase_refs:
            phase_refs[ref_key]={} if strain else referenced(*ref_key)
        ref=phase_refs[ref_key]
        observations={axis:measure(row,axis) if row['eligible'] else (None,'STRUCTURAL_FAILURE',None) for axis in AXES}
        if row['reference']:
            phase_refs[ref_key]={axis:observations[axis][0] for axis in AXES}
            ref=phase_refs[ref_key]
        result=[accepted_modulus(observations[axis][0]) for axis in AXES]
        target=[accepted_modulus(ref.get(axis)) for axis in AXES]
        results.append(row | {'Ex_MPa':result[0],'Ey_MPa':result[1],
            'reference_Ex_MPa':target[0],'reference_Ey_MPa':target[1],
            'direction_status':{a:observations[a][1] for a in AXES},
            'native_compact':{a:observations[a][2] for a in AXES},
            'phase_sharing':{a:phase_summary(observations[a][0]) for a in AXES}}
            | score_pair(*result,*target,config['native']['failure_caps']))
        write(output,{'index_sha256':sha(index),'observations':results})
        print(name,slot_id,results[-1]['joint_error'],results[-1]['direction_status'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('register','extended','mechanism','fixed','baseline','prospective','refine','strain','visible'))
    args=parser.parse_args()
    archive=RUN/'protocol/HISTORICAL_NATIVE_COHORT.json'
    if args.stage=='register':
        register()
    elif args.stage=='extended':
        evaluate('extended_calibration_mechanics',archive,{'B_EXTENDED'})
    elif args.stage=='mechanism':
        evaluate('multiseed_mechanism',archive,{'ORIGINAL','RANKED_VOID'})
    else:
        stages={'fixed':'fixed_fiber_counterfactuals','baseline':'external_reconstruction_baseline',
                'prospective':'prospective_porous_fields','refine':'mesh_verification',
                'strain':'constitutive_sensitivity','visible':'visible_exchange_baseline'}
        name=stages[args.stage]
        index=RUN/name/('NATIVE_COHORT_COMBINED.json' if args.stage=='fixed' else 'NATIVE_COHORT.json')
        evaluate(name,index,strain=args.stage=='strain')
