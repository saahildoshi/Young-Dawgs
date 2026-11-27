"""Read-only hashes, native artifact availability, and capture provenance."""
from __future__ import annotations

import argparse
import hashlib
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np

from scripts.v080_recalculate import ROOT, RUN, campaign, close, read, write

START = '8d16a512ddd18864c9ef3e7ab48431a7039b53b9'


def sha(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data, 'sha256').hexdigest()


def git(*args):
    p = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=True)
    return p.stdout.decode('utf-8', errors='replace').strip()


def releases():
    entries = {}
    for v in range(10):
        base = campaign(v)
        choices = (base/'reproducibility/FINAL_EVIDENCE_SHA256.json', base/'summary/FINAL_PACKAGE_HASHES.json')
        index = next((p for p in choices if p.exists()), None)
        if index is None:
            capture = sorted((base/'llm_trials').glob('*/RECEIPT_r*.json'))
            entries[str(v)] = {'coverage':'No package index at standard locations', 'capture_count':len(capture)}
            continue
        manifest = read(index)
        failures = []
        for relative, expected in manifest['files'].items():
            path = ROOT / relative
            if not path.exists() or sha(path) != expected:
                failures.append({'path':relative,'status':'AVAILABLE_HASH_MISMATCH' if path.exists() else 'UNAVAILABLE'})
        rel = index.relative_to(ROOT).as_posix()
        entries[str(v)] = {'index':rel, 'index_sha256':sha(index),
                           'index_commit':git('log','-1','--format=%H',START,'--',rel),
                           'checked':len(manifest['files']), 'failures':failures}
        print(v,len(manifest['files']),len(failures),flush=True)
    write(RUN/'historical_evidence/INDEX_AUDIT.json', entries)
    write(RUN/'historical_evidence/GIT.json', {'historical_release':START,
        'root':str(ROOT), 'branch':git('branch','--show-current'),'origin_master':git('rev-parse','origin/master'),
        'remote_reflog':git('reflog','show','-5','--date=iso','origin/master'),
        'attribution':'Remote-tracking updates record a push event and a commit, not its initiator.'})


def native():
    evidence = {}
    for v in (7,8,9):
        base = campaign(v)
        path = base/'directional_mechanics'
        local = []
        for file in sorted(path.glob('*.json')):
            row = read(file)
            if not row.get('accepted'):
                continue
            location = Path(row['source_directory'])/'elastic.rst'
            fields = Path(row['native_field_path'])
            database = location.with_name('model.db')
            targets = [(location,row['native_result_sha256']),(fields,row['independent_field_sha256']),
                       (database,row['native_database_sha256'])]
            available = all(p.is_file() for p,_ in targets)
            matched = available and all(sha(p)==expected for p,expected in targets)
            status = ('AVAILABLE_AUTHENTICATED' if matched else 'AVAILABLE_HASH_MISMATCH'
                      if available else 'HISTORICAL_VERIFICATION_ONLY')
            x,y = np.asarray(row['engineering_strains']),np.asarray(row['nominal_MPa'])
            fitted = float(np.polyfit(x,y,1)[0]) if x.size>1 else float(y[0]/x[0])
            close(fitted,row['E_MPa'],1e-8)
            local.append({'compact':file.relative_to(ROOT).as_posix(),'status':status,
                          'missing':[p.name for p,_ in targets if not p.is_file()],
                          'mesh':row['identity']['mesh_level'],'modulus_recalculated':fitted,
                          'modulus_historical':row['E_MPa'],'raw_result_sha256':row['native_result_sha256']})
        evidence[str(v)] = {'counts':dict(Counter(r['status'] for r in local)), 'rows':local}
        print('native',v,evidence[str(v)]['counts'],flush=True)
    write(RUN/'mechanical_audit/NATIVE_FILES.json', evidence)



def catalog_assignment(version, folder, filename, seed, strata, config, quality, exact_key):
    """Check stable pairing order and allocation from pretreatment records."""
    base = campaign(version) / folder
    pre_path = base / 'PRETREATMENT_FROZEN.json'
    recorded = read(base / filename)
    assert sha(pre_path) == recorded['pretreatment_sha256']
    pre = read(pre_path)
    rng = np.random.Generator(np.random.PCG64(seed))
    expected = []
    for value in sorted({row[strata] for row in pre.values()}):
        group = {key: row for key, row in pre.items() if row[strata] == value}
        by_config = {}
        for key in sorted(group):
            if group[key][config] is not None:
                by_config.setdefault(group[key][config], []).append(key)
        exact = [pair for name in sorted(by_config)
                 for pair in zip(by_config[name][::2], by_config[name][1::2])]
        used = {key for pair in exact for key in pair}
        remaining = sorted(set(group) - used, key=lambda key: (
            group[key]['loss'], *(-group[key][field] for field in quality), key))
        pairs = exact + list(zip(remaining[::2], remaining[1::2]))
        for index, pair in enumerate(pairs):
            flip = int(rng.integers(0, 2))
            expected.append((value, index < len(exact), pair[flip], pair[1-flip]))
    assert expected == [(p[strata], p[exact_key], p['IF'], p['NF']) for p in recorded['pairs']]
    return {'seed':seed, 'pair_count':len(expected), 'verified':True}

def capture():
    rules = {0:('llm_trials','RECEIPT_r*.json'), 4:('llm_trials','RECEIPT*.json'),
             5:('llm_trials','RECEIPT*.json'),6:('llm_trials','DECISION_*.json'),
             7:('conversation_capture','TURN_*.json'),8:('conversation_capture','TURN_*.json')}
    values = {}
    for version,(directory,pattern) in rules.items():
        files = sorted((campaign(version)/directory).rglob(pattern))
        values[version] = [{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)} for p in files]
    conversations = {}
    for entry in values[6]:
        path = ROOT / entry['path']
        decision = read(path)
        turn = decision['turn']
        for prefix, key in [('RESPONSE', 'original_capture_sha256'),
                            ('OBSERVED', 'observed_evidence_sha256')]:
            captured = path.with_name(f'{prefix}_{turn}.txt')
            assert sha(captured) == decision[key], captured
        assert decision['metadata']['ordinary_chatgpt'] and not decision['researcher_repaired']
        conversations.setdefault(decision['trial_id'], set()).add(decision['conversation_id'])
    assert len(conversations) == 24 and all(len(ids) == 1 for ids in conversations.values())
    assert len(values[6]) == 72
    a=read(campaign(5)/'assignment/MATCHED_ASSIGNMENT_FROZEN.json')
    rng=np.random.Generator(np.random.PCG64(a['seed']))
    for pair in a['pairs']:
        draw=int(rng.integers(0,2))
        assert draw==pair['draw']
        assert pair['pretreatment_members'][draw]['trial_id']==pair['IF']
    assignments = {
        'v075': {'seed':a['seed'], 'pair_count':len(a['pairs']), 'verified':True},
        'v076': catalog_assignment(6, 'assignment', 'MATCHED_ASSIGNMENT_FROZEN.json',
                                   76027,'target','configuration_id',('structural_feasible',),
                                   'initial_configuration_match'),
        'v077': catalog_assignment(7, 'randomized_assignment', 'ASSIGNMENT_FROZEN.json',
                                   77171,'task','initial',('structural','complete'),'same_start'),
    }
    write(RUN/'llm_experiment_audit/ALLOCATION_REPLAY.json', assignments)
    write(RUN/'llm_experiment_audit/CAPTURE_PATHS.json', values)
    print('capture inventories', {k:len(v) for k,v in values.items()},flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['releases','native','capture'])
    globals()[parser.parse_args().stage]()
