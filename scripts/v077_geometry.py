"""F1 structural observations and fixed-composition geometry-only registration."""
from collections import Counter
import argparse
import hashlib
import importlib.util
import math
from statistics import mean
import time

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage.measure import regionprops

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v073_prepare import save_array
from scripts.v077_protocol import DOC, MICRO, REFERENCE, RUN, SEEDS, SOURCE, now

GENERATOR = RUN/'parametric_generator/generator.py'
GENERATOR_LOCK = GENERATOR.with_name('SOURCE_FROZEN.json')
CANDIDATES = RUN/'design_catalog/PROSPECTIVE_CANDIDATES.json'
CATALOG = RUN/'design_catalog/CATALOG_FROZEN.json'
MORPHOLOGY = RUN/'morphology_qualification'
REFERENCE_METRICS = MORPHOLOGY/'REFERENCE.json'
HISTORY = MORPHOLOGY/'HISTORICAL_STRUCTURAL_EVIDENCE.json'
POLICY = MORPHOLOGY/'ENVELOPE_FROZEN.json'
HISTORICAL = (('F1_B_02',0),('F1_C_02',0),('F1_C_02',1))
PARENT = ('F1_C_02',1)
CALIBRATION_SEEDS = list(range(9020,9032))
CROSS = ndi.generate_binary_structure(2,1)
ALL = ndi.generate_binary_structure(2,2)


def _avg(seq):
    return float(np.mean(seq)) if len(seq) else None


def regions(mask):
    ids, n = ndi.label(mask, CROSS)
    edge = set(np.unique(np.r_[ids[0],ids[-1],ids[:,0],ids[:,-1]]).tolist()) - {0}
    objects = list(regionprops(ids))
    complete = [region for region in objects if region.label not in edge]
    diam = [float(r.equivalent_diameter_area) for r in complete]
    aspect = [r.axis_major_length/r.axis_minor_length for r in complete if r.axis_minor_length > 0]
    centers = np.asarray([r.centroid for r in complete])
    nn = cKDTree(centers).query(centers,k=2)[0][:,1] if len(centers)>1 else []
    count = int(mask.sum())
    return {'count4':int(n),'count8':int(ndi.label(mask,ALL)[1]),'boundary_censored':len(edge),
        'complete':len(complete),'diameter_mean_px':_avg(diam),
        'diameter_sd_px':float(np.std(diam)) if diam else None,
        'diameter_q10_q50_q90_px':np.quantile(diam,[.1,.5,.9]).tolist() if diam else None,
        'aspect_q90':float(np.quantile(aspect,.90)) if aspect else None,
        'centroid_nn_mean_px':_avg(nn),'centroid_nn_cv':float(np.std(nn)/np.mean(nn)) if len(nn) else None,
        'largest_component_fraction':max((float(r.area)/count for r in objects),default=None),
        'noise_pixel_fraction':sum(float(r.area) for r in objects if r.area < 3)/count if count else None,
        'max_bbox_x_px':max((r.bbox[3]-r.bbox[1] for r in objects),default=0),
        'max_bbox_y_px':max((r.bbox[2]-r.bbox[0] for r in objects),default=0)}


def spanning(ids, axis):
    if axis == 1:
        ids=ids.T
    return sorted((set(ids[0].tolist()) & set(ids[-1].tolist())) - {0})


def topology(solid):
    ids,n=ndi.label(solid,CROSS)
    n8=ndi.label(solid,ALL)[1]
    x,y=spanning(ids,1),spanning(ids,0)
    corners = ((ids[1:,:-1]>0)&(ids[:-1,1:]>0)&(ids[1:,:-1]!=ids[:-1,1:])).sum()
    corners += ((ids[:-1,:-1]>0)&(ids[1:,1:]>0)&(ids[:-1,:-1]!=ids[1:,1:])).sum()
    return {'solid_components_4':int(n),'solid_components_8':int(n8),'x_spanning_components':x,
            'y_spanning_components':y,'corner_only_contacts_between_components':int(corners),
            'boundary_solid_pixel_counts':dict(zip(('bottom','top','left','right'),
                (int(solid[-1].sum()),int(solid[0].sum()),int(solid[:,0].sum()),int(solid[:,-1].sum())))),
            'jointly_admissible':bool(n==1 and len(x)==len(y)==1 and not corners)}


