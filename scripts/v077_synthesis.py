"""Build F1 research reports and tables from the frozen compact evidence."""
import argparse
from collections import Counter
import json
from statistics import mean, stdev

from scripts.v070_protocol import read,sha
from scripts.v077_analysis import ANALYSIS,CONFIRM,HOLD
from scripts.v077_geometry import MORPHOLOGY
from scripts.v077_mechanics import CATALOG,PROTOCOL,ROUTE
from scripts.v077_protocol import DOC,REPO,RUN,SOURCE,V076
from scripts.v077_reporting import TABLE,csv_table,doc
from scripts.v077_targets import TARGETS,TARGET_OBS,scores
from scripts.v077_trials import ASSIGN,CONV,FIRST,REGISTERED,ROOT,TRANSCRIPT


def report(filename,heading,*paragraphs):
    doc(filename,'# '+heading+'\n\n'+'\n\n'.join(paragraphs)+'\n')


def grid(headers,rows):
    def row(values):
        return '| '+' | '.join(str(x).replace('|','/').replace('\n',' ') for x in values)+' |'
    return '\n'.join((row(headers),row(('---',)*len(headers)),*(row(values) for values in rows)))


def num(value,digits=3):
    return 'Unavailable' if value is None else f'{value:.{digits}f}'


def percent(value,digits=3):
    return 'Unavailable' if value is None else f'{100*value:.{digits}f}'


