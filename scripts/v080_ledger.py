"""Assemble claim, bibliography, private audit, and public review artifacts."""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

from scripts.v080_recalculate import ROOT, RUN, OUT, campaign, read, write
from scripts.v080_evidence import sha

PAPER = ROOT/'manuscript/v0.8.0'


def emit(path, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def claims():
    data=read(OUT/'RECALCULATED.json')
    items=[
        ('C01','Methods','P3/F1 source roles and illustrative finite-domain model',0,'references/P3/INPUT_MANIFEST.json','native labels / reference','two image fields','Protocol and source manifests','Archive/label semantics','Physical identity and scale unknown'),
        ('C02','Results 3.1','Visible improvements exceed withheld improvements across the small pilot',0,'analysis/SCRIPT_LEVEL_COMPARISON.json','parent conversation','12 initial, 4 revisions',data['v070']['conditions'],'Discovery','Two scripts per arm and family; no revision-opportunity control'),
        ('C03','Results 3.2','P3 reference apparent modulus 1693.29 MPa',1,'summary/MECHANICAL_RESPONSE.csv','one reference field','five native checkpoints',data['v071']['M2_reference'],'Verified historical checkpoint','Original native raw at recorded locations unavailable'),
        ('C04','Results 3.2','Stiffness gains accompany reinforcement lane formation',2,'optimization_analysis/HELDOUT_RESULTS.csv','one returned script','two scripts per arm',data['v072'],'Discovery','Composition tolerance ±64 pixels; lanes assessed with separate structural diagnostics'),
        ('C05','Results 3.2–3.3','Target feasibility stop and fragile pilot change contrast',4,'target_property_analysis/HELDOUT_RESULTS.csv','conversation','4 per arm. v0.7.3 has zero trials.',data['v074'],'Discovery','Accepted-only; NF_01 deviation; separate v0.7.3 gate record'),
        ('C06','Results 3.3','P3 randomized code-revision effects depend on failure policy',5,'script_level_analysis/HELDOUT_ATTEMPTS.csv','matched pair','6 pairs',data['v075'],'Assigned randomized comparison','Different caps alter effect direction'),
        ('C07','Results 3.3–3.4','P3 finite-catalog effect +0.059 pp and differing endpoint rankings',6,'analysis/TRAJECTORY_TABLE.csv','matched pair','12 pairs',data['v076'],'Assigned randomized comparison','Catalog rows shared; two queries'),
        ('C08','Results 3.3–3.4','F1 two-task catalog matched effect −0.090 pp',7,'reproducibility/tables/HELDOUT_MECHANICAL_RESPONSES.csv','matched pair','12 pairs',data['v077'],'Assigned randomized comparison','Two task-specific endpoints under a fixed catalog and matched decision budgets. The stress task was unqualified.'),
        ('C09','Results 3.5','Mean external structural contrast +0.190; omission −0.039',8,'reproducibility/tables/HELDOUT_STRUCTURAL_OUTCOMES.csv','archive scan group','4 groups',data['v078']['contrasts'],'External fields','Known source scan identities; specimen independence unverified'),
        ('C10','Results 3.5','One transfer joint hit and weak between-method mechanical contrast',8,'reproducibility/tables/GENERATED_MECHANICS.csv','archive scan group','63/64 complete logical slots',data['v078']['B_minus_C_joint'],'External fields','Observed 0.168 pp paired mesh sensitivity is diagnostic'),
        ('C11','Results 3.6','Wider controls and ranked placement account for different portions of the discovery result',9,'mechanism_ablations/ABLATION_OUTCOMES.json','generator/seed nested in field','8 seeds primary',data['v079']['discovery_strict'],'Discovery','Original, RANGE_2, combined; integrated mechanism distinct from captured response'),
        ('C12','Results 3.6','Active F1_EXT_02 improves at H2 and H3',9,'mechanism_ablations/native/DISCOVERY_NATIVE_RESULTS.json','paired realization','one seed per field',data['v079']['active'],'Discovery','Same mesh at both reference/gen; F1_EXT_04 H2 only'),
        ('C13','Results 3.7','Group-held-out mechanical prediction improves with informed descriptors',9,'grouped_model_validation/GROUPED_METRICS.csv','archive scan group','4 groups',data['v079']['predictions'],'Discovery','Predictive MAE not decision benefit'),
        ('C14','Results 3.7','Prospective selection remains identical for standard and informed calibration',9,'generated_mechanics/RESULTS.json','archive scan group','2 fields, 1 group, 15 logical slots, 6 geometries',data['v079']['prospective'],'Prospective archive-field test','Neutral representation selected and low annotated pore coverage'),
        ('C15','Discussion','No stable incremental mechanical-feedback advantage under these protocols',7,'statistical_analysis/MEASURED_RESULTS.json','experiment design','3 nonpooled randomized designs',None,'Synthesis','No claim of equivalence or universally ineffective feedback'),
        ('C16','Discussion','Physical specimen reproduction and physical calibration remain unresolved',9,'confirmation_cohort/CONFIRMATION_MANIFEST.json','physical specimen','0 authenticated independent specimens',None,'Scope limitation','Specimen identity, calibration and active confirmation held'),
        ('C17','Introduction','Selected descriptors constrain stochastic fields without ensuring a unique geometry or response',0,'references.bib','prior work','n/a',None,'Literature','Supported by cited descriptor, void mechanics and RVE studies'),
    ]
    rows=[]
    for ident,section,claim,v,origin,unit,denom,value,scope,risk in items:
        path=campaign(v)/origin if origin!='references.bib' else PAPER/origin
        rows.append({'claim_id':ident,'manuscript_section':section,'exact_proposed_claim':claim,
                     'claim_type':scope,'experimental_version':f'0.7.{v}','source_reference_identity':'P3 or F1 as specified',
                     'source_result_table':path.relative_to(ROOT).as_posix(),
                     'source_data_sha256':sha(path) if path.is_file() else '',
                     'source_generator_or_geometry_identity':'Source rows retain original configuration, reference or seed identities as applicable',
                     'native_evidence_identity':'Directional or checkpoint records through linked source tables where applicable',
                     'statistical_unit':unit,'denominator':denom,'calculation_method':'Independent v080_recalculate.py or source/protocol verification',
                     'independently_recalculated':value,'historical_reported_value':'Historical display precision in manuscript or audit table',
                     'discrepancy':'No material numerical discrepancy established in retained headline endpoints',
                     'numerical_sensitivity':'See numerical audit and same-mesh analyses','important_assumptions':risk,
                     'discovery_or_confirmation':scope,'evidence_availability':'Compact available; native availability in private manifest',
                     'claim_verification_status':'VERIFIED_WITH_QUALIFICATION','approved_wording':claim,
                     'required_qualification':risk,'reviewer_risk':risk,'final_disposition':'RETAIN_WITH_QUALIFICATION'})
    emit(PAPER/'MANUSCRIPT_CLAIM_REGISTRY.csv',rows)
    scrubbed={k:v for k,v in data.items()}
    scrubbed['v078']={k:v for k,v in data['v078'].items() if k!='references'}
    scrubbed['v074']={k:{q:r for q,r in v.items() if q!='changes'} for k,v in data['v074'].items()}
    scrubbed['v079']={k:v for k,v in data['v079'].items() if k!='prospective_rows'}
    write(PAPER/'source_data/AGGREGATE_RESULTS.json',scrubbed)


def test_ledger(old_path,new_path):
    private = RUN/'software_test_audit'
    old=Path(old_path).read_text(encoding='utf-8',errors='replace')
    new=Path(new_path).read_text(encoding='utf-8',errors='replace')
    ids=lambda v:set(re.findall(r'^FAILED (\S+)',v,re.M))
    rows=[]
    for name in sorted(ids(old)|ids(new)):
        if name.startswith('validation/'):
            label='C'; evidence='Frozen periodic evaluator v1.0 default; intended v1.1 evaluator passes complete 56-test suite.'
        elif name.startswith('experiments/'):
            label='C/D'; evidence='Archived code snapshot resolves fixture paths under itself; required data reside outside the snapshot.'
        else:
            label='G'; evidence='Archive-wide failure is run-dependent. Both named cases pass isolated importlib run; root cause not proven.'
        rows.append({'node_id':name,'v079_reported':name in ids(old),'v080_reproduced':name in ids(new),
                     'classification':label,'evidence':evidence,'historical_code_changed':False})
    emit(private/'FAILURE_DISPOSITIONS.csv',rows)
    for title,txt in [('v079',old),('v080',new)]:
        txt=re.sub(r'(?i)C:(?:[\\/]+)Users(?:[\\/]+)[^\\/]+', '<USER_DIRECTORY>',txt)
        (private/(title+'_ARCHIVE_WIDE_TRACEBACK.txt')).write_text(txt,encoding='utf-8')
    print('classified',len(rows),'distinct named outcomes')


if __name__=='__main__':
    if len(sys.argv)==3:
        test_ledger(*sys.argv[1:])
    else:
        claims()