def finite_correlation(mask, lag, axis):
    a=mask.T if axis=='y' else mask
    if not 0 <= lag < a.shape[1]:
        return None
    return float(np.mean(a[:,:-lag]&a[:,lag:])) if lag else float(a.mean())


def texture(mask):
    return {'S2_x':[finite_correlation(mask,i,'x') for i in (1,4,8,16)],
            'S2_y':[finite_correlation(mask,i,'y') for i in (1,4,8,16)],
            'window_32px_fraction_sd':float(mask.reshape(8,32,8,32).mean(axis=(1,3)).std()),
            'strip_peak_x':float(mask.reshape(256,16,16).mean(axis=(0,2)).max()),
            'strip_peak_y':float(mask.reshape(16,16,256).mean(axis=(1,2)).max())}


def describe(labels):
    if not isinstance(labels,np.ndarray) or labels.shape!=(256,256) or labels.dtype!=np.uint8 or not np.isin(labels,[0,1,2]).all():
        raise ValueError('Expected F1 256 by 256 uint8 native labels')
    fiber,void=labels==1,labels==2
    rows,cols=((labels[:,1:],labels[:,:-1]),(labels[1:],labels[:-1]))
    interface={}
    for a,b in ((0,1),(0,2),(1,2)):
        interface[f'{a}_{b}']=sum(int(np.count_nonzero(((left==a)&(right==b)) | ((left==b)&(right==a)))) for left,right in (rows,cols))
    gap=ndi.distance_transform_edt(~void)[fiber] if void.any() and fiber.any() else []
    vr=regions(void)
    vlabels=ndi.label(void,CROSS)[0]
    result={'shape':list(labels.shape),'phase_counts':{str(k):int((labels==k).sum()) for k in range(3)},
            'fiber':regions(fiber)|texture(fiber),
            'void':vr|texture(void)|{'spans_x':bool(spanning(vlabels,1)), 'spans_y':bool(spanning(vlabels,0))},
            'interfaces':interface,
            'fiber_void':{'fiber_pixels_within_2px_of_void_fraction':float(np.mean(gap<=2)) if len(gap) else None,
                          'fiber_to_void_distance_median_px':float(np.median(gap)) if len(gap) else None},
            'topology':topology(~void),'physical_um_per_pixel':None}
    return result