def provenance():
    source=read(SOURCE)
    counts=source['phase_counts']
    survey=read(MORPHOLOGY/'CALIBRATION_SUMMARY.json')
    chosen=read(CATALOG)
    failed=[(cfg,entry['accepted'],entry['attempted'],entry['failures']) for cfg,entry in survey.items() if not entry['eligible']]
    eligible=sum(v['eligible'] for v in survey.values())
    attempts=sum(v['attempted'] for v in survey.values())
    minimum=min(v['minimum_pairwise_label_hamming'] for v in chosen['entries'].values())
    report('V0_7_7_F1_PARAMETRIC_GENERATOR.md','F1 parametric geometry generator',
           f"F1 is a single unaugmented 256 × 256 C/PEEK microscopy field from Fernhout Dataset I. Preparation reproduced the RGB values of the source TIFF and the native categorical mask. Phase pixel counts are matrix {counts['0']:,}, transverse fiber sections {counts['1']:,}, and void {counts['2']:,}. The commercial or experimental properties of this particular field remain unmeasured here. The original image and evaluator labels contain no visualization overlay or scale bar. Physical pixel calibration is unavailable.",
           'The researcher-adapted Python generator derives from the authenticated F1_C_02 revision 1 answer. It samples whole void candidates, retains a connected four-neighbor solid spanning both axes, and packs cross-sections to an exact phase census. Four controls change radius dispersion, spatial organization of circular-section centers, spacing of void lobes, and preference for fiber placement near pores. The circular construction inherits uncertainty in the approximate source annotation.',
           'An initial geometry screening exposed disconnected solid islands. The amended generator rejects unacceptable whole void candidates before packing, and its production geometry cohort uses new seeds. The original draft, arrays, and disposition are retained in the prequalification directory. Calibration, development, and held-out seed lists stayed separate and unchanged.')
    report('V0_7_7_F1_MORPHOLOGY_ENVELOPE.md','F1 morphology envelope',
           'The fixed envelope uses finite-field descriptors from F1 and 30 genuine earlier F1 arrays, with conservatively rounded empirical limits. The bound set covers cross-sectional region counts and equivalent diameters, two-point directional contrasts, local phase fractions, void components and windows, and distances between phases. All geometric lengths are in pixels.',
           'Four-connected solid spanning X and Y, explicit exclusion of point-only attachments and percolating voids, and component and noise safeguards control mechanical feasibility. The generated ensemble represents the chosen 2D morphology under a constrained synthetic family. Independent microscopy fields and a representative-volume analysis are outside this campaign.',
           'The exact threshold definitions are in the frozen policy, with per-attempt descriptors and failure reasons in morphology_qualification. Figure 03 shows selected bounds beside all admitted samples.')
    report('V0_7_7_DESIGN_CATALOG.md','Geometry-qualified F1 design catalog',
           f'{eligible} of {len(survey)} prospective designs passed all 12 registered geometry realizations. Admission used the first {len(chosen["entries"])} qualifying stable IDs before native target calibration. Minimum within-design pairwise pixel-label Hamming distance over the admitted set was {100*minimum:.2f}%.',
           grid(('Configuration','Accepted','Attempts','Geometry failures'),failed),
           'Exact parameters, replay hashes, phase count compliance, run times, and descriptor distributions are included in the compact catalog and calibration tables. Geometry acceptance is required independently for every subsequent mechanical realization.')
    rows=[]
    for cfg,item in survey.items():
        for p in sorted((MORPHOLOGY/'calibration'/cfg).glob('seed_*.json')):
            data=read(p)
            observation=data.get('observation') or {}
            rows.append({'configuration_id':cfg,'seed':data.get('seed',p.stem.split('_')[-1]),
               'admitted':cfg in chosen['entries'],'status':data.get('status'),
               'generator_sha256':chosen.get('generator_sha256'),'array_sha256':data.get('array_sha256'),
               'exact_composition':observation.get('phase_counts')==counts,
               'phase_counts':json.dumps(observation.get('phase_counts'),sort_keys=True),
               'runtime_seconds':data.get('generation_seconds')})
    csv_table(TABLE/'F1_CATALOG_REALIZATIONS.csv',rows)
    audit=read(RUN/'audit/HISTORICAL_RAW_AVAILABILITY.json')['counts']
    sources=read(RUN/'audit/INDEPENDENT_SOURCE_FIELDS.json')
    counts_by_set=[(name,info['paired_member_names'],len(info['parent_filename_prefixes'])) for name,info in
                   sources['F1'].get('inventory',{}).items()]
    p3=sources['P3']
    report('V0_7_7_INDEPENDENT_FIELD_AUDIT.md','Independent source and historical audit',
           f'Original archive members for the F1 TIFF and source mask were independently authenticated against the working artifacts. The prior P3 release passed a fresh check of 3,276 release-manifest hashes. A separate check of earlier ANSYS raw manifests authenticated {audit["AUTHENTICATED"]:,} available files, with {audit["UNAVAILABLE"]:,} unavailable. The raw audit retains every missing original path and identity.',
           'The F1 field was selected from the known-material cohort using proximity to median phase fractions among eligible nonzero-void tiles. The archive inventory found the following original image and label pairs. A filename prefix is a lead for tracing an acquisition and is insufficient to certify specimen independence.',
           grid(('F1 data set','Paired originals','Named parent prefixes'),counts_by_set),
           f"The P3 archives contain {p3.get('image_mask_pair_count','unavailable')} paired augmentations across {p3.get('source_coordinate_stem_count','unavailable')} coordinate stems. An independent recheck authenticated the supplied P3 image and mask members. The mapping of coordinate stems to original acquisitions and nonoverlapping specimen fields remains unresolved. The native label 5 interpretation remains provisional.",
           'An independent replication should select nonoverlapping original fields across verified specimen IDs, predefine the split by specimen, and preserve annotation and scale metadata. Overlapping tiles, mirrored versions and reused Dataset I records in Dataset II must stay in their original groups.',
           'F1 is under CC0 with attribution retained. P3 reuse requires CC BY 4.0 attribution and disclosure of modifications. Private conversation identifiers and native installation paths belong in private storage.')
    return {'attempts':attempts,'eligible':eligible,'study':len(chosen['entries'])}


