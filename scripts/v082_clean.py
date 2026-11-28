"""Confirm compact reconstruction and compilation in a detached local checkout."""
from pathlib import Path
import argparse
import subprocess
import sys
from tempfile import TemporaryDirectory

from pypdf import PdfReader

from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, read, write
from scripts.v082_benchmark import PYTHON, ROOT_OUT
from scripts.v082_native import RUN
from scripts.v082_publication import PAPER


def check(checkout):
    assert checkout!=ROOT
    assert not subprocess.check_output(['git','status','--porcelain'],cwd=checkout,text=True).strip()
    rev=subprocess.check_output(['git','rev-parse','HEAD'],cwd=checkout,text=True).strip()
    for script in ('v082_audit','v082_publication'):
        subprocess.run([sys.executable,'-m','scripts.'+script],cwd=checkout,check=True)
    files=[p for directory in (RUN/'reconciliation',RUN/'publication',PAPER/'figures',PAPER/'supplementary/figures')
              for p in directory.iterdir() if p.suffix in ('.csv','.json','.pdf')]
    hashes={}
    for path in files:
        name=path.relative_to(ROOT)
        assert sha(path)==sha(checkout/name),name
        hashes[name.as_posix()]=sha(path)
    pdf={}
    for name in ('manuscript','supplementary'):
        path=(PAPER/'build'/f'{name}.pdf').relative_to(ROOT)
        a=[p.extract_text() for p in PdfReader(ROOT/path).pages]
        b=[p.extract_text() for p in PdfReader(checkout/path).pages]
        assert a==b,name
        pdf[name]=len(a)
    tests=subprocess.check_output([sys.executable,'-m','pytest','-q','tests/test_v082_projection.py',
        'tests/test_v081_reconstruction.py','tests/test_v080_recalculate.py'],cwd=checkout,text=True)
    rows=read(ROOT_OUT/'heldout/GEOMETRY.json')['observations']
    reproducible={}
    with TemporaryDirectory(prefix='yd82-replay-') as scratch:
        for field in ('P3','F1_EXT_02'):
            r=next(r for r in rows if r['field']==field and r['seed']==12720)
            target=(ROOT_OUT/'targets'/f'{field}.npz').relative_to(ROOT)
            out=Path(scratch)/field
            subprocess.run([str(PYTHON),str(checkout/'scripts/v082_mcrpy.py'),'reconstruct',
                  str(checkout/target),str(r['seed']),str(r['max_iter']),str(out)],
                  cwd=scratch,check=True,timeout=480)
            replay=read(out/'execution.json')
            assert replay['scores_sha256']==r['scores_sha256'],field
            reproducible[field]=replay['scores_sha256']
    write(RUN/'validation/CLEAN_CHECKOUT.json',{'commit':rev,'pdf_text_match_pages':pdf,'verified_hashes':hashes,
         'isolated_mcrpy_relaxed_fields_bitwise':reproducible,'focused_tests':tests.splitlines()[-1],
         'new_native_solves':0,'historical_large_v05_excluded_from_detached_view':True})
    print('Clean checkout verified',len(hashes),'files and both PDFs',tests,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('checkout',type=Path)
    check(p.parse_args().checkout.resolve())
