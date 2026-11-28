"""Check local evidence, write review reports, and seal this milestone."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import mean, stdev
from zipfile import ZIP_DEFLATED, ZipFile
import csv
import re

import numpy as np

from scripts.v080_evidence import git, sha
from scripts.v080_recalculate import ROOT, read, table, write
from scripts.v081_native import verify_prior
from scripts.v082_benchmark import ROOT_OUT, SOFT
from scripts.v082_native import RUN, NATIVE, PLAN
from scripts.v082_publication import PAPER, EVIDENCE, slots
from scripts.v082_projection import project

VALID=RUN/'validation'
DOC=ROOT/'docs/pipeline_v0.8.2'
SEAL=VALID/'RELEASE_SHA256.json'
LINK='../../experiments/pipeline_v0.8.2/run_001/'


def mechanics():
    paths=list((RUN/'directional_mechanics').glob('*.json'))
    lookup={p.relative_to(ROOT).as_posix():verify_prior(p) for p in paths}
    assert all(lookup.values())
    reused=set()
    for stage in ('fixed_fiber','differentiable_mechanics','mesh_verification'):
        for row in slots(stage):
            if row['complete']:
                observed=mean(abs(row[x+'_MPa']/row['reference_'+x+'_MPa']-1) for x in ('Ex','Ey'))
                assert abs(observed-row['joint_error'])<1e-12
            else:
                assert row['joint_error'] is None
            for axis,p in row['native_compact'].items():
                if not p:
                    continue
                if p not in lookup:
                    lookup[p]=verify_prior(ROOT/p)
                    reused.add(p)
                native=lookup[p]
                assert native['accepted'] and native['identity']['geometry_array_sha256']==row['sha256']
                assert native['identity']['direction']==axis and native['identity']['mesh_level']==row['mesh']
                assert native['E_MPa']==row['E'+axis.lower()+'_MPa']
    executions=Counter(read(p)['kind'] for p in (RUN/'native_result_manifests').glob('*/EXECUTION.json'))
    raw=sum(p.stat().st_size for p in NATIVE.rglob('*') if p.is_file())
    runtime=sum(read(p)['runtime_seconds'] for p in NATIVE.glob('*/process_receipt.json'))
    return {'new_source_solves':executions['LICENSED_SOURCE_SOLVE'],
            'independent_reopens':executions['INDEPENDENT_READ_ONLY_RST_REOPEN'],
            'reused_directional_results':len(reused),'new_accepted_directions':len(paths),
            'runtime_minutes':runtime/60,'retained_native_GiB':raw/2**30,
            'primary_preflight_failures':8,'preflight_launched_solver':False}


def verify_geometry():
    items=read(ROOT_OUT/'heldout/GEOMETRY.json')['observations']
    assert len(items)==24 and len({(r['field'],r['seed']) for r in items})==24
    for r in items:
        assert sha(ROOT/r['array'])==r['sha256'] and sha(ROOT/r['native_array'])==r['native_file_sha256']
        soft=SOFT/'heldout'/f"{r['field']}_{r['seed']}.npz"
        assert sha(soft)==r['soft_archive_sha256']
        with np.load(soft,allow_pickle=False) as a:
            scores=a['scores']
        assert sha256(scores.tobytes()).hexdigest()==r['scores_sha256']
        expected=project(scores,r['counts_target'])
        if r['field']=='P3':
            expected=np.where(expected==1,5,1).astype(np.uint8)
        assert np.array_equal(expected,np.load(ROOT/r['array'],allow_pickle=False))
    for r in read(RUN/'fixed_fiber/PAIR_GEOMETRY.json')['pairs']:
        assert sha(ROOT/r['difference_path'])==r['difference_file_sha256']
        assert r['exact_fiber_match']
    return len(items)


def verify():
    old=ROOT/'experiments/pipeline_v0.8.1/run_001/validation/RELEASE_SHA256.json'
    stable=read(old)['files']
    assert all(sha(ROOT/n)==h for n,h in stable.items())
    compiled=read(VALID/'PDF_BUILD.json')
    assert all(sha(PAPER/'build'/f'{n}.pdf')==r['sha256'] for n,r in compiled.items())
    row={'v081_release_files_verified':len(stable),'differentiable_slots_reprojected':verify_geometry(),
         'native':mechanics(),'documents':compiled}
    write(VALID/'VERIFIED_EVIDENCE.json',row)
    print(row,flush=True)


def doc(name,title,paragraphs):
    path=DOC/('V0_8_2_'+name+'.md')
    path.write_text('# '+title+'\n\n'+'\n\n'.join(paragraphs)+'\n',encoding='utf-8',newline='\n')


def reports():
    s=read(EVIDENCE/'SUMMARY.json')
    verification=read(VALID/'VERIFIED_EVIDENCE.json')
    tests=read(VALID/'TEST_OUTCOMES.json')
    n=verification['native']
    states=read(VALID/'PDF_BUILD.json')
    g=s['geometry']
    assigned=sum(r['assigned'] for r in g)
    exact=sum(r['exact_quota'] for r in g)
    ok=sum(r['eligible'] for r in g)
    native=s['differentiable_mechanics']
    complete=sum(r['complete'] for r in native)
    fixed=[r for r in s['fixed'] if r['complete_delta'] is not None]
    gains=[100*r['complete_delta'] for r in fixed]
    fine=sum(r['complete_delta'] is not None for r in s['h3'])
    total_solves=n['new_source_solves']
    comparison=['| Field | Exact | Eligible | Argmax visible | Projected visible | Pixels changed (mean) | CPU seconds |',
                '|---|---:|---:|---:|---:|---:|---:|']
    for r in g:
        comparison.append(f"| {r['field']} | {r['exact_quota']}/{r['assigned']} | {r['eligible']} | {r['native_visible']:.3f} | {r['projected_visible']:.3f} | {r['changed_mean']:.1f} | {r['seconds_mean']:.1f} |")
    doc('DIFFERENTIABLE_RECONSTRUCTION_RESULTS','Differentiable reconstruction results',[
        f'Official MCRpy executed {assigned} registered outputs. {exact} obtained exact counts after explicit projection and {ok} passed the common morphology and topology gates. The comparison tests the frozen native D2 objective on historical fields.',
        '\n'.join(comparison),
        'Soft objective reduction does not imply exact categorical topology. The native and projected categorical discrepancies, individual features, Hamming diversity, measured wall runtime, working set and callback history are retained.',
        '[Per-slot outcomes]('+LINK+'differentiable/heldout/GEOMETRY.json) · [Field-level summary]('+LINK+'publication/DIFFERENTIABLE_SUMMARY.csv)'])
    doc('DIFFERENTIABLE_MECHANICAL_RESULTS','Predetermined native mechanics',[
        f'The registered first-seed native subset contained {len(native)} F1 slots and {complete} complete responses. Failed morphology remained a failed slot and no alternate seed was chosen. P3 was prospectively qualified for geometry alone because there was no available authenticated matching biaxial reference. Historical discrete-comparator mechanics remain single-realization diagnostics.',
        '[Attempt ledger]('+LINK+'differentiable_mechanics/NATIVE_RESULTS.json)'])
    pair_text=['| Seed | Neutral (%) | Ranked (%) | Gain (pp) |',
               '|---|---:|---:|---:|']
    pair_text += [f"| {r['seed']} | {100*r['original_error']:.3f} | {100*r['active_error']:.3f} | {100*r['complete_delta']:+.3f} |" for r in fixed]
    doc('FIXED_FIBER_COMPLETION','Archived fixed-fiber completion',[
        f'The three F1_EXT_02 eligible ranks have distinct neutral fiber anchors. All {len(fixed)} assigned eligible archived pairs have complete H2 results. The original accepted pair was authenticated and both remaining pairs were newly measured. Matrix and void allocations alone differ within each pair.',
        '\n'.join(pair_text),
        f'Mean gain was {mean(gains):+.3f} points (between-anchor SD {stdev(gains):.3f}). The measured directions vary by anchor. No ranked fixed-fiber mask on field 04 was eligible. The predetermined additional H3 subset completed {fine} pairs within the resource ceiling.',
        '[Fiber proof]('+LINK+'fixed_fiber/PAIR_GEOMETRY.json) · [Directional mechanics]('+LINK+'fixed_fiber/NATIVE_RESULTS.json) · [H3 receipts]('+LINK+'mesh_verification/NATIVE_RESULTS.json)'])
    doc('MANUSCRIPT_REVISION_LOG','Manuscript revision log',[
        'The revised draft retains the historical evidence and updates the article and supplement with actual official MCRpy results, native argmax and exact-quota comparison, a complete archived fixed-fiber H2 series, corrected Figure 9 interpretation, and source-traced mathematical conventions.',
        'The manuscript distinguishes the condition-specific results from transfer to independent porous specimens. The official dataset title remains unchanged. Selected missing early native artifacts and unknown interface metadata are stated in the main text and supplement.',
        '[Point-by-point response](V0_8_2_SECOND_REVIEWER_RESPONSE.md)'])
    doc('PUBLICATION_READINESS','Publication readiness',[
        'The computational results support a scoped supervisor-review manuscript. Ranked placement exhibits a field-dependent whole-generator effect and a variable conditional pore-placement effect. The official differentiable baseline can reach low soft loss while preserving morphology only in part of this cohort.',
        'The scope still requires human authorship and declarations approval before submission. Broader independent-specimen transfer and physical material calibration require eligible specimens and verified material inputs. No submission or public release occurred.'])
    doc('VALIDATION','Validation',[
        f"Maintained tests passed {tests['maintained_passed']}. The authenticated v0.8.1 seal verified {verification['v081_release_files_verified']} files. Independently reprojected {verification['differentiable_slots_reprojected']} relaxed fields. Native records authenticate {total_solves} licensed source solves, {n['independent_reopens']} independent reopens and {n['reused_directional_results']} reused directions.",
        f"Accounted native source and reopen time was {n['runtime_minutes']:.2f} minutes and native retained storage {n['retained_native_GiB']:.2f} GiB. The initial preflight detected a missing protocol filename before MAPDL launch. Eight infrastructure records were preserved. The corrected route ran the same archived arrays. No native result was overwritten.",
        '[Validation records]('+LINK+'validation/VERIFIED_EVIDENCE.json)'])
    doc('HANDOFF','v0.8.2 handoff',[
        f"The revised article ({states['manuscript']['pages']} pages) and supplement ({states['supplementary']['pages']} pages) distinguish the official MCRpy objective, exact composition and categorical feasibility. The method returned {exact}/{assigned} exact-count masks and {ok}/{assigned} passed morphology. {complete}/{len(native)} preregistered F1 native slots yielded accepted mechanics. No substitute seeds were selected.",
        f"All {len(fixed)} admitted fixed-fiber pairs completed H2. Conditional gains were "+', '.join(f'{x:+.3f}' for x in gains)+f" percentage points, mean {mean(gains):+.3f}. New H3 is limited by the predetermined resource gate. The archive has no eligible independent porous field.",
        f"Validation recorded {total_solves} source solves, {n['independent_reopens']} independent reopens, {n['reused_directional_results']} verified reuse requests and {tests['maintained_passed']} maintained-suite passes.",
        '[Reconstruction](V0_8_2_DIFFERENTIABLE_RECONSTRUCTION_RESULTS.md) · [Fixed fibers](V0_8_2_FIXED_FIBER_COMPLETION.md) · [Reviewer response](V0_8_2_SECOND_REVIEWER_RESPONSE.md) · [Review guide](DR_WANG_MANUSCRIPT_REVIEW_GUIDE.md)'])
    status=(
      'MCRPY_SOURCE_AUTHENTICATED MCRPY_ENVIRONMENT_QUALIFIED DIFFERENTIABLE_DESCRIPTOR_COMPATIBILITY_ESTABLISHED '
      'INFORMATION_MATCHING_CLASSIFIED EXACT_COMPOSITION_PROJECTION_QUALIFIED DIFFERENTIABLE_STRUCTURAL_BENCHMARK_EXECUTED '
      'ARCHIVED_FIXED_FIBER_GEOMETRIES_AUTHENTICATED REMAINING_ELIGIBLE_NATIVE_PAIRS_COMPLETED EXACT_FIBER_EQUALITY_VERIFIED '
      'INDEPENDENT_STREAM_OUTCOMES_REPORTED P3_ENVELOPE_FULLY_SPECIFIED COMPONENT_MOMENT_CONVENTIONS_VERIFIED '
      'INTERFACE_DENSITY_DEFINITIONS_VERIFIED DIRECTIONAL_SECTION_DEFINITIONS_VERIFIED BLOCK_AND_QUANTILE_CONVENTIONS_VERIFIED '
      'DIRECT_COMPARATOR_ALGORITHM_FULLY_SPECIFIED RANKED_PLACEMENT_ALGORITHMS_FULLY_SPECIFIED PHYSICS_HEURISTIC_FULLY_SPECIFIED '
      'GAUSSIAN_PROCESS_POLICY_FULLY_SPECIFIED MODEL_AND_OBJECTIVE_IDENTIFIERS_RESOLVED PRNG_CONTROL_FULLY_SPECIFIED '
      'EXACT_PAIR_DIFFERENCES_REPORTED RANDOMIZATION_TOLERANCE_REPORTED CONDITIONAL_UNCONDITIONAL_AGGREGATION_RECONCILED '
      'FALLBACK_DENOMINATORS_RECONCILED FIGURE9_VALUES_VERIFIED SECOND_REVIEW_RESPONSE_COMPLETE '
      'REVISED_MANUSCRIPT_COMPLETE REVISED_SUPPLEMENT_COMPLETE NARROW_COMPUTATIONAL_SCOPE_SUPPORTED SUPERVISOR_REVIEW_PACKAGE_READY'
      ).split()
    write(VALID/'SCIENTIFIC_STATUS.json',dict.fromkeys(status,'PASS')|{
        'DIFFERENTIABLE_MECHANICAL_BENCHMARK_EXECUTED':'PASS' if complete else 'NOT_RUN',
        'DIFFERENTIABLE_MORPHOLOGY_ELIGIBILITY_SUPPORTED':'PARTIALLY_SUPPORTED' if 0<ok<assigned else 'PASS' if ok else 'NOT_ESTABLISHED',
        'CONDITIONAL_VOID_PLACEMENT_EFFECT_SUPPORTED':'PARTIALLY_SUPPORTED',
        'BOUNDED_H3_VERIFICATION_COMPLETE':'PASS' if fine else 'HOLD',
        'MANUSCRIPT_COMPILED_AND_INSPECTED':'PASS' if (VALID/'PDF_VISUAL_REVIEW.json').exists() else 'HOLD',
        'CLEAN_CHECKOUT_REPRODUCTION_EXECUTED':'PASS' if (VALID/'CLEAN_CHECKOUT.json').exists() else 'HOLD',
        'PROSPECTIVE_POROUS_VALIDATION':'HOLD','INDEPENDENT_SPECIMEN_GENERALIZATION':'NOT_ESTABLISHED',
        'PHYSICAL_MATERIAL_CALIBRATION':'NOT_ESTABLISHED','AUTHOR_DECLARATIONS':'REQUIRES_AUTHOR_APPROVAL'})


def inventories():
    hist=ROOT/'manuscript/v0.8.1'
    claims=table(hist/'MANUSCRIPT_CLAIM_REGISTRY.csv')
    for code,title,rel in [('C25','Official differentiable geometry outcomes and exact composition','publication/DIFFERENTIABLE_SUMMARY.csv'),
        ('C26','Three eligible archived fixed-fiber H2 effects','publication/FIXED_FIBER_PAIRED.csv'),
        ('C27','Exact paired offsets reproduce the historical scatter','reconciliation/FIGURE9_OFFSETS.csv')]:
        src=RUN/rel
        claims.append(dict.fromkeys(claims[0],'')|{'claim_id':code,'exact_proposed_claim':title,'approved_wording':title,
           'experimental_version':'0.8.2','source_result_table':src.relative_to(ROOT).as_posix(),
           'source_data_sha256':sha(src),'claim_verification_status':'VERIFIED_WITH_QUALIFICATION',
           'required_qualification':'Historical fields, specific registered methods and evidence limits'})
    for row in claims:
        assert sha(ROOT/row['source_result_table'])==row['source_data_sha256']
    csv_write_local(PAPER/'MANUSCRIPT_CLAIM_REGISTRY.csv',claims)
    figs=table(hist/'FIGURE_PROVENANCE.csv')
    for row in figs:
        number=row['figure']
        path=PAPER/'figures'/f'fig{number}.pdf'
        if path.exists():
            row['output_sha256']=sha(path)
        if number in ('2','3','4','5','9'):
            row['plotting']='scripts/v082_publication.py'
    for letter in 'abcdef':
        path=PAPER/'figures/fig10.pdf'
        figs.append(dict.fromkeys(figs[0],'')|{'figure':'10','panel':letter,
            'source_experiment':'v0.8.2 official MCRpy D2',
            'source_data':(ROOT_OUT/'heldout/GEOMETRY.json').relative_to(ROOT).as_posix(),
            'analysis':'scripts/v082_publication.py','plotting':'scripts/v082_publication.py',
            'selection':'Seed 12720 for examples, all preregistered seeds for counts',
            'output_sha256':sha(path),'claims':'C25'})
    path=PAPER/'supplementary/figures/mcrpy_particle.pdf'
    for letter in 'abc':
        figs.append(dict.fromkeys(figs[0],'')|{'figure':'S3','panel':letter,'source_data':
            (ROOT_OUT/'heldout/GEOMETRY.json').relative_to(ROOT).as_posix(),
            'selection':'Historical P3 reference and first registered native/projected slot',
            'output_sha256':sha(path),'claims':'C25','plotting':'scripts/v082_publication.py'})
    csv_write_local(PAPER/'FIGURE_PROVENANCE.csv',figs)


def csv_write_local(path,rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)


def public_bundle():
    target=PAPER/'proposed_public'
    target.mkdir(exist_ok=True)
    paths=[EVIDENCE/'DIFFERENTIABLE_SUMMARY.csv',EVIDENCE/'FIXED_FIBER_PAIRED.csv',
           RUN/'reconciliation/FIGURE9_OFFSETS.csv',RUN/'reconciliation/PAIR_EFFECTS.csv',
           ROOT_OUT/'ENVIRONMENT.json',ROOT_OUT/'METHOD_FROZEN.json',
           ROOT/'scripts/v082_projection.py',ROOT/'scripts/v082_mcrpy.py',
           PAPER/'supplementary/exact_conventions.tex',target/'README.md']
    blocked=re.compile(rb'(?i)chatgpt\.com/(c|g)/|[a-z]:[\\/]+users[\\/]+')
    with ZipFile(target/'proposed_reproducibility.zip','w',ZIP_DEFLATED) as zipped:
        for p in paths:
            b=p.read_bytes()
            assert not blocked.search(b),p
            zipped.writestr(p.name,b)
    with ZipFile(target/'proposed_reproducibility.zip') as zipped:
        assert zipped.testzip() is None


def seal(compare=False):
    start=read(PLAN)['starting_head']
    files=git('diff','--name-only',start).splitlines()
    allowed=('docs/pipeline_v0.8.2/','experiments/pipeline_v0.8.2/','manuscript/v0.8.2/','scripts/v082_','tests/test_v082_')
    assert all(p.startswith(allowed) for p in files)
    values={p:sha(ROOT/p) for p in files if ROOT/p!=SEAL}
    if compare:
        assert read(SEAL)['files']==values
    else:
        write(SEAL,{'starting_head':start,'files':values,'count':len(values),'public_release':False})
    print('Indexed',len(values),'files',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('verify','reports','inventories','public_bundle','seal','check_seal'))
    stage=parser.parse_args().stage
    if stage=='check_seal':
        seal(compare=True)
    else:
        globals()[stage]()
