"""Compile both review PDFs and render them for visual quality assurance."""
from __future__ import annotations

import argparse
from pypdf import PdfReader
import subprocess
import re

from scripts.v080_recalculate import ROOT, RUN, write
from scripts.v080_evidence import sha

PAPER = ROOT / 'manuscript/v0.8.0'


def compile_documents():
    build = PAPER / 'build'
    build.mkdir(parents=True,exist_ok=True)
    audits = {}
    for source, final in (('main','manuscript'),('supplementary','supplementary')):
        process = subprocess.run(['tectonic','--keep-logs','--outdir','build',source+'.tex'],
                                 cwd=PAPER,text=True,capture_output=True,encoding='utf-8',errors='replace')
        (build/(source+'.console.log')).write_text(process.stdout+process.stderr,encoding='utf-8')
        if process.returncode:
            raise RuntimeError(f'TeX {source} return {process.returncode}: {process.stderr[-1000:]}')
        if source != final:
            (build/(source+'.pdf')).replace(build/(final+'.pdf'))
        rendered = build/(final+'.pdf')
        pages = PdfReader(rendered).pages
        txt = '\n'.join(page.extract_text() for page in pages)
        log = (build/(source+'.log')).read_text(encoding='utf-8',errors='replace')
        assert '[?]' not in txt and '??' not in txt
        assert 'Overfull' not in log and not re.search(r'There were undefined|multiply defined',log)
        audits[final]={'pages':len(pages),
                       'sha256':sha(rendered),'words_excluding_references':len(
                           re.findall(r"\b[A-Za-z]+(?:[-'][A-Za-z]+)*\b",txt.split('\nReferences')[0])),
                       'reference_gate':'passed','overfull_gate':'passed'}
    write(RUN/'validation/PDF_BUILD.json',audits)
    print(audits,flush=True)


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    compile_documents()
