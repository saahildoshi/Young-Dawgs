"""Verify document and representative array reproduction in a detached checkout."""
import argparse
from pathlib import Path
from subprocess import check_output, run
import sys

from pypdf import PdfReader

from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, write
from scripts.v081_native import RUN
from scripts.v081_results import PAPER


def representation(checkout):
    program = """
from scripts.v080_recalculate import read
from scripts.v081_baseline import references
from scripts.v081_visible_exchange import FOLLOWUP, seed_case
from scripts.v081_native import RUN
from scripts.v081_validate import cohort

name = 'F1_EXT_02'
old = next(r for r in read(RUN/'visible_exchange_baseline/GEOMETRY.json')['observations'] if r['field']==name)
new = seed_case((name, old['seed'], references()[name], read(FOLLOWUP)['baseline']))
assert new['sha256']==old['sha256'] and new['visible_loss']==old['visible_loss']
counts = cohort()
assert counts['exact_fiber_matches'] >= 1
print(new['sha256'], counts['exact_fiber_matches'])
"""
    return check_output([sys.executable,'-c',program],cwd=checkout,text=True).strip().split()


def verify(checkout):
    assert checkout!=ROOT and (checkout/'.git').exists()
    assert not check_output(['git','status','--short'],cwd=checkout,text=True).strip()
    revision=check_output(['git','rev-parse','HEAD'],cwd=checkout,text=True).strip()
    steps=('v081_reanalysis','v081_historical_specs','v081_supplement','v081_results','v081_tables',
           'v081_figures','v081_build')
    for module in steps:
        run([sys.executable,'-m',f'scripts.{module}'],check=True,cwd=checkout)
    hash_replayed, masks=representation(checkout)
    tests=check_output([sys.executable,'-m','pytest','-q','tests/test_v081_reconstruction.py',
                        'tests/test_v080_recalculate.py'],cwd=checkout,text=True)
    print(tests,flush=True)
    matched={}
    local=RUN/'manuscript_figures'
    files=(list(local.glob('*.csv'))+[local/'MEASUREMENT_SUMMARY.json']+
           list((RUN/'tables').glob('*.csv'))+
           sorted((PAPER/'figures').glob('*.pdf'))+
           sorted((PAPER/'supplementary/figures').glob('*.pdf'))+
           [PAPER/'FIGURE_PROVENANCE.csv',RUN/'statistical_reanalysis/AUDIT.json'])
    for p in files:
        pos=p.relative_to(ROOT).as_posix()
        actual=sha(checkout/pos)
        assert actual==sha(p), pos
        matched[pos]=actual
    documents={}
    for name in ('manuscript','supplementary'):
        pos=(PAPER/'build'/f'{name}.pdf').relative_to(ROOT)
        page_text=lambda p:[x.extract_text() for x in PdfReader(p).pages]
        pages=page_text(ROOT/pos)
        assert pages==page_text(checkout/pos),name
        documents[name]={'pages':len(pages),'entire_page_text_match':True}
    sparse=checkout/'.git/info/sparse-checkout'
    write(RUN/'validation/CLEAN_CHECKOUT.json',{'checkout_commit':revision,'modules':steps,
        'sparse_checkout_patterns':sparse.read_text(encoding='utf-8').splitlines() if sparse.is_file() else [],
        'hash_verified_files':matched,'documents':documents,'representative_array_sha256':hash_replayed,
        'exact_fiber_comparisons_verified':int(masks),'focused_test_summary':tests.splitlines()[-1],
        'native_execution':False,'machine_local_native_required':False})
    print(f'Clean comparison passed for {len(matched)} files and both document page texts.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout',type=Path)
    verify(parser.parse_args().checkout.resolve())