def native_qualification():
    records=read(RUN/'mechanical_qualification/OBSERVED.json')['results']
    route=read(ROUTE)
    q=route['primary_stress_quantile_if_qualified']
    rows=[]
    for label,row in sorted(records.items()):
        identity=row['identity']
        if row['accepted']:
            rows.append((label,num(row['E_MPa']),num(row['matrix_stress_ratio']['90'],5),
                         num(row['matrix_stress_ratio']['95'],5),num(row['matrix_stress_ratio']['99'],5)))
    mods=grid(('Case','Modulus (MPa)','Q90 ratio','Q95 ratio','Q99 ratio'),rows)
    route_name=route['route'] or 'Unqualified'
    report('V0_7_7_DIRECTIONAL_MECHANICS.md','Directional licensed plane-stress mechanics',
           f'The selected H2 extraction route is **{route_name}**. For X loading, a 90° counterclockwise rotation maps original array X to the licensed Y solution frame. A normalized full specimen area converts signed reaction to positive compressive engineering stress. Each model uses explicit empty void cells, perfect solid bonding, plane stress and one lateral pin per connected solid. Both axes use the same illustrative material constants.',
           'The native checks cover prescribed displacement, phase areas, connectivity, reaction equilibrium, energy closure, strain and stress constitutive agreement, and independent extraction from the database and result files. The homogeneous, parallel-solid, parallel-void and local-void controls ran in both directions. The first three have analytical stiffness checks.',
           mods)
    note=(f'The primary T3 candidate metric qualified as Q{q}.' if q else
           'Native stress quantiles remain diagnostic. The registered primary stress metric did not pass qualification.')
    stress=[]
    for case in route['H2_vs_H3_matrix_stress']:
        d=case['stress_relative_differences']
        stress.append((case['case'],percent(d.get('90')),
                       percent(d.get('95')),percent(d.get('99'))))
    report('V0_7_7_STRESS_METRIC_QUALIFICATION.md','Qualification of matrix stress concentration',
           note+' Element-associated native von Mises values use the matrix elements only. The empirical inverse CDF is weighted by native element volume for a fixed thickness. The resulting stress percentile is divided by the magnitude of the full-envelope nominal Y stress at 0.5% compression.',
           'The original criterion tests Q95 first and Q90 second under the same registered numerical requirement. Q99 is retained as a higher-tail diagnostic. The metric is a local computational stress indicator for a 2D plane-stress continuum. Material strength, fracture and damage were outside scope.',
           grid(('Qualification case','H2–H3 Q90 shift (%)','H2–H3 Q95 shift (%)','H2–H3 Q99 shift (%)'),stress))


def calibration():
    target=read(TARGETS)
    data=read(TARGET_OBS)
    table=[]
    for task,d in sorted(target['qualification'].items()):
        opt=target['objectives'].get(task,{})
        table.append({'task':task,'qualification':'QUALIFIED' if d['qualified'] else 'UNQUALIFIED',
                      'T_y_MPa':target['T_y_MPa'],'T_x_MPa':opt.get('T_x_MPa'),'S_limit':opt.get('S_limit'),
                      'stress_quantile':opt.get('quantile'),'weights':json.dumps(opt.get('weights')),
                      'bands':json.dumps(target['bands']),'cap_sensitivity':json.dumps(target['scoring_caps']),
                      'diagnostics':json.dumps(d,sort_keys=True),'private_observations_sha256':sha(TARGET_OBS)})
    csv_table(TABLE/'TASK_TARGET_REGISTRATION.csv',table)
    valid=[r for cohort in data.values() for r in cohort['trials'] if r['complete']]
    exact=sum(c['exact_count'] for c in data.values())
    ranges=[(p, num(min(r[p] for r in valid)),num(mean(r[p] for r in valid)),num(max(r[p] for r in valid)))
            for p in ('E_y_MPa','E_x_MPa','S_y')] if valid else []
    comparisons=[]
    for t in sorted(target['objectives']):
        ordered=sorted(data,key=lambda cfg:(scores(data[cfg],t,target)['mean_loss'],cfg))
        hits=sum(scores(c,t,target)['hits_2'] for c in data.values())
        comparisons.append((t,ordered[0],hits,sum(len(c['trials']) for c in data.values()),', '.join(ordered)))
    stress=target['qualification']['T3']
    stress_diagnostic=(f"The competitive-design matrix stress spread was {percent(stress['competitive_relative_stress_spread'])}%. "
                       f"The observed paired mesh shift was {percent(stress['paired_refinement_relative_stress_difference'])}%.")
    report('V0_7_7_TARGET_REGISTRATION.md','Pre-experiment target calibration',
           f'The licensed private calibration used {len(data)} catalog configurations and had {len(valid)} complete mechanical response vectors. {exact} generated realizations met the exact-composition census. The common vertical target is {target["T_y_MPa"]} MPa.',
           grid(('Task','Qualification','Vertical (MPa)','Horizontal (MPa)','Stress limit','Weights'),
                [(r['task'],r['qualification'],r['T_y_MPa'],r['T_x_MPa'] or '—',num(r['S_limit'],6),r['weights']) for r in table]),
           grid(('Calibration response','Minimum','Mean','Maximum'),ranges),
           grid(('Task','Lowest-loss design','Joint 2% hits','Attempts','Increasing calibration loss'),comparisons),
           stress_diagnostic,
           ('Target rules were frozen before calibration. T2 requires measurable directional-ratio variation, rank changes, and imperfect rank correlation between moduli. T3 requires a qualified stress metric, separation larger than the paired mesh shift, and a joint hit in calibration. Private responses stayed with the evaluator.'),
           ('The complete target qualification diagnostics are in TASKS_FROZEN.json. An available stress measurement alone cannot establish a resolved stiffness–stress trade-off. The registered three-task contrast requires qualification of all three tasks.'))
    return ranges


