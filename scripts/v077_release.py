"""Build and verify the private local v0.7.7 evidence index."""
import argparse

from scripts.v070_protocol import read,sha,write
from scripts.v077_analysis import ANALYSIS,CONFIRM,HOLD,seal
from scripts.v077_protocol import DOC,REPO,RUN,SOURCE,START,git,now
from scripts.v077_validate import SUMMARY

INDEX=RUN/'reproducibility/FINAL_EVIDENCE_SHA256.json'


def build():
    registered,final=seal()
    retained=[ANALYSIS,CONFIRM,HOLD,SUMMARY,RUN/'reproducibility/NATIVE_RESULT_AUTHENTICATION_FINAL.json']
    if not all(p.is_file() for p in retained):
        raise ValueError('The final results, numerical verification, and native audit must exist')
    labels=read(SUMMARY)
    if labels['captured_decisions']!=registered['planned_responses']:
        raise ValueError('The assigned-cohort evidence index requires the original registered receipts')
    if git('diff','--name-only',START,'--','docs/pipeline_v0.7.6','experiments/pipeline_v0.7.6'):
        raise ValueError('The protected P3 release has changed')
    source=read(SOURCE)
    paths=set(p for root in (RUN,DOC) for p in root.rglob('*') if p.is_file() and p!=INDEX)
    paths.update(REPO/p for p in source['artifacts'])
    paths.update((REPO/'scripts').glob('v077_*.py'))
    paths.update((REPO/'tests').glob('test_v077_*.py'))
    index={p.relative_to(REPO).as_posix():sha(p) for p in sorted(paths)}
    ancestry=git('log','--reverse','--format=%H%x09%s',f'{START}..HEAD').decode('utf-8').splitlines()
    commits=[dict(zip(('commit','subject'),line.split('\t',1))) for line in ancestry]
    write(INDEX,{'built_utc':now(),'files':index,
          'frozen_decisions_count':len(final['llm_designs']),
          'local_campaign_commits_before_index':commits,
          'scope':'Private compact F1 research evidence and source hashes. Native binaries remain machine-local. No automatic publication.'})
    print(f'F1 local evidence index contains {len(index)} files.',flush=True)


def verify():
    data=read(INDEX)
    changed=[p for p,digest in data['files'].items()
             if not (REPO/p).is_file() or sha(REPO/p)!=digest]
    if changed:
        raise ValueError('Missing or changed release files: '+', '.join(changed[:10]))
    print(f"Verified {len(data['files'])} F1 release file hashes.",flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('build','verify'))
    globals()[parser.parse_args().stage]()
