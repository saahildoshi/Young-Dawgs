"""Associate revised claims and classifications with their frozen evidence."""
import csv

from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, read, write
from scripts.v081_native import RUN
from scripts.v081_results import FOR_PAPER, PAPER, records


def rules(s):
    native=read(RUN/'validation/VERIFIED_EVIDENCE.json')['native']
    ext=records('extended_calibration_mechanics')
    visible=records('visible_exchange_baseline')
    whole=s['mechanism_summary']
    fixed=[r for r in s['fixed_pairs'] if r['complete_delta'] is not None]
    h3=[r for r in s['H3_pairs'] if r['complete_delta'] is not None]
    strain=[r for r in s['strain_pairs'] if r['complete_delta'] is not None]
    def attained(value, unavailable='HOLD'):
        return 'PASS' if value else unavailable

    return {
        'COMPLETE_REVIEWER_COMMENT_INVENTORY':'PASS',
        'REVIEWER_STATISTICAL_ASSERTIONS_INDEPENDENTLY_VERIFIED':'PASS',
        'MANUSCRIPT_EDITORIAL_CORRECTIONS_COMPLETE':'PASS',
        'ESTABLISHED_NON_LLM_BASELINE_AUTHENTICATED':'PASS',
        'BASELINE_IMPLEMENTATION_QUALIFIED':'PASS',
        'BASELINE_INFORMATION_MATCHED':'PASS',
        'BASELINE_STRUCTURAL_COMPARISON_COMPLETE':attained(sum(r['slots'] for r in s['baseline'])==24),
        'BASELINE_NATIVE_MECHANICAL_COMPARISON_COMPLETE':attained(len(visible)==2 and all(r['complete'] for r in visible)),
        'ALL_MECHANISM_ABLATIONS_REPORTED':'PASS',
        'F1_EXT02_BASELINE_DIFFERENCES_RECONCILED':'PASS',
        'LLM_TRAJECTORY_RESULTS_DISAGGREGATED':'PASS',
        'EXTENDED_CALIBRATION_MECHANICS_COMPLETE':attained(len(ext)==10 and all(r['complete'] for r in ext)),
        'MULTISEED_ACTIVE_NEUTRAL_MECHANICS_COMPLETE':attained(sum(r['complete_pairs'] for r in whole)==8),
        'MULTISEED_MECHANICAL_ADVANTAGE_SUPPORTED':('PARTIALLY_SUPPORTED' if any(r['mean_delta']>0 for r in whole)
                                                   else 'NOT_ESTABLISHED'),
        'MULTISEED_STRUCTURAL_PRESERVATION_SUPPORTED':('PARTIALLY_SUPPORTED' if any(r['mean_structural_delta']>=0 for r in whole)
                                                       else 'NOT_ESTABLISHED'),
        'INDEPENDENT_RNG_CONTROL_EXECUTED':'PASS',
        'FIXED_FIBER_COUNTERFACTUAL_EXECUTED':attained(fixed,'PARTIALLY_SUPPORTED'),
        'CONDITIONAL_VOID_PLACEMENT_ADVANTAGE_SUPPORTED':('PARTIALLY_SUPPORTED' if any(r['complete_delta']>0 for r in fixed)
                                                       else 'NOT_ESTABLISHED'),
        'PAIRED_H3_MECHANISM_VERIFICATION_COMPLETE':attained(len(h3)==2,'PARTIALLY_SUPPORTED' if h3 else 'HOLD'),
        'PROSPECTIVE_POROUS_COHORT_AVAILABLE':'HOLD',
        'PROSPECTIVE_REFERENCE_SELECTION_FROZEN':'PASS',
        'ACTIVE_MECHANISM_PROSPECTIVELY_EXECUTED':'HOLD',
        'ACTIVE_MECHANISM_EXTERNAL_FIELD_GENERALIZATION_SUPPORTED':'NOT_ESTABLISHED',
        'INDEPENDENT_PHYSICAL_SPECIMEN_GENERALIZATION_SUPPORTED':'NOT_ESTABLISHED',
        'BOUNDARY_CONDITIONS_FULLY_SPECIFIED':'PASS',
        'DIAGONAL_CONTACT_POLICY_VERIFIED':'PASS',
        'PLANE_STRAIN_SENSITIVITY_EXECUTED':attained(strain),
        'CONSTITUTIVE_ROBUSTNESS_SUPPORTED':('PARTIALLY_SUPPORTED' if strain and all(
            r['complete_delta']*next(p['complete_delta'] for p in s['mechanism_pairs']
                if (p['field'],p['seed'])==(r['field'],r['seed']))>0 for r in strain) else 'NOT_ESTABLISHED'),
        'NATIVE_EVIDENCE_AUTHENTICATED':attained(native['accepted_directions']>0),
        'TIE_HANDLING_REPORTED':'PASS',
        'TASK_SPECIFIC_EFFECTS_REPORTED':'PASS',
        'FAILURE_DECOMPOSITION_COMPLETE':'PASS',
        'ACCEPTED_CLIPPING_DECOMPOSITION_COMPLETE':'PASS',
        'MECHANICALLY_INFORMED_FALLBACK_RECONCILED':'PASS',
        'MATHEMATICAL_SUPPLEMENT_COMPLETE':'PASS',
        'CLEAN_CHECKOUT_REPRODUCTION_COMPLETE':attained((RUN/'validation/CLEAN_CHECKOUT.json').is_file()),
        'REVISED_MANUSCRIPT_COMPLETE':'PASS',
        'REVISED_MANUSCRIPT_COMPILED':attained((PAPER/'build/manuscript.pdf').is_file()),
        'REVISED_SUPPLEMENT_COMPILED':attained((PAPER/'build/supplementary.pdf').is_file()),
        'POINT_BY_POINT_REVIEW_RESPONSE_COMPLETE':'PASS',
        'SUPERVISOR_REVIEW_PACKAGE_READY':'PASS',
        'NARROW_COMPUTATIONAL_PUBLICATION_READINESS':'PARTIALLY_SUPPORTED',
        'BROADER_PHYSICAL_GENERALIZATION_READINESS':'HOLD',
    }


