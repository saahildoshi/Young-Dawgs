"""Build a sanitized local review bundle and seal only v0.8.1 changes."""
import argparse
import json
import re
import platform
from importlib.metadata import version
from subprocess import check_output
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from scripts.v080_evidence import git, sha
from scripts.v080_recalculate import ROOT, read, write
from scripts.v081_native import PLAN, RUN
from scripts.v081_results import FOR_PAPER

PAPER=ROOT/'manuscript/v0.8.1'
INDEX=RUN/'validation/RELEASE_SHA256.json'

SOURCE_FILES=(
    'scripts/v081_baseline.py','scripts/v081_visible_exchange.py','scripts/v081_controls.py',
    'scripts/v081_fixed_retry.py','scripts/v081_reanalysis.py','scripts/v081_results.py','scripts/v081_figures.py',
    'scripts/v078_structure.py','scripts/v079_descriptors.py','scripts/v079_hybrid.py',
    'metamaterial_eval/composites/microscopy.py','metamaterial_eval/composites/transverse.py',
    'experiments/pipeline_v0.7.6/run_001/parameterized_generator/generator.py',
    'experiments/pipeline_v0.7.7/run_001/parametric_generator/generator.py',
    'experiments/pipeline_v0.7.8/run_001/composition_conditioning/F1_composition_conditioned.py',
)


def environment():
    return {'platform':platform.system(),'python':platform.python_version(),
            **{name:version(name) for name in ('numpy','scipy','scikit-image','matplotlib','pypdf','pytest','psutil')},
            'typesetter':check_output(['tectonic','--version'],text=True).strip(),
            'native_solver':'Licensed ANSYS MAPDL 2024 R1',
            'model_queries':0}


def public():
    audience=PAPER/'proposed_public'
    audience.mkdir(exist_ok=True)
    summary=read(FOR_PAPER)
    slim={}
    for key,rows in summary.items():
        if isinstance(rows,list):
            slim[key]=[{k:v for k,v in entry.items() if k not in ('array','native_compact','phase_sharing')}
                       for entry in rows]
        else:
            slim[key]=rows
    raw={
        'MEASUREMENT_SUMMARY.json':(json.dumps(slim,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode(),
        'REANALYZED_STATISTICS.json':(RUN/'statistical_reanalysis/AUDIT.json').read_bytes(),
        'PROTOCOL_SUMMARY.json':PLAN.read_bytes(),
        'reproduce.py':(audience/'reproduce.py').read_bytes(),
        'README.md':(audience/'README.md').read_bytes(),
        'data/DESCRIPTOR_SPECIFICATION.csv':(RUN/'tables/DESCRIPTOR_SPECIFICATION.csv').read_bytes(),
        'data/MATCHED_PAIR_LOSSES.csv':(RUN/'statistical_reanalysis/MATCHED_PAIR_LOSSES.csv').read_bytes(),
        'data/QUALIFICATION_FOLLOWUP.json':(RUN/'protocol/QUALIFICATION_FOLLOWUP.json').read_bytes(),
        'ENVIRONMENT.json':(json.dumps(environment(),indent=2,sort_keys=True)+'\n').encode(),
    }
    raw.update({f'repository_source/{name}':(ROOT/name).read_bytes() for name in SOURCE_FILES})
    for key in ('MECHANISM_PAIRS','MECHANISM_SUMMARY','EXTENDED_SAME_SEED','FIXED_PAIRS','H3_PAIRS','STRAIN_PAIRS','BASELINE'):
        path=FOR_PAPER.parent/f'{key}.csv'
        if path.is_file():
            raw[f'data/{path.name}']=path.read_bytes()
    prohibited=re.compile(rb'(?i)chatgpt\.com/(c|g)/|[a-z]:[\\/]+users[\\/]+|file://')
    archive=audience/'proposed_reproducibility.zip'
    with ZipFile(archive,'w') as out:
        for name,data in sorted(raw.items()):
            if prohibited.search(data):
                raise ValueError(f'Private reference in {name}')
            entry=ZipInfo(name,date_time=(2026,11,27,12,0,0))
            out.writestr(entry,data,compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as package:
        assert package.testzip() is None
    print(archive.relative_to(ROOT),sha(archive))


def manifest(compare):
    start=read(PLAN)['start']
    paths=git('diff','--name-only',start).splitlines()
    allowed=('docs/pipeline_v0.8.1/','experiments/pipeline_v0.8.1/','manuscript/v0.8.1/','scripts/v081_','tests/test_v081_')
    assert all(p.startswith(allowed) for p in paths)
    files={p:sha(ROOT/p) for p in paths if ROOT/p!=INDEX}
    if compare:
        assert read(INDEX)['files']==files
    else:
        write(INDEX,{'historical_parent':start,'files':files,'count':len(files),
            'partial_or_held':{'prospective_porous':read(FOR_PAPER)['prospective']},'push':False,'submission':False})
    print('sealed and indexed files:',len(files))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['public','environment','seal','verify'])
    stage=parser.parse_args().stage
    if stage=='public':
        public()
    elif stage=='environment':
        write(RUN/'validation/ENVIRONMENT.json',environment())
    else:
        manifest(stage=='verify')
