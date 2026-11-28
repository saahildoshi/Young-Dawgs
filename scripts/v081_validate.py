"""Independently check measured geometry, native identities, and historical seals."""
from collections import Counter
from hashlib import sha256
import json
from statistics import mean

import numpy as np

from scripts.v080_evidence import sha, git
from scripts.v080_recalculate import ROOT, RUN as PRIOR_RUN, campaign, read, write
from scripts.v081_native import PLAN, RAW, RUN, verify_prior
from scripts.v081_results import records


def historical():
    start=read(PLAN)['start']
    paths=git('diff','--name-only',start).splitlines()
    allowed=('experiments/pipeline_v0.8.1/','docs/pipeline_v0.8.1/','manuscript/v0.8.1/','scripts/v081_','tests/test_v081_')
    assert all(p.startswith(allowed) for p in paths)
    previous=read(PRIOR_RUN/'validation/PACKAGE_SHA256.json')
    assert all(sha(ROOT/p)==h for p,h in previous['files'].items())
    total=0
    for item in read(PRIOR_RUN/'historical_evidence/INDEX_AUDIT.json').values():
        if 'index' not in item:
            continue
        path=ROOT/item['index']
        assert sha(path)==item['index_sha256']
        for reference,digest in read(path)['files'].items():
            assert sha(ROOT/reference)==digest, reference
            total+=1
    return {'starting_head':start,'prior_manuscript_count':previous['count'],
            'historical_study_files':total,'prior_artifacts_unchanged':True}


def cohort():
    counter=Counter()
    for stage in ('external_reconstruction_baseline','visible_exchange_baseline',
                  'fixed_fiber_counterfactuals','rng_stream_controls','multiseed_mechanism'):
        for row in records(stage,'GEOMETRY.json'):
            if row['array']:
                assert sha(ROOT/row['array'])==row['sha256']
                assert np.load(ROOT/row['array'],allow_pickle=False).shape==(256,256)
                counter['retained_arrays']+=1
    controls='fixed_fiber_counterfactuals'
    a=records(controls,'GEOMETRY.json')
    b=records(controls,'TOPOLOGY_GATED.json')
    for row in [r for r in a if r['arm']=='FIXED_RANKED']+b:
        if row['array'] is None:
            continue
        neutral=next(x for x in a if x['arm']=='FIXED_NEUTRAL' and (x['field'],x['seed'])==(row['field'],row['seed']))
        fields=[np.load(ROOT/x['array'],allow_pickle=False) for x in (neutral,row)]
        assert np.array_equal(fields[0]==1,fields[1]==1)
        assert np.array_equal(np.bincount(fields[0].ravel()),np.bincount(fields[1].ravel()))
        assert sha256((fields[0]==1).tobytes()).hexdigest()==neutral['fiber_sha256']
        counter['exact_fiber_matches']+=1
    from scripts.v081_baseline import references
    refs=references()
    for p in (RUN/'visible_exchange_baseline/GEOMETRY.json',RUN/'external_reconstruction_baseline/GEOMETRY.json'):
        for r in read(p)['observations']:
            a=np.load(ROOT/r['array'],allow_pickle=False)
            base=refs[r['field']]
            if r['field']=='P3':
                assert set(np.unique(a))=={1,5}
                a=(a==5).astype(np.uint8)
            assert np.array_equal(np.bincount(a.ravel(),minlength=3),
                                  np.bincount(base.ravel(),minlength=3))
            counter['exact_composition_verifications']+=1
    return dict(counter)


def summarize_native():
    rows={}
    for path in (RUN/'directional_mechanics').glob('*.json'):
        record=read(path)
        rows[path.stem]=record
        if record['accepted']:
            assert verify_prior(path), path
    native_paths={p.relative_to(ROOT).as_posix():read(p) for p in (RUN/'directional_mechanics').glob('*.json')}
    receipt_paths=list((RUN/'native_result_manifests').glob('*/EXECUTION.json'))
    executions=[read(p) for p in receipt_paths]
    assert {x['kind'] for x in executions}<={'LICENSED_SOURCE_SOLVE','INDEPENDENT_READ_ONLY_RST_REOPEN'}
    process=list(RAW.glob('*/process_receipt.json'))
    time=sum(read(p)['runtime_seconds'] for p in process)
    use=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file())
    reuse=Counter()
    for f in RUN.glob('*/NATIVE_RESULTS.json'):
        for row in read(f)['observations']:
            reuse.update(row['direction_status'].values())
            for axis in ('X','Y'):
                path=row['native_compact'][axis]
                if row['direction_status'][axis] in ('ACCEPTED','AUTHENTICATED_EXACT_REUSE','LOCAL_EXACT_REUSE'):
                    assert path
                    if path not in native_paths:
                        native_paths[path]=verify_prior(ROOT/path)
                    native=native_paths[path]
                    assert native and native['accepted']
                    identity=native['identity']
                    assert (identity['geometry_array_sha256'],identity['direction'],identity['mesh_level'],identity['route'])==(
                        row['sha256'],axis,row['mesh'],'scalar')
                    assert row['E'+axis.lower()+'_MPa']==native['E_MPa']
            if not row['complete']:
                assert row['joint_error'] is None and row['loss_by_cap']['0.1']==.1
                continue
            error=mean(abs(row[d+'_MPa']/row['reference_'+d+'_MPa']-1) for d in ('Ex','Ey'))
            assert abs(error-row['joint_error'])<1e-12
    exec_counts=Counter(r['kind'] for r in executions)
    assert len(process)==sum(exec_counts.values())
    return {'executions':dict(exec_counts),
            'accepted_directions':sum(r['accepted'] for r in rows.values()),
            'new_directional_receipts':len(rows),
            'unique_new_geometry_hashes':len({r['identity']['geometry_array_sha256'] for r in rows.values()}),
            'new_direction_mesh_levels':dict(Counter(str(r['identity']['mesh_level']) for r in rows.values())),
            'execution_seconds':time,'logical_raw_bytes':use,
            'registered_submissions':dict(reuse)}


def verify():
    audit={'historical':historical(),'geometry':cohort(),'native':summarize_native()}
    write(RUN/'validation/VERIFIED_EVIDENCE.json',audit)
    print(json.dumps(audit,indent=2),flush=True)


if __name__=='__main__':
    verify()