def load_generator(path=GENERATOR):
    spec=importlib.util.spec_from_file_location('f1_parametric_registered',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stable_candidates():
    common={'fiber_size_spread':1.,'fiber_organization':'parent','void_dispersion':1.,'fiber_void_association':0.}
    edits=[{}, {'fiber_size_spread':.75}, {'fiber_size_spread':1.30}, {'fiber_organization':'dispersed'},
        {'fiber_organization':'clustered'}, {'void_dispersion':.68}, {'void_dispersion':1.44},
        {'fiber_void_association':-.75}, {'fiber_void_association':.75},
        {'fiber_organization':'horizontal'}, {'fiber_organization':'vertical'},
        {'fiber_organization':'horizontal','fiber_void_association':.75},
        {'fiber_organization':'vertical','fiber_void_association':-.75},
        {'fiber_organization':'dispersed','void_dispersion':1.44},
        {'fiber_size_spread':1.30,'fiber_organization':'clustered'},
        {'fiber_size_spread':.75,'void_dispersion':.68}]
    return {f'F{i:02d}':common|params for i,params in enumerate(edits)}


def historical():
    if HISTORY.exists():
        return read(HISTORY)
    results={}
    for trial, rev in HISTORICAL:
        d=MICRO/'llm_trials'/trial
        receipt=read(d/f'RECEIPT_r{rev}.json')
        src=d/f'generator_r{rev}.py'
        if not receipt['ordinary_ChatGPT'] or receipt['Work_or_Codex'] or sha(src)!=receipt['code_sha256']:
            raise ValueError(f'Archived generator provenance failed: {trial} r{rev}')
        gen=f'{trial}_r{rev}'
        rows=[]
        for p in sorted((d/f'evaluation_r{rev}_held').glob('seed_*.npy')):
            a=np.load(p,allow_pickle=False)
            data=read(p.with_suffix('.json'))
            if hashlib.sha256(a.tobytes()).hexdigest()!=data['array_sha256'] or data['source_sha256']!=sha(src):
                raise ValueError(f'Archived F1 output identity changed: {p}')
            rows.append({'path':p.relative_to(REPO).as_posix(),'array_sha256':sha(p),'descriptors':describe(a)})
        if not rows:
            raise ValueError(f'Archived F1 evaluations missing: {gen}')
        results[gen]={'path':src.relative_to(REPO).as_posix(),'source_sha256':sha(src),
                      'receipt_sha256':sha(d/f'RECEIPT_r{rev}.json'),'arrays':rows,
                      'joint_topology_passes':sum(v['descriptors']['topology']['jointly_admissible'] for v in rows)}
    write(HISTORY,results)
    ref=describe(np.load(REFERENCE/'evaluation_only_labels.npy',allow_pickle=False))
    write(REFERENCE_METRICS,ref)
    return results


def prepare():
    if GENERATOR_LOCK.exists() or CANDIDATES.exists():
        raise FileExistsError('F1 generator already registered')
    trials=historical()
    key=f'{PARENT[0]}_r{PARENT[1]}'
    selected=trials[key]
    parent=REPO/selected['path']
    labels=read(SOURCE)['phase_counts']
    src=parent.read_text(encoding='utf-8')
    substitutions=[
        ('import numpy as np','''"""Researcher adaptation of the authenticated F1_C_02/r1 response."""
import numpy as np'''),
        ('TARGET_AREA = 29668',f'TARGET_AREA = {labels["1"]}'),
        ('TARGET_VOID = 1283',f'TARGET_VOID = {labels["2"]}'),
        ('def _make_voids(rng):','def _make_voids(rng, dispersion):'),
        ('scale * 0.45, 2','scale * 0.45 * dispersion, 2'),
        ('    threshold = np.partition(core.ravel(), -TARGET_VOID)[-TARGET_VOID]\n    return field >= threshold',
         '''    # Stable ranking gives exact void counts in the physical crop.
    order = np.argsort(-core.ravel(), kind="stable")[:TARGET_VOID]
    available = core.ravel()[order[-1]]
    mask = field > available
    ranked = np.zeros((SIZE, SIZE), dtype=bool)
    ranked.flat[order] = True
    mask[PAD:PAD + SIZE, PAD:PAD + SIZE] = ranked
    return mask'''),
        ('def _pack_fibers(rng, void, radius_mean, contact_rate):',
         'def _pack_fibers(rng, void, radius_mean, contact_rate, parameters):'),
        ('    density = ndi.gaussian_filter(rng.normal(size=(N, N)), 12)\n    density = np.exp(0.33 * density / (density.std() + 1e-12))',
         '''    scale, sigma = ORGANIZATION[parameters["fiber_organization"]]
    field = ndi.gaussian_filter(rng.normal(size=(N, N)), sigma)
    near_void = np.exp(-ndi.distance_transform_edt(~void) / 4.0)
    density = np.exp(scale * field / (field.std() + 1e-12)
                     + parameters["fiber_void_association"] * near_void)'''),
        ('rng.normal(radius_mean, 0.43,', 'rng.normal(radius_mean, 0.43 * parameters["fiber_size_spread"],'),
        ('    rng = np.random.default_rng(seed)\n    void = _make_voids(rng)',
         '''    options = DEFAULTS | parameters
    if options.keys() != DEFAULTS.keys() or options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown F1 parameter or organization")
    for name, (minimum, maximum) in NUMERIC_BOUNDS.items():
        value = options[name]
        if type(value) not in (int, float) or not minimum <= value <= maximum:
            raise ValueError(f"F1 parameter outside registered bounds: {name}")
    rng = np.random.default_rng(seed)
    for _ in range(MAX_VOID_FIELDS):
        void = _make_voids(rng, options["void_dispersion"])
        if _void_is_admissible(void[PAD:PAD + SIZE, PAD:PAD + SIZE]):
            break
    else:
        raise RuntimeError("F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED")'''),
        ('for k in range(12):','for k in range(MAX_CANDIDATES):'),
        ('        else:\n            count, mean, std, _ = best_metrics',
         '        elif best_metrics is None:\n            radius, contact = 3.45, 0.20\n        else:\n            count, mean, std, _ = best_metrics'),
        ('        fiber = _pack_fibers(rng, void, radius, contact)\n        metrics = _measure(fiber)',
         '''        fiber = _pack_fibers(rng, void, radius, contact, options)
        metrics = _measure(fiber)
        if metrics[3] != TARGET_AREA:
            continue'''),
        ('    result = best.astype(np.uint8)',
         '''    if best is None:
        raise RuntimeError("F1_BOUNDED_PACKING_EXHAUSTED")
    result = best.astype(np.uint8)'''),
    ]
    for old,new in substitutions:
        if src.count(old)!=1:
            raise ValueError(f'Unexpected parent extent: {old}')
        src=src.replace(old,new)
    constants='''IDENTITY = "F1_PARAMETRIC_FROZEN_V077"
MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
DEFAULTS = {"fiber_size_spread": 1.0, "fiber_organization": "parent",
            "void_dispersion": 1.0, "fiber_void_association": 0.0}
NUMERIC_BOUNDS = {"fiber_size_spread": (0.75, 1.30), "void_dispersion": (0.68, 1.44),
                  "fiber_void_association": (-0.75, 0.75)}
ORGANIZATION = {"parent": (0.33, (12, 12)), "dispersed": (0.14, (12, 12)),
                "clustered": (0.52, (12, 12)), "horizontal": (0.45, (8, 18)),
                "vertical": (0.45, (18, 8))}


def _void_is_admissible(void):
    # Reject the entire candidate before packing fibers. No phase is patched.
    if ndi.label(~void)[1] != 1:
        return False
    ids, count = ndi.label(void)
    areas = np.bincount(ids.ravel())[1:]
    if count < 2 or areas.max() > 0.80 * TARGET_VOID:
        return False
    if areas[areas < 3].sum() > 0.012 * TARGET_VOID:
        return False
    return all(max(r.stop - r.start for r in extent) <= 64
               for extent in ndi.find_objects(ids))
'''
    src=src.replace('SIZE = 256',constants+'\nSIZE = 256',1)
    compile(src,str(GENERATOR),'exec')
    GENERATOR.parent.mkdir(parents=True,exist_ok=True)
    GENERATOR.write_text(src,encoding='utf-8',newline='\n')
    write(GENERATOR_LOCK,{'locked_utc':now(),'sha256':sha(GENERATOR),'original_record':selected['path'],
          'original_sha256':selected['source_sha256'],'author':'researcher adaptation of authentic historical code',
          'basis':'Among the shortlisted archives, C_02 r1 has the smallest held-out composition error and already packs disks to bounded exact phase areas. The baseline structure is based on circular sections and nonperiodic zones. Mechanics were not used in selecting the parent.',
          'max_candidate_packings':12,'max_proposals_per_packing':22000,'max_void_field_candidates':24,'runtime_limit_seconds':90,'native_target_counts':labels,
          'modified_regions':['controlled radius spread','control of fiber-center spatial density','void lobe spacing','fiber-center preference near voids','stable exact void ranking','strict exact generated area']})
    write(CANDIDATES,{'registered_utc':now(),'parameters':stable_candidates(),'geometry_seeds':CALIBRATION_SEEDS,
          'admission':'All 12 seeds must pass the frozen geometry and topology policies with 12 distinct fields. No mechanics.',
          'shared_seeds_meaning':'Common seed IDs are a stochastic comparison convention. Changes to proposal acceptance and early stop can change realized particle coordinates.'})


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('prepare','history'))
    mode=cli.parse_args().stage
    if mode=='prepare':
        prepare()
    else:
        historical()
