"""Compare rerendered review assets and explain historical byte locks."""
import argparse
from hashlib import sha256
from pathlib import Path

from pypdf import PdfReader

from scripts.v080_recalculate import ROOT, RUN, read, write


def digest(body):
    return sha256(body).hexdigest()


def line_endings(body):
    return {'crlf':body.count(b'\r\n'),'lf_only':body.count(b'\n')-body.count(b'\r\n')}


def compare(clean):
    report = {'figures':{}, 'pdfs':{}, 'historical_byte_locks':[]}
    paper = Path('manuscript/v0.8.0')
    for name in ['manuscript.pdf', 'supplementary.pdf']:
        a, b = (base/paper/'build'/name for base in (ROOT,clean))
        left, right = (PdfReader(path) for path in (a,b))
        same = [p.extract_text() for p in left.pages] == [p.extract_text() for p in right.pages]
        assert same
        report['pdfs'][name] = {'same_extracted_text_per_page':same,'pages':len(left.pages),
                                'review_sha256':digest(a.read_bytes()),'clean_sha256':digest(b.read_bytes())}
    for path in sorted((ROOT/paper).rglob('figures/*.pdf')):
        rel = path.relative_to(ROOT)
        a, b = path.read_bytes(), (clean/rel).read_bytes()
        assert a==b
        report['figures'][str(rel.as_posix())] = digest(a)
    rel = (RUN/'independent_recalculations/RECALCULATED.json').relative_to(ROOT)
    a, b = (base/rel for base in (ROOT,clean))
    assert a.read_bytes()==b.read_bytes()
    report['recalculated_sha256'] = digest(a.read_bytes())
    for path in sorted((ROOT/'experiments/pipeline_v0.7.0').rglob('*EVIDENCE_HASHES.json')):
        entries = read(path)
        for relative, expected in entries.items():
            left, right = ROOT/relative, clean/relative
            if not left.is_file() or not right.is_file() or digest(right.read_bytes())==expected:
                continue
            a, b = left.read_bytes(), right.read_bytes()
            report['historical_byte_locks'].append({'manifest':path.relative_to(ROOT).as_posix(),
                'path':relative,'authoritative_match':digest(a)==expected,
                'equal_after_line_ending_normalization':a.replace(b'\r\n',b'\n')==b.replace(b'\r\n',b'\n'),
                'authoritative':line_endings(a),'clean':line_endings(b)})
    name = 'scripts/v075_execute.py'
    a,b = ((parent/name).read_bytes() for parent in (ROOT,clean))
    report['v075_dependency'] = {'path':name,'authoritative':line_endings(a),'clean':line_endings(b),
                                 'same_normalized_bytes':a.replace(b'\r\n',b'\n')==b.replace(b'\r\n',b'\n')}
    write(RUN/'validation/CLEAN_CHECKOUT_COMPARISON.json',report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('clean',type=Path)
    compare(parser.parse_args().clean)
