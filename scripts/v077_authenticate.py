"""Read-only authentication of retained F1 native results and compact records."""
import argparse
from collections import Counter
from pathlib import Path

from scripts.v070_protocol import read,sha,write
from scripts.v077_protocol import REFERENCE,REPO,RUN,now


def source_array(identity):
    part=identity['partition']
    if part=='control':
        return None
    if part=='source_reference':
        return REFERENCE/'evaluation_only_labels.npy'
    if part=='geometry':
        path=RUN/'morphology_qualification/calibration'
    else:
        path=RUN/f'{part}_mechanics/geometry'
    return path/identity['configuration_id']/f"seed_{identity['realization']}.npy"


def authenticate(stage):
    types={'control','source_reference','geometry','target'}
    if stage=='final':
        types.update(('development','heldout'))
    results=[]
    for p in sorted((RUN/'directional_mechanics').glob('*.json')):
        record=read(p)
        identity=record['identity']
        if identity['partition'] not in types:
            continue
        errors=[]
        key=record['mechanical_key']
        cache=read(RUN/'mechanical_cache'/f'{key}.json')
        if cache['record_sha256']!=sha(p) or cache['identity']!=identity:
            errors.append('COMPACT_CACHE_MISMATCH')
        exact=source_array(identity)
        if exact and (not exact.is_file() or sha(exact)!=identity['geometry_array_sha256']):
            errors.append('SOURCE_ARRAY_HASH_MISMATCH')
        if record['accepted']:
            origin=Path(record['source_directory'])
            reopen=Path(record['independent_reopen_directory'])
            assets=((origin/'elastic.rst',record['native_result_sha256']),(origin/'model.db',record['native_database_sha256']),
                    (reopen/'fields.csv',record['independent_field_sha256']))
            for path,expected in assets:
                if not path.is_file():
                    errors.append('RAW_UNAVAILABLE:'+path.name)
                elif sha(path)!=expected:
                    errors.append('RAW_HASH_MISMATCH:'+path.name)
            for run in (origin,reopen):
                proof=RUN/'native_result_manifests'/run.name/'EXECUTION.json'
                if not proof.is_file():
                    errors.append('EXECUTION_PROOF_MISSING:'+run.name)
                    continue
                evidence=read(proof)
                if not evidence['native_process_ok'] or evidence.get('solver_release')!='2024 R1':
                    errors.append('LICENSED_EXECUTION_PROOF_MISMATCH:'+run.name)
        results.append({'record_path':p.relative_to(REPO).as_posix(),'source_sha256':identity['geometry_array_sha256'],
                        'native_accepted':record['accepted'],'issues':errors,
                        'status':'IDENTITY_ISSUE' if errors else ('AUTHENTICATED' if record['accepted'] else 'RETAINED_FAILURE')})
    state={'stage':stage,'checked_utc':now(),'counts':dict(Counter(v['status'] for v in results)),'observations':results}
    write(RUN/'reproducibility'/f'NATIVE_RESULT_AUTHENTICATION_{stage.upper()}.json',state)
    print('F1 NATIVE RE-AUTHENTICATION',state['counts'],flush=True)
    if state['counts'].get('IDENTITY_ISSUE',0):
        raise SystemExit(1)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('calibration','final'))
    authenticate(cli.parse_args().stage)
