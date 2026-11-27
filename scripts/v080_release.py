"""Build the local proposed release bundle and seal the v0.8.0 file scope."""
from __future__ import annotations

import argparse
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from scripts.v080_evidence import START, git, sha
from scripts.v080_recalculate import ROOT, RUN, write

PAPER = ROOT / 'manuscript/v0.8.0'
INDEX = RUN / 'validation/PACKAGE_SHA256.json'


def bundle():
    proposed = PAPER / 'proposed_public'
    files = [proposed/'README.md', proposed/'reproduce.py',
             PAPER/'source_data/AGGREGATE_RESULTS.json',
             PAPER/'source_data/DATA_DICTIONARY.md', RUN/'validation/ENVIRONMENT.json']
    archive = proposed/'proposed_reproducibility.zip'
    private = re.compile(rb'(?i)chatgpt\.com/(?:c|g)/|[a-z]:[\\/]+users[\\/]+|file://')
    with ZipFile(archive,'w') as package:
        for path in files:
            payload = path.read_bytes()
            if private.search(payload):
                raise ValueError(f'Private reference found in {path.name}')
            member = ZipInfo(path.name, date_time=(2026,11,27,12,0,0))
            package.writestr(member,payload,compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as package:
        assert package.testzip() is None
    print(archive.relative_to(ROOT), sha(archive))


def seal(verify):
    path = INDEX.relative_to(ROOT).as_posix()
    files = git('diff', '--name-only', START).splitlines()
    entries = {}
    for name in files:
        assert name.startswith(('docs/pipeline_v0.8.0/', 'experiments/pipeline_v0.8.0/',
                                'manuscript/v0.8.0/', 'scripts/v080_', 'tests/test_v080_')), name
        if name != path:
            entries[name] = sha(ROOT / name)
    if verify:
        from scripts.v080_recalculate import read

        assert entries == read(INDEX)['files']
    else:
        write(INDEX, {'historical_release':START,'files':entries,'count':len(entries)})
    print('v0.8.0 package scope',len(entries),'files')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('bundle','seal','verify'))
    stage=parser.parse_args().stage
    if stage=='bundle':
        bundle()
    else:
        seal(verify=stage=='verify')