def mechanical_response_table():
    pairs={}
    for path in sorted((RUN/'directional_mechanics').glob('*.json')):
        value=read(path)
        identity=value['identity']
        key=tuple(identity[k] for k in ('configuration_id','realization','partition','mesh_level','route','geometry_array_sha256'))
        pairs.setdefault(key,{})[identity['direction']]=value
    rows=[]
    for (cfg,seed,part,mesh,route,source),measure in pairs.items():
        x=measure.get('X',{})
        y=measure.get('Y',{})
        ex,ey=(v.get('E_MPa') if v.get('accepted') else None for v in (x,y))
        ratio=y.get('matrix_stress_ratio',{})
        phase=y.get('phase_results',{})
        raw=phase.get('1',{}).get('area_weighted_equivalent_stress_MPa',{})
        rows.append({'configuration_id':cfg,'seed':seed,'partition':part,'source_array_sha256':source,
                    'mesh':mesh,'route':route,'X_acceptance':x.get('status','UNAVAILABLE'),
                    'Y_acceptance':y.get('status','UNAVAILABLE'),'E_x_MPa':ex,'E_y_MPa':ey,
                    'E_x_over_E_y':ex/ey if ex is not None and ey else None,
                    **{f'Y_matrix_Q{q}_MPa':raw.get(q) for q in ('50','90','95','99')},
                    **{f'Y_matrix_Q{q}_ratio':ratio.get(q) for q in ('50','90','95','99')},
                    'Y_matrix_energy_share':phase.get('1',{}).get('elastic_energy_share'),
                    'Y_fiber_energy_share':phase.get('2',{}).get('elastic_energy_share'),
                    'X_matrix_energy_share':x.get('phase_results',{}).get('1',{}).get('elastic_energy_share'),
                    'X_fiber_energy_share':x.get('phase_results',{}).get('2',{}).get('elastic_energy_share'),
                    'X_native_sha256':x.get('native_result_sha256'),'Y_native_sha256':y.get('native_result_sha256')})
    csv_table(TABLE/'NATIVE_MECHANICAL_RESPONSE_VECTORS.csv',rows)
    return rows


