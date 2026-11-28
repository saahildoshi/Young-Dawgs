"""Verify the local evidence and reproduce the compact release in a detached checkout."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from pypdf import PdfReader

from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, read, table, write
from scripts.v082_benchmark import PYTHON
from scripts.v082_native import RUN as PAST
from scripts.v082_projection import project
from scripts.v083_benchmark import ARCHIVE, FROZEN, OUT, PLAN, RUN
from scripts.v083_publication import PAPER


def text_digest(path):
    digest = sha256()
    for page in PdfReader(path).pages:
        digest.update(page.extract_text().encode('utf-8'))
        digest.update(b'\0')
    return digest.hexdigest()


def source_records():
    frozen = read(FROZEN)
    assert sha(PLAN) == frozen['registration_sha256']
    assert sha(ROOT/'scripts/v083_mcrpy.py') == frozen['native_adapter_sha256']
    assert sha(ROOT/'scripts/v083_benchmark.py') == frozen['orchestrator_sha256']
    assert sha(ROOT/'scripts/v082_projection.py') == frozen['projection_sha256']
    for r in frozen['targets']:
        assert sha(ROOT/r['reference']) == r['reference_sha256']
        assert sha(OUT/'targets'/f"{r['field']}.npz") == r['target_sha256']
    r82 = read(PAST/'validation/RELEASE_SHA256.json')
    assert len(r82['files']) == r82['count'] == 309
    assert all(sha(ROOT/name) == digest for name, digest in r82['files'].items())
    rows = read(OUT/'GEOMETRY.json')['observations']
    for row in rows:
        path = ARCHIVE/row['archive_path']
        assert sha(path) == row['archive_sha256']
        assert sha(ROOT/row['array']) == row['array_sha256']
        assert sha(ROOT/row['native_array']) == row['native_array_sha256']
        with np.load(path, allow_pickle=False) as data:
            scores = data['scores']
            assert sha256(scores.tobytes()).hexdigest() == row['scores_sha256']
            assert np.array_equal(scores.argmax(axis=-1), np.load(ROOT/row['native_array'], allow_pickle=False))
            p = project(scores, np.array(row['counts_target']))
            assert np.array_equal(p, np.load(ROOT/row['array'], allow_pickle=False))
    parents = list(table(PAPER/'FIGURE_PROVENANCE.csv'))
    for r in parents:
        figure = r['figure']
        if figure.isdecimal():
            assert sha(PAPER/'figures'/f'fig{figure}.pdf') == r['output_sha256']
    claims = table(PAPER/'MANUSCRIPT_CLAIM_REGISTRY.csv')
    assert len({r['claim_id'] for r in claims}) == len(claims)
    for r in claims:
        if r['experimental_version'] == '0.8.3':
            assert sha(ROOT/r['source_result_table']) == r['source_data_sha256']
    write(RUN/'validation/VERIFIED_EVIDENCE.json', {
        'protected_v082_hashes': r82['count'], 'new_relaxed_archive_hashes_and_exact_projection_replays': len(rows),
        'references_and_targets': len(frozen['targets']), 'new_geometry_slots': len(rows), 'claim_rows': len(claims),
        'native': {'new_source_solves': 0, 'independent_readbacks': 0, 'reused_directional_solves': 0,
                   'designated_h2_geometries_stopped_at_geometry': 3, 'new_H3': 0}})


def revisions(checkout):
    return subprocess.check_output(['git','rev-parse','HEAD'], cwd=checkout, text=True).strip()


def checkout_compact(checkout):
    assert checkout != ROOT
    assert not subprocess.check_output(['git','status','--porcelain'], cwd=checkout, text=True).strip()
    rev = revisions(checkout)
    for tool in ('v083_audit', 'v083_publication'):
        subprocess.run([sys.executable, '-m', 'scripts.'+tool], cwd=checkout, check=True)
    compact = [p for directory in (RUN/'audit', RUN/'publication', PAPER/'figures', PAPER/'supplementary/figures')
               for p in directory.iterdir() if p.suffix in ('.csv','.json','.pdf')]
    compact.extend((PAPER/'FIGURE_PROVENANCE.csv', PAPER/'MANUSCRIPT_CLAIM_REGISTRY.csv',
                    PAPER/'supplementary/generated/v083_results.tex'))
    receipts, mismatch = {}, []
    for path in compact:
        name = path.relative_to(ROOT)
        rebuilt = checkout/name
        a, b = path.read_bytes(), rebuilt.read_bytes()
        if path.suffix in ('.csv','.tex'):
            a, b = a.replace(b'\r\n', b'\n'), b.replace(b'\r\n', b'\n')
        if a != b:
            mismatch.append(name.as_posix())
        receipts[name.as_posix()] = sha256(a).hexdigest()
    if mismatch:
        raise ValueError('Reproduction discrepancy: '+', '.join(mismatch))
    texts = {}
    for name in ('manuscript', 'supplementary'):
        path = (PAPER/'build'/f'{name}.pdf').relative_to(ROOT)
        digest = text_digest(ROOT/path)
        assert text_digest(checkout/path) == digest, path
        texts[name] = {'pages': len(PdfReader(ROOT/path).pages), 'text_sha256': digest}
    tests = subprocess.check_output([sys.executable, '-m', 'pytest','-q','tests/test_v083_specification.py',
                                     'tests/test_v082_projection.py','tests/test_v081_reconstruction.py',
                                     'tests/test_v080_recalculate.py'], cwd=checkout, text=True)
    write(RUN/'validation/CLEAN_CHECKOUT.json', {
        'checked_commit': rev, 'compact_hashes_with_text_line_endings_normalized': receipts,
        'pdf_text_match': texts, 'focused_tests': tests.strip().splitlines()[-1],
        'prior_giant_v05_excluded_from_sparse_view': True, 'new_native_solves': 0})


def replay(checkout):
    assert checkout != ROOT
    field, seed = 'F1_EXT_02', 12720
    row = next(r for r in read(OUT/'GEOMETRY.json')['observations'] if (r['field'], r['seed'])==(field,seed))
    with TemporaryDirectory(prefix='yd83-replay-') as d:
        directory = Path(d)
        target = checkout/(OUT/'targets'/f'{field}.npz').relative_to(ROOT)
        path = directory/'soft.npz'
        subprocess.run([str(PYTHON), str(checkout/'scripts/v083_mcrpy.py'), 'minimize', str(target), str(seed),
                        str(row['maxfun_per_level']), str(directory), str(path)], cwd=directory, check=True, timeout=480)
        execution = read(directory/'execution.json')
        assert execution['scores_sha256'] == row['scores_sha256']
        with np.load(path, allow_pickle=False) as data:
            result = project(data['scores'], np.array(row['counts_target']))
        assert np.array_equal(result, np.load(ROOT/row['array'], allow_pickle=False))
    write(RUN/'validation/NATIVE_MCRPY_REPLAY.json', {'checked_commit': revisions(checkout),
          'field': field, 'seed': seed, 'relaxed_bitwise_equal': True, 'projection_bitwise_equal': True,
          'scores_sha256': row['scores_sha256'], 'native_ansys_reexecution': False})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('check', choices=('source_records', 'checkout_compact', 'replay'))
    parser.add_argument('checkout', type=Path, nargs='?')
    cfg = parser.parse_args()
    if cfg.check == 'source_records':
        source_records()
    elif cfg.checkout is not None:
        globals()[cfg.check](cfg.checkout.resolve())
    else:
        parser.error('A detached checkout is required.')