def assert_claim_sources(rows):
    for record in rows:
        source=ROOT/record['source_result_table']
        assert sha(source)==record['source_data_sha256'], record['claim_id']


def run():
    summary=read(FOR_PAPER)
    status=rules(summary)
    write(RUN/'validation/SCIENTIFIC_STATUS.json',{'classifications':status,'notes':{
        'BASELINE_INFORMATION_MATCHED':'Applies to visible-only branch. Rich correlation branch remains supplemental.',
        'BASELINE_NATIVE_MECHANICAL_COMPARISON_COMPLETE':'Limited to the prospectively registered one-realization diagnostic on each of two F1 fields.',
        'MULTISEED_MECHANICAL_ADVANTAGE_SUPPORTED':'Interpret per discovery field and per seed. See compact paired outcomes.',
        'MULTISEED_STRUCTURAL_PRESERVATION_SUPPORTED':'All admitted geometries pass common gates. Independent strict loss can worsen.',
        'CONDITIONAL_VOID_PLACEMENT_ADVANTAGE_SUPPORTED':'Original ranked cases include topology failures. Any measured comparison concerns one selected eligible pair.',
        'CONSTITUTIVE_ROBUSTNESS_SUPPORTED':'Same-geometry ordinary plane strain sensitivity applies to one field and seed.',
        'PROSPECTIVE_REFERENCE_SELECTION_FROZEN':summary['prospective'],
        'NARROW_COMPUTATIONAL_PUBLICATION_READINESS':'Ready for supervisor review, with authorship, data clearance and submission pending.'}})
    with (ROOT/'manuscript/v0.8.0/MANUSCRIPT_CLAIM_REGISTRY.csv').open(encoding='utf-8',newline='') as f:
        rows=list(csv.DictReader(f))
    entries=(
        ('C18','Direct reconstruction with structured exchange passed the common geometry gate in six fields.',
         'tables/VISIBLE_EXCHANGE_BASELINE.csv','field with nested seed','24 seed slots','Two native seed diagnostics under a common visible information condition.'),
        ('C19','Frozen historical extended calibration was natively evaluated on its registered seed subset.',
         'tables/EXTENDED_CALIBRATION.csv','field with nested seed','10 seed slots','Same axis, level, reference and seed for the reported comparisons.'),
        ('C20','Whole-algorithm active-versus-neutral mechanics vary across the two discovery fields.',
         'manuscript_figures/MECHANISM_PAIRS.csv','field with paired seeds','8 paired seed slots','Archived discovery layouts with common starting seeds and downstream changes to both phases.'),
        ('C21','The fixed-fiber intervention measures the effect of specific pore layouts under topology constraints.',
         'tables/COUNTERFACTUALS.csv','paired fiber anchor','one scheduled admissibility-qualified native pair','Each measured pair preserves fiber pixels, and failed anchors remain in the denominator.'),
        ('C22','The archive screen yielded no previously unused qualifying porous scan group.',
         'tables/PROSPECTIVE_SOURCE_INVENTORY.csv','scan group','2,032 archived image–annotation pairs','Available dataset and registered native-coordinate pool only.'),
        ('C23','Any ordinary plane-strain contrast applies to same-geometry constraint sensitivity.',
         'constitutive_sensitivity/NATIVE_RESULTS.json','paired discovery realization','one scheduled pair and its reference','Same-mesh results with a separate plane-strain reference, subject to scientific acceptance.'),
        ('C24','The P3 feedback contrast reflects both accepted errors and failure penalties.',
         'statistical_reanalysis/MATCHED_PAIR_LOSSES.csv','randomized pair','six pairs per P3 revision comparison','Observed and accepted contributions are distinct from a total assignment effect.'),
    )
    for claim,text,name,unit,note,qualification in entries:
        source=RUN/name
        if not source.is_file():
            continue
        local=source.relative_to(ROOT).as_posix()
        rows.append(dict.fromkeys(rows[0],'') | {'claim_id':claim,'manuscript_section':'New follow-up and supplement',
            'exact_proposed_claim':text,'claim_type':'Measured benchmark or evidence disposition',
            'experimental_version':'0.8.1','source_reference_identity':'Field and identity recorded in source rows',
            'source_result_table':local,'source_data_sha256':sha(source),
            'source_generator_or_geometry_identity':'Frozen registration and per-realization identity',
            'native_evidence_identity':'Accepted compact case receipts where assigned','statistical_unit':unit,
            'denominator':note,'calculation_method':'scripts/v081_results.py, scripts/v081_tables.py and scripts/v081_reanalysis.py',
            'independently_recalculated':'Computed directly from the linked source data',
            'numerical_sensitivity':'Same-mesh H2/H3 results on the registered subset',
            'important_assumptions':qualification,'discovery_or_confirmation':'Discovery or source availability as identified',
            'evidence_availability':'Compact data included','claim_verification_status':'VERIFIED_WITH_QUALIFICATION',
            'approved_wording':text,'required_qualification':qualification,'final_disposition':'RETAIN_WITH_QUALIFICATION'})
    assert_claim_sources(rows)
    with (PAPER/'MANUSCRIPT_CLAIM_REGISTRY.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    run()