def provenance_and_methods():
    provenance()
    report('V0_7_7_REPRODUCIBILITY.md','Reproducing the F1 evidence',
           'Use the repository environment and fixed seeds. Inspect the F1 AUTHENTICATION record for source TIFF and annotation hashes and the catalog records for generator and per-array identities. The exact user specification and prospective plan are stored under protocol. Earlier releases remain separately versioned.',
           'For geometry replay, use the frozen generator and configuration parameters with Python and NumPy. Reproduce the envelope evaluation through the v077_catalog and v077_geometry modules. The stored array and descriptor identities verify deterministic replay without ANSYS.',
           'Recompute the inference with python -m scripts.v077_analysis analyze after the registered decision and held-out JSONs are present. Figure generation uses v077_reporting and v077_figures. Compact PNG, PDF, CSV, and JSON results accompany the plotting source. Standalone ChatGPT receipts should remain in the private project data.',
           'Native replay requires licensed ANSYS Mechanical APDL 2024 R1 and available raw storage. Use the same geometry hashes, mesh levels, directional rotation and boundary conditions in v077_mechanics. Raw database and result files reside under the machine-local artifact tree. Native readback identities are recorded per case.')
    report('V0_7_7_CONVENTIONAL_OPTIMIZERS.md','Four-query conventional optimizer policies',
           'Random search draws three distinct catalog configurations after the common initial choice, using a frozen trajectory-specific seed. The finite-catalog Gaussian-process comparator uses the same four observed task-specific scalar losses and frozen uncertainty-based acquisition. The physics heuristic uses only the frozen geometry, the illustrative constituent properties, and development responses relevant to each objective.',
           'The search space and four logical queries are shared with each LLM trajectory. Cached mechanical outcomes do not increase a method’s logical allowance. Repeated model choices can use a query without yielding new information. Wall times and search trajectories are recorded separately from the native validation burden.',
           'The exact policies, prior weights, feature construction and tie handling are stored under conventional_optimizers and in scripts/v077_optimizers.py.')
    trained=read(TARGETS) if TARGETS.is_file() else None
    task_disposition=(f"The native calibration qualified {', '.join(sorted(trained['objectives']))} for model trials. "
                      "T3 remained an evaluated candidate because its competitive stress variation fell below the observed paired mesh shift."
                      if trained and 'T3' not in trained['objectives'] else '')
    report('MANUSCRIPT_METHODS_V077.md','Methods for the F1 inverse-design benchmark',
           'A finite 256 × 256 transverse C/PEEK image with approximate circular fiber annotations and explicit pores defined one morphology family. Researcher adaptation of an authenticated generator produced exact label counts of 34,585 matrix, 29,668 fiber sections, and 1,283 void pixels. Measured cross-sectional morphology and connectivity governed admission before mechanical evaluation. Geometry, calibration, development and held-out realizations were partitioned by registered seeds.',
           'Independent X and Y plane-stress tests used licensed ANSYS MAPDL 2024 R1 PLANE182 with illustrative isotropic constituent moduli 1000 and 10000 MPa and Poisson ratio 0.30. Void interiors contributed no finite elements. The vertical model fixed axial displacement on both loading edges, with prescribed relative movement up to 0.005 and a minimal transverse constraint. A geometry-preserving rotation implemented X loading. Nominal stress divided axial reaction magnitude by the full normalized specimen area. Reopening the native files independently authenticated accepted output.',
           'The apparent modulus is nominal stress divided by strain for the qualified single-checkpoint route, or the fitted slope over five checkpoints for the full route. The stress candidate is the native area-weighted matrix equivalent-stress percentile at 0.005 strain divided by the Y nominal stress. Mesh refinement and analytical and geometric controls assessed numerical adequacy before use as an objective.',
           'Let dy = (Ey − Ty)/Ty and dx = (Ex − Tx)/Tx. The registered scalar loss is |dy|. The directional loss is (|dy| + |dx|)/2. The stiffness–stress loss is [|dy| + max(0, Sy/Slimit − 1)]/2. The all-attempt score averages losses after capping each at 0.10 and assigns 0.10 to an invalid or incomplete attempt. The standard target band is ±2% for each targeted modulus and Sy at or below its limit. Calibration excludes model outcomes and held-out measurements.',
           task_disposition,
           'Registered comparison uses five original decisions within each ordinary ChatGPT conversation, with four development queries and a final recommendation. Common packets describe geometry. The informative arm additionally receives measured outcomes relevant to the task. Initial choices and evaluation are frozen before within-task matching and allocation. Conventional trajectories use the same first choice and query budget. The held-out conversation-level effect is the matched difference in initial-to-final improvement. Inference enumerates the registered within-pair sign assignments under the sharp zero-effect null. The outcome reports identify the portions executed and the qualifications that actually passed.')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('provenance_and_methods','native_qualification','calibration','mechanical_response_table'))
    globals()[cli.parse_args().stage]()
