"""Freeze and execute the F1 geometry-only calibration."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np
from PIL import Image

from scripts.v070_protocol import read,sha,write
from scripts.v077_geometry import (
    CALIBRATION_SEEDS,CANDIDATES,CATALOG,GENERATOR,GENERATOR_LOCK,HISTORY,MORPHOLOGY,
    POLICY,REFERENCE_METRICS,describe,load_generator,
)
from scripts.v077_protocol import DOC,REPO,RUN,SOURCE,now

COLOR = np.array([[230,232,233],[12,121,112],[39,36,44]],dtype=np.uint8)
LIMITS = {
    'fiber.complete':[400,548], 'fiber.diameter_mean_px':[7.35,8.60],
    'fiber.diameter_sd_px':[2.1,3.8], 'fiber.aspect_q90':[1.65,2.75],
    'fiber.centroid_nn_mean_px':[7.75,9.75], 'fiber.largest_component_fraction':[0.,.052],
    'fiber.noise_pixel_fraction':[0.,.004], 'fiber.window_32px_fraction_sd':[.030,.115],
    'fiber.max_bbox_x_px':[0,92], 'fiber.max_bbox_y_px':[0,92],
    'fiber.strip_peak_x':[0.,.66], 'fiber.strip_peak_y':[0.,.66],
    'void.complete':[1,9], 'void.count4':[2,12], 'void.diameter_mean_px':[7.5,38.],
    'void.aspect_q90':[1.,3.1], 'void.largest_component_fraction':[.22,.8],
    'void.max_bbox_x_px':[0,64], 'void.max_bbox_y_px':[0,64],
    'void.noise_pixel_fraction':[0.,.012], 'void.window_32px_fraction_sd':[.038,.117],
    'void.strip_peak_x':[0.,.27], 'void.strip_peak_y':[0.,.27],
    'fiber_void.fiber_pixels_within_2px_of_void_fraction':[0.,.024],
}


def value(row, key):
    phase,metric=key.split('.',1)
    return row[phase][metric]


def register():
    if POLICY.exists() or CATALOG.exists():
        raise FileExistsError('F1 morphology policy is already registered')
    ref=read(REFERENCE_METRICS)
    archive=read(HISTORY)
    observed={}
    for key,edge in LIMITS.items():
        refs=[value(x['descriptors'],key) for study in archive.values() for x in study['arrays']]
        refs=[v for v in refs if v is not None]
        observed[key]={'reference':value(ref,key),'historical_range':[min(refs),max(refs)] if refs else None,
                        'registered_bound':edge}
    write(POLICY,{'frozen_utc':now(),'source_sha256':sha(REFERENCE_METRICS),'historical_sha256':sha(HISTORY),
        'counts':read(SOURCE)['phase_counts'],'limits':LIMITS,'observed_range_context':observed,
        'numerical_limits_rationale':'Bounds are rounded outward from the reference and three genuine F1 revision cohorts, with explicit guardrails on merged fiber regions, thin void channels, isolated pixels and void dominance. They define this finite research family, not physical tolerances.',
        'mandatory_topology':'Exactly one four-connected solid spanning both X and Y; no corner-only links between components, and no spanning voids.',
        'minimum_pairwise_label_hamming':.25,'minimum_unique_arrays':12,'all_calibration_attempts_required':True})


def feasible(observed, policy):
    reasons=[]
    if observed['phase_counts'] != policy['counts']:
        reasons.append('COMPOSITION')
    if not observed['topology']['jointly_admissible']:
        reasons.append('EXPLICIT_VOID_TOPOLOGY')
    if observed['void']['spans_x'] or observed['void']['spans_y']:
        reasons.append('VOID_CHANNEL')
    for key,(minimum,maximum) in policy['limits'].items():
        v=value(observed,key)
        if v is None or not minimum<=v<=maximum:
            reasons.append(key)
    return reasons


def realize(cfg, parameters, seed, directory):
    directory=Path(directory)
    output=directory/f'seed_{seed}.json'
    field=directory/f'seed_{seed}.npy'
    lock=read(GENERATOR_LOCK)
    compiled=sha(GENERATOR)
    if compiled!=lock['sha256']:
        raise ValueError('Frozen generator changed')
    policy=read(POLICY)
    if output.exists():
        old=read(output)
        if old['parameters']!=parameters or old['generator_sha256']!=compiled or old['policy_sha256']!=sha(POLICY):
            raise ValueError('Saved F1 geometry identity changed')
        if old.get('array_sha256') and sha(field)!=old['array_sha256']:
            raise ValueError('Saved F1 geometry bytes changed')
        return old
    row={'configuration_id':cfg,'seed':seed,'parameters':parameters,'generator_sha256':compiled,
         'policy_sha256':sha(POLICY),'status':'GENERATION_FAILED','failures':[]}
    generator=load_generator()
    start=perf_counter()
    try:
        labels=generator.generate_microstructure(seed,parameters)
        elapsed=perf_counter()-start
        second=generator.generate_microstructure(seed,parameters)
        obs=describe(labels)
        reasons=feasible(obs,policy)
        if elapsed>lock['runtime_limit_seconds']:
            reasons.append('REGISTERED_GENERATION_TIME_LIMIT')
        if not np.array_equal(labels,second):
            reasons.append('REPLAY_DIFFERENCE')
        directory.mkdir(parents=True,exist_ok=True)
        np.save(field,labels,allow_pickle=False)
        Image.fromarray(COLOR[labels]).save(field.with_suffix('.png'))
        row.update(status='INELIGIBLE' if reasons else 'ELIGIBLE',failures=reasons,generation_seconds=elapsed,
            observation=obs,array_sha256=sha(field),semantic_sha256=hashlib.sha256(labels.tobytes()).hexdigest(),
            source_array_path=field.relative_to(REPO).as_posix())
    except (RuntimeError,ValueError) as error:
        row.update(failures=[str(error)],generation_seconds=perf_counter()-start)
    write(output,row)
    return row


def summarize(cfg, parameters):
    rows=[realize(cfg,parameters,seed,MORPHOLOGY/'calibration'/cfg) for seed in CALIBRATION_SEEDS]
    good=[r for r in rows if r['status']=='ELIGIBLE']
    arrays=[np.load(REPO/r['source_array_path'],allow_pickle=False) for r in good]
    minimum=min((float(np.mean(a!=b)) for i,a in enumerate(arrays) for b in arrays[i+1:]),default=0.)
    policy=read(POLICY)
    signatures={r['semantic_sha256'] for r in good}
    eligible=len(good)==len(rows) and len(signatures)>=policy['minimum_unique_arrays'] and minimum>=policy['minimum_pairwise_label_hamming']
    measures={}
    all_metrics=list(LIMITS)+['fiber.centroid_nn_cv','void.centroid_nn_mean_px','fiber_void.fiber_to_void_distance_median_px']
    for key in all_metrics:
        items=[value(r['observation'],key) for r in good]
        items=[v for v in items if v is not None]
        measures[key]=mean(items) if items else None
    for phase in ('fiber','void'):
        measures[f'{phase}.S2_x_minus_y_lag8']=mean(r['observation'][phase]['S2_x'][2]-r['observation'][phase]['S2_y'][2] for r in good) if good else None
    return cfg,{'parameters':parameters,'eligible':eligible,'accepted':len(good),'attempted':len(rows),
                'minimum_pairwise_label_hamming':minimum,'distinct_images':len(signatures),'descriptor_means':measures,
                'failures':{str(r['seed']):r['failures'] for r in rows if r['failures']}}


def calibrate():
    if CATALOG.exists():
        raise FileExistsError('F1 catalog is already frozen')
    proposed=read(CANDIDATES)
    if proposed['geometry_seeds']!=CALIBRATION_SEEDS:
        raise ValueError('Calibration seeds differ from the frozen catalog plan')
    rows={}
    with ProcessPoolExecutor(max_workers=2) as pool:
        work=[pool.submit(summarize,cfg,params) for cfg,params in proposed['parameters'].items()]
        for future in work:
            cfg,data=future.result()
            rows[cfg]=data
            print(cfg,data['accepted'],data['eligible'],data['failures'],flush=True)
    keep={cfg:data for cfg,data in rows.items() if data['eligible']}
    write(MORPHOLOGY/'CALIBRATION_SUMMARY.json',rows)
    if len(keep)<4:
        raise ValueError('Insufficient F1 feasible diversity for a four-query catalog')
    write(CATALOG,{'frozen_utc':now(),'mechanical_information_used':False,'generator_sha256':sha(GENERATOR),
        'policy_sha256':sha(POLICY),'calibration_sha256':sha(MORPHOLOGY/'CALIBRATION_SUMMARY.json'),
        'entries':keep,'excluded':sorted(set(rows)-set(keep))})
    ref=read(SOURCE)
    path=DOC/'V0_7_7_F1_GENERATOR_AND_CATALOG.md'
    text=(
        '# F1 source and structural catalog\n\n'
        f'The authenticated, unaugmented 256 × 256 F1 field contains {ref["phase_counts"]["0"]:,} matrix pixels, '
        f'{ref["phase_counts"]["1"]:,} transverse inclusion pixels, and {ref["phase_counts"]["2"]:,} void pixels. '
        'Prepared image pixels match the original TIFF and the evaluator array matches the native annotation. '
        'The circular fiber annotations and void thresholds are approximate. The crop is a single selected field '
        'with no physical pixel calibration.\n\n'
        'The researcher-adapted generator derives from the genuine F1_C_02/r1 response. It packs circular '
        'cross-sections and samples whole void candidates at exact composition. Spatial variants change center '
        'correlation and placement while leaving individual fiber cross-sections circular. All coefficients are '
        'fixed before evaluation. The original adaptation exposed unsupported islands in one prequalification '
        'draw. Whole void candidates are now screened before fiber packing, with the original trace retained '
        'and the production geometry cohort registered on previously unused seeds.\n\n'
        f'Geometry-only calibration examined {len(rows)} configurations on {len(CALIBRATION_SEEDS)} '
        f'realizations each. {len(keep)} passed all structural, deterministic replay and diversity requirements. '
        'Excluded configurations and per-seed failures are retained in the calibration summary. Only the '
        'admitted catalog may enter new mechanical experiments.\n'
    )
    path.write_text(text,encoding='utf-8',newline='\n')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('register','calibrate'))
    globals()[cli.parse_args().stage]()
