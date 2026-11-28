"""Render evidence-linked v0.8.1 reports from locked observations."""
import csv

from scripts.v080_recalculate import ROOT, read, write
from scripts.v081_native import RUN
from scripts.v081_results import FOR_PAPER, records

DOC=ROOT/'docs/pipeline_v0.8.1'
LINK='../../experiments/pipeline_v0.8.1/run_001/'
NATIVE_LINK='[Native observations]('+LINK


def doc(name,lines):
    dest=DOC/f'V0_8_1_{name}.md'
    dest.write_text('\n\n'.join(lines)+'\n',encoding='utf-8',newline='\n')


def fmt(value,multiplier=1):
    return f'{value*multiplier:.3f}' if value is not None else 'Unavailable'


def run():
    s=read(FOR_PAPER)
    fixed_measured=[r for r in s['fixed_pairs'] if r['complete_delta'] is not None]
    refined=[r for r in s['H3_pairs'] if r['complete_delta'] is not None]
    strain=[r for r in s['strain_pairs'] if r['complete_delta'] is not None]
    extended=records('extended_calibration_mechanics')
    pair_count=sum(r['pairs'] for r in s['mechanism_summary'])
    native_comp=sum(r['complete_pairs'] for r in s['mechanism_summary'])
    assessments=read(RUN/'validation/VERIFIED_EVIDENCE.json')
    native=assessments['native']
    tested=read(RUN/'validation/TEST_OUTCOMES.json')
    geometry=assessments['geometry']
    h3_scope=('Complete registered pairs for both discovery fields.' if len(refined)>=2 else
              'The available complete pair uses authenticated existing native output. Directional records give the resource and acceptance dispositions for the other cases.' if refined else
              'There is no complete refined pair. Directional records give the resource and acceptance dispositions.')
    ex=['| Field | Complete | B extended error (%) | A same-seed | B same-seed | C same-seed |',
        '|---|---:|---:|---:|---:|---:|']
    for r in s['extended_same_seed']:
        ex.append(f"| {r['field']} | {r['complete']}/{r['slots']} | "+' | '.join(fmt(r[k],100) for k in ('extended','A','B','C'))+' |')
    doc('EXTENDED_CALIBRATION_MECHANICS',['# Native extended conventional calibration',
        'Geometry was taken from the original v0.7.8 selection and exact original arrays. The four mechanical seeds in the key field and first two in each other field were registered before opening native values. Original A, B and C headline values remain unchanged. The table below uses the same subset across outcomes, with C averaging both trajectories.',
        '\n'.join(ex),NATIVE_LINK+'extended_calibration_mechanics/NATIVE_RESULTS.json) · [Same-seed table]('+LINK+'manuscript_figures/EXTENDED_SAME_SEED.csv)'])
    bs=['| Field | Eligible | Visible loss | Withheld loss | Minimum Hamming | Mean seconds | Native joint error (%) |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for r in s['baseline']:
        bs.append(f"| {r['field']} | {r['accepted']}/{r['slots']} | "+' | '.join(fmt(r[k]) for k in ('visible','strict_loss','minimum_pairwise_hamming','seconds'))+f" | {fmt(r['mechanical'],100)} |")
    doc('BASELINE_COMPARISON_RESULTS',['# Direct reconstruction comparison',
        'The visible-only follow-up used four held-out seeds per field. Loss scales are field-family specific. The two mechanical follow-up rows each represent the first scheduled single realization; no distributional inference or matched seed ranking across methods is claimed.',
        '\n'.join(bs),'The richer-information correlation branch produced 24 exact-count outputs with no eligible structure. The complete failures and alternative diagnostics are retained.',
        '[Comparator geometry]('+LINK+'visible_exchange_baseline/GEOMETRY.json) · '+NATIVE_LINK+'visible_exchange_baseline/NATIVE_RESULTS.json)'])
    mech=['| Field | Complete pairs | Mean gain (pp) | Median (pp) | SD (pp) | Active / neutral / tie | Structural gain | Original / active joint hits |',
          '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in s['mechanism_summary']:
        mech.append(f"| {r['field']} | {r['complete_pairs']}/{r['pairs']} | {fmt(r['mean_delta'],100)} | {fmt(r['median_delta'],100)} | {fmt(r['sd_delta'],100)} | {r['active_favorable']} / {r['neutral_favorable']} / {r['ties']} | {fmt(r['mean_structural_delta'])} | {r['original_hits']} / {r['active_hits']} |")
    doc('MULTISEED_MECHANISM_VALIDATION',['# Paired whole-algorithm outcomes',
        f'The sealed native comparison contains {pair_count} slots with {native_comp} complete pairs. Positive gains favor ranked void placement. The primary denominator uses all slots and caps mechanical error at 10%. Per-seed complete-case values remain alongside failure-aware scoring. Four additional fresh geometry seeds across the two fields provide structural evidence only.',
        '\n'.join(mech),'The fixed algorithm comparison varies downstream fiber placement through exclusion and RNG consumption. These stochastic layouts do not authenticate additional material specimens. Mean structural changes are kept separate from mechanical gains.',
        '[Per-seed pairs]('+LINK+'manuscript_figures/MECHANISM_PAIRS.csv) · '+NATIVE_LINK+'multiseed_mechanism/NATIVE_RESULTS.json)'])
    lines=['# Exact fixed-fiber counterfactuals',
        f"The audit verified {geometry['exact_fiber_matches']} materialized exact-fiber comparisons across the original and gated qualification stages. Every materialized active case preserves exact fiber locations and native phase counts. The registered original first-seed ranked cases failed the solid topology gate. The separately registered 8-attempt topology-gated follow-up qualified three ranked layouts on EXT02 and none on EXT04."]
    for r in fixed_measured:
        lines.append(f"On {r['field']} seed {r['seed']}, the first eligible topology-gated pair changed joint error from {fmt(r['original_error'],100)}% to {fmt(r['active_error'],100)}%, a conditional change of {fmt(r['complete_delta'],100)} percentage points favoring {'ranked placement' if r['complete_delta']>0 else 'neutral placement' if r['complete_delta']<0 else 'neither arm'}.")
    if not fixed_measured:
        lines.append('No complete admitted fixed-fiber native pair was measured.')
    lines.extend(['The result concerns these particular fixed pixels and pore arrangements. Topology failures are valid outcomes and the conditional native comparison does not estimate effects on anchors that did not pass.',
          NATIVE_LINK+'fixed_fiber_counterfactuals/NATIVE_RESULTS.json) · [Topology-gated scenarios]('+LINK+'fixed_fiber_counterfactuals/TOPOLOGY_GATED.json)'])
    doc('FIXED_FIBER_COUNTERFACTUALS',lines)
    doc('CONSTITUTIVE_SENSITIVITY',['# Same-geometry ordinary plane-strain sensitivity',
        'Only KEYOPT(3) changes relative to the primary finite-domain plane-stress solver. A separate acceptance route checks the native stress, strain and nonzero out-of-plane stress against the constitutive model, and retains all displacement, balance and independent reopening tests.',
        *(f"For {r['field']} seed {r['seed']}, the plane-strain joint errors were {fmt(r['original_error'],100)}% and {fmt(r['active_error'],100)}%, using a separate same-mesh plane-strain reference." for r in strain),
        *([] if strain else ['No complete new plane-strain pair was accepted under the registered scope.']),
        'This case-specific change in constraint does not establish physically calibrated transverse composite properties.',
        NATIVE_LINK+'constitutive_sensitivity/NATIVE_RESULTS.json)'])
    doc('NUMERICAL_VERIFICATION',['# Matched mesh verification',
        'All relative errors use generated and reference properties at the same mesh level. H2 and H3 have four and sixteen elements per labeled source pixel, respectively.',
        h3_scope,
        *(f"{r['field']} seed {r['seed']} gives an H3 neutral-minus-active contrast of {fmt(r['complete_delta'],100)} pp. The matching H2 contrast is {fmt(next((x['complete_delta'] for x in s['mechanism_pairs'] if (x['field'],x['seed'])==(r['field'],r['seed'])),None),100)} pp." for r in refined),
        'These are mesh sensitivity checks on the registered cases. An in-plane stress peak, averaged modulus, and directional agreement can have different resolution requirements.',
        NATIVE_LINK+'mesh_verification/NATIVE_RESULTS.json)'])
    doc('VALIDATION',['# Validation and numerical provenance',
        f"Scoped project tests passed {tested['maintained_passed']} tests. The previous archive-wide suite had 28 known failures, including an isolated-pass run-dependent workflow case plus archived snapshot/evaluator differences. Full archive-wide green status has not been established.",
        f"Verified {assessments['historical']['prior_manuscript_count']} previous release entries and {assessments['historical']['historical_study_files']} historical study hashes. All historical tracked outputs and previous PDF bytes were preserved.",
        f"New source and reopen executions: {native['executions']}. Accepted directional receipts: {native['accepted_directions']}. Accounted process time: {native['execution_seconds']/60:.1f} min. Retained native bytes: {native['logical_raw_bytes']/2**30:.2f} GiB.",
        ('The isolated checkout rebuilt both PDFs and regenerated compact results, verified representative array replay, and ran the focused tests.'
         if (RUN/'validation/CLEAN_CHECKOUT.json').is_file() else 'Isolated checkout verification remains pending.'),
        '[Evidence verification]('+LINK+'validation/VERIFIED_EVIDENCE.json) · [Test record]('+LINK+'validation/TEST_OUTCOMES.json)'])
    doc('PUBLICATION_READINESS',['# Publication readiness',
        'The revised narrow computational manuscript is ready for supervisor review. The established-method comparison distinguishes a weaker geometry-qualification route from a visible-only phase-preserving comparator. A direct comparator, matched native follow-up and explicit limits of pore isolation improve the evidentiary basis. Small field counts, sparse decision queries and no specimen authentication remain limiting.',
        'Publication of a claim about transfer to new porous fields requires at least one provenance-qualified new group and adequate independent specimens. Physical material prediction requires calibrated constituent properties, a defensible out-of-plane model, and material measurements.',
        'Authorship, human review, redaction, redistribution and the journal decision still require approval. No submission, contact or public release was made.',
        '[Dr. Wang guide](DR_WANG_MANUSCRIPT_REVIEW_GUIDE.md)'])
    doc('HANDOFF',['# v0.8.1 handoff','The revised study adds independent direct reconstruction, recovered extended-calibration mechanics, a multi-seed whole-algorithm test, and a fixed-fiber conditional test. The complete article and supplement describe their distinct estimands and domains.',
        f"All registered extended-calibration slots: {sum(r['complete'] for r in extended)}/{len(extended)} complete. Whole algorithm: {native_comp}/{pair_count} complete seed pairs. Fixed-fiber: {len(fixed_measured)} complete topology-gated native pairs. H3: {len(refined)} complete pairs. Ordinary plane strain: {len(strain)} complete pairs. Prospective external source gate: {s['prospective']}.",
        'The robust incremental benefit from measured LLM feedback remains unestablished. Broad physical and independent-specimen transfer claims are outside the evidence. The source audit found no unused admissible scan group under the registered porous-domain policy.',
        '[Manuscript](../../manuscript/v0.8.1/build/manuscript.pdf) · [Supplement](../../manuscript/v0.8.1/build/supplementary.pdf) · [Reviewer response](V0_8_1_REVIEWER_RESPONSE.md) · [Native and test verification](V0_8_1_VALIDATION.md)'])
    disposition={'ME-02a':('ADDRESSED_BY_NEW_EXPERIMENT' if strain else 'SCOPE_CLARIFIED',
                'Same-geometry plane-strain native comparison completed.' if strain else 'The numerical sensitivity lacks a complete accepted pair under the registered scope.'),
        'RE-03a':('ADDRESSED_BY_NEW_EXPERIMENT',f'Native completion {native_comp}/{pair_count} paired seeds. Reported effects apply to two discovery fields.'),
        'RE-03b':('ADDRESSED_BY_NEW_EXPERIMENT',f'Independent RNG diagnostics and {len(fixed_measured)} native exact-fiber pair(s); feasibility and effect direction are reported separately.')}
    path=RUN/'reviewer_response/REVIEWER_RESPONSE_MATRIX.csv'
    rows=list(csv.DictReader(path.open(encoding='utf-8',newline='')))
    for row in rows:
        if row['comment_id'] in disposition:
            row['disposition'],row['response']=disposition[row['comment_id']]
    with path.open('w',encoding='utf-8',newline='') as fp:
        table=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
        table.writeheader()
        table.writerows(rows)


if __name__=='__main__':
    run()
