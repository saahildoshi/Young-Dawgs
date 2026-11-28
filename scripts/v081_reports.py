"""Render evidence-linked v0.8.1 reports from locked observations."""
import csv

from scripts.v080_recalculate import ROOT, campaign, read, table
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


def handoff(s, native, tested):
    audits=read(RUN/'statistical_reanalysis/AUDIT.json')
    changes={r['comparison']:r for r in audits['MATCHED_TESTS']}
    rng=[r['fiber_hamming'] for r in read(RUN/'rng_stream_controls/PIXEL_CONTRASTS.json')['observations']
         if r['method']=='INDEPENDENT' and r.get('fiber_hamming') is not None]
    rendered=read(RUN/'validation/PDF_BUILD.json')
    assessed=[r['complete_delta'] for r in s['fixed_pairs'] if r['complete_delta'] is not None]
    cohorts=sum(r['pairs'] for r in s['mechanism_summary'])
    complete=sum(r['complete_pairs'] for r in s['mechanism_summary'])
    seed_lines=[]
    for r in s['mechanism_summary']:
        seed_lines.append(f"- {r['field']}, {r['complete_pairs']}/{r['pairs']} complete paired seeds. Mean gain {fmt(r['mean_delta'],100)} pp, between-seed SD {fmt(r['sd_delta'],100)} pp, {r['active_favorable']} ranked wins and {r['neutral_favorable']} neutral wins. Mean strict structural gain {fmt(r['mean_structural_delta'])}.")
    strains=[r for r in s['strain_pairs'] if r['complete_delta'] is not None]
    meshes=[r for r in s['H3_pairs'] if r['complete_delta'] is not None]
    qty=native['executions']
    status=native['registered_submissions']
    doc('HANDOFF',['# v0.8.1 handoff',
        f"The {rendered['manuscript']['pages']}-page revised article and {rendered['supplementary']['pages']}-page supplement compiled for supervisor review. The narrow contribution is an inspectable LLM-proposed representation change with a field-dependent numerical effect. The matched historical tests leave the incremental value of measured feedback unestablished.",
        '## Reconstruction and historical controls',
        'The Yeong–Torquato-inspired local exact-count exchange comparator evaluated the particle field, transverse fiber development field, and four external F1 fields. Three multiresolution annealing starts with 40,000 proposals each gave 24 exact-count layouts that failed the morphology gate. The visible-matched follow-up used three fixed structured initializations and 32 region translations per start. All 24 held-out slots passed. The reported runtimes, visible errors, withheld errors, and two mechanical seed diagnostics appear in the comparison report.',
        'All 33 historical field-by-arm ablation means are available. On F1_EXT_02, ranked fibers gave strict loss 0.233, ranked voids 0.516, and combined placement 0.170. The older transfer and calibration means (1.029 and 1.057) each include a failed loss-5 slot. Their eligible-only means were 0.588 and 0.619. The later 0.564 original estimate came from a separate discovery seed block. The two adapted trajectories gave 0.156 and 0.200 strict loss and 1.778% and 2.042% joint error. The registered extended-calibration comparison uses the original geometry and same reference and seed identities.',
        '[Direct baseline](V0_8_1_BASELINE_COMPARISON_RESULTS.md) · [Historical reconciliation](V0_8_1_MECHANISM_ABLATION_RECONCILIATION.md) · [Extended calibration](V0_8_1_EXTENDED_CALIBRATION_MECHANICS.md)',
        '## Paired mechanism and numerical observations',
        f'The native comparison completed {complete} of {cohorts} assigned pairs on historical discovery fields. Positive paired gains favor ranked placement.',
        '\n'.join(seed_lines),
        f"Separated phase RNG streams left fiber-mask differences of {fmt(min(rng),100)}% to {fmt(max(rng),100)}% of pixels among complete independent-stream pairs. The fixed-fiber intervention reproduced the exact neutral fiber pixels. The original ranked first slots failed solid connectivity. The bounded topology-gated follow-up admitted three EXT02 geometries and zero EXT04 geometries. The number of complete native conditional pairs is {len(assessed)}."+
        (f" The observed neutral-minus-ranked joint error is {fmt(assessed[0],100)} pp for that anchor." if assessed else ''),
        f"Complete-pair counts are {len(meshes)} for same-mesh H3 verification and {len(strains)} for ordinary plane strain. H3 and constitutive values, the same-level responses, and missing dispositions are in their reports. Native boundary restraints and handling of corner-only contacts are specified in the supplement.",
        '[Paired seeds](V0_8_1_MULTISEED_MECHANISM_VALIDATION.md) · [Fixed fibers](V0_8_1_FIXED_FIBER_COUNTERFACTUALS.md) · [Mesh verification](V0_8_1_NUMERICAL_VERIFICATION.md) · [Constitutive sensitivity](V0_8_1_CONSTITUTIVE_SENSITIVITY.md)',
        '## Prospective data and statistical corrections',
        f"The archive screen identified zero unused eligible porous scan groups and zero authenticated independent specimens. Disposition `{s['prospective']}`. The selection used authenticated native-coordinate pools, prior-group exclusion, and preregistered void and topology thresholds. The active mechanism was not prospectively evaluated on a new porous field.",
        f"P3 catalog feedback effects were {fmt(changes['P3_catalog_A']['mean_fraction'],100)} pp for 1640 MPa and {fmt(changes['P3_catalog_B']['mean_fraction'],100)} pp for 1740 MPa. Exact ties contribute repeated copies of the same sign-flip statistic, leaving the tail fraction unchanged. A 5:1 sign split among six nonzero effects cannot by itself imply a two-sided weighted tail of 14/64, and this test has an inclusive minimum of 4/64 for mixed signs. For the historical H1 revision comparison the accepted responses were 36→30 (informative) and 30→30 (control), each out of 36 per stage. Its 10% decomposition was +1.479 pp accepted numerical error, 0 pp clipping, and −1.667 pp missing response penalty. The informed-objective fallback occurred in some selected slots, while other selected slots scored in support.",
        '[Prospective source report](V0_8_1_PROSPECTIVE_POROUS_SOURCE_AUDIT.md) · [Exact statistics](V0_8_1_STATISTICAL_REANALYSIS.md) · [Reviewer matrix]('+LINK+'reviewer_response/REVIEWER_RESPONSE_MATRIX.csv)',
        '## Native provenance and verification',
        f"The execution receipts record {qty.get('LICENSED_SOURCE_SOLVE',0)} new licensed source attempts and {qty.get('INDEPENDENT_READ_ONLY_RST_REOPEN',0)} independent read-only reopens. Registered requests include {status.get('AUTHENTICATED_EXACT_REUSE',0)} exact prior-cache uses and {status.get('LOCAL_EXACT_REUSE',0)} local cache uses. The process totals were {native['execution_seconds']/60:.1f} minutes and {native['logical_raw_bytes']/2**30:.2f} GiB; the maintained suite passed {tested['maintained_passed']} tests. Historical compact records, older unavailable native outputs, and new qualification failures retain their separate dispositions.",
        'The Git release index lists changed evidence and byte-level digests. No historical tracked data were modified. Approval remains pending for authorship, reuse and data rights, and journal-specific requirements. No external contact, submission, publication, or push occurred.',
        '[Article](../../manuscript/v0.8.1/build/manuscript.pdf) · [Supplement](../../manuscript/v0.8.1/build/supplementary.pdf) · [Dr. Wang review guide](DR_WANG_MANUSCRIPT_REVIEW_GUIDE.md) · [Validation](V0_8_1_VALIDATION.md)'])


def run():
    s=read(FOR_PAPER)
    fixed_measured=[r for r in s['fixed_pairs'] if r['complete_delta'] is not None]
    refined=[r for r in s['H3_pairs'] if r['complete_delta'] is not None]
    strain=[r for r in s['strain_pairs'] if r['complete_delta'] is not None]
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
    historic=table(campaign(8)/'reproducibility/tables/FIELD_COMPARISONS.csv')
    structure=['| Field | Transfer | Matched conventional | LLM adaptation | Extended conventional | Visible exchange |',
               '|---|---:|---:|---:|---:|---:|']
    for r in s['baseline']:
        key=r['field']
        if not key.startswith('F1_EXT'):
            continue
        conditions={v['condition']:float(v['structural_loss']) for v in historic if v['field']==key}
        structure.append(f"| {key} | "+' | '.join(fmt(conditions[k]) for k in ('A','B','C','B_EXTENDED'))+f" | {fmt(r['strict_loss'])} |")
    doc('BASELINE_COMPARISON_RESULTS',['# Direct reconstruction comparison',
        'The visible-only follow-up used four held-out seeds per field. Loss scales are field-family specific. The two mechanical follow-up rows each represent the first scheduled single realization; no distributional inference or matched seed ranking across methods is claimed.',
        '\n'.join(bs),'External F1 strict loss uses the same independent descriptor definitions. The cohort means below use each method’s registered seed block and failure-inclusive denominator.',
        '\n'.join(structure),'The richer-information correlation branch produced 24 exact-count outputs with no eligible structure. The complete failures and alternative diagnostics are retained. The slot table provides Wasserstein distances as post-selection distribution diagnostics, full visible evaluation counts, proposal and accepted-exchange counts, native hit indicators, and processing time. The shape-aware and correlation implementations both ran on CPU. The benchmark has no matched accounting for private model compute or total cross-method runtime.',
        '[Comparator slots and costs]('+LINK+'tables/VISIBLE_EXCHANGE_BASELINE.csv) · [Correlation diagnostic]('+LINK+'tables/EXTERNAL_RECONSTRUCTION_BASELINE.csv) · '+NATIVE_LINK+'visible_exchange_baseline/NATIVE_RESULTS.json)'])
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
    mesh_lines=[]
    preceding={(r['field'],r['seed']):r for r in s['mechanism_pairs']}
    for r in refined:
        h2=preceding[r['field'],r['seed']]
        gain,h2_gain=r['complete_delta'],h2['complete_delta']
        mesh_lines.append(f"For {r['field']} seed {r['seed']}, neutral-minus-active gain changed from {fmt(h2_gain,100)} pp at H2 to {fmt(gain,100)} pp at H3. The contrast {'retained its sign' if gain*h2_gain>0 else 'did not retain its sign'}. The corresponding neutral/ranked joint-hit indicators are {h2['original_hit2']}/{h2['active_hit2']} at H2 and {r['original_hit2']}/{r['active_hit2']} at H3.")
    stress_rows=['| Arm | Axis | Matrix Q95/nominal H2 → H3 | Fiber energy share H2 → H3 |',
                 '|---|---|---:|---:|']
    h2_slots={(r['field'],r['seed'],r['arm']):r for r in records('multiseed_mechanism')}
    for h3 in records('mesh_verification'):
        if not h3['complete']:
            continue
        h2=h2_slots[h3['field'],h3['seed'],h3['arm']]
        for axis in ('X','Y'):
            m2,m3=(x['phase_sharing'][axis]['1']['relative_Q95'] for x in (h2,h3))
            f2,f3=(x['phase_sharing'][axis]['2']['elastic_energy_share'] for x in (h2,h3))
            stress_rows.append(f"| {h3['arm']} | {axis} | {fmt(m2)} → {fmt(m3)} | {fmt(f2,100)}% → {fmt(f3,100)}% |")
    doc('NUMERICAL_VERIFICATION',['# Matched mesh verification',
        'All relative errors use generated and reference properties at the same mesh level. H2 and H3 have four and sixteen elements per labeled source pixel, respectively.',
        h3_scope,
        *mesh_lines,
        *(['\n'.join(stress_rows)] if len(stress_rows)>2 else []),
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
    handoff(s,native,tested)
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
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    run()
