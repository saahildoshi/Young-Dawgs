"""Register the F1 benchmark and authenticate the preserved P3 release."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import shutil
import zipfile

import numpy as np
import psutil
from PIL import Image

from metamaterial_eval.simulation.mesh_artifacts import artifact_root
from scripts.v070_protocol import REPO, read, sha, write
from scripts.v075_protocol import git, now
from scripts.v076_protocol import RUN as V076, V073, V074, V075

RUN = REPO / 'experiments/pipeline_v0.7.7/run_001'
DOC = REPO / 'docs/pipeline_v0.7.7'
BASE = artifact_root() / 'solver/v077/run_001'
MICRO = REPO / 'experiments/pipeline_v0.7.0/run_002_real_microscopy'
REFERENCE = MICRO / 'references/F1'
START = 'b13a6ecb3c33e34045e14936778e1b3f1e25c2c6'
SEEDS = {'geometry': list(range(9000, 9012)), 'target': list(range(9100, 9103)),
         'development': list(range(9200, 9204)), 'heldout': list(range(9300, 9306))}
PHASES = {0: 'PEEK matrix proxy', 1: 'transverse carbon fiber-like inclusion', 2: 'explicit void'}
SOURCE = RUN / 'f1_reference/AUTHENTICATION.json'


def reference_identity():
    source = read(REFERENCE / 'INPUT_MANIFEST.json')
    prepared = REPO / Path(source['image_origin']).parent.parent
    prepare_path = prepared / 'INPUT_MANIFEST.json'
    recipe = read(prepare_path)
    candidate_path = REPO / recipe['source_manifest']
    candidate = read(candidate_path)
    if sha(candidate_path) != recipe['source_manifest_sha256']:
        raise ValueError('F1 source provenance record changed')
    upstream = candidate_path.parent
    original = upstream / 'source_image.tif'
    original_annotation = upstream / 'source_mask.png'
    image = REFERENCE / 'microscopy_input.png'
    mask = REFERENCE / 'evaluation_only_labels.npy'
    paths = [prepare_path, candidate_path, original, original_annotation, image, mask]
    for path, expected in zip(paths[2:], (candidate['image_member_sha256'], candidate['mask_member_sha256'],
                                            source['image_sha256'], source['mask_sha256'])):
        if sha(path) != expected:
            raise ValueError(f'F1 artifact changed: {path}')
    im1, im2 = (np.asarray(Image.open(path).convert('RGB')) for path in (original, image))
    labels = np.load(mask, allow_pickle=False)
    if not np.array_equal(im1, im2) or im1.shape != (256, 256, 3):
        raise ValueError('Prepared image does not match the unaugmented TIFF pixels')
    native = np.asarray(Image.open(original_annotation))
    if native.shape != labels.shape or not np.array_equal(native, labels):
        raise ValueError('Prepared labels differ from native categorical PNG')
    if labels.dtype != np.uint8 or labels.shape != (256,256) or set(np.unique(labels)) != set(PHASES):
        raise ValueError('Invalid F1 reference label contract')
    bins = {str(k): int((labels == k).sum()) for k in PHASES}
    archive = Path(candidate['source_image_archive'])
    upstream_status = 'Unavailable; committed original TIFF and mask authenticated'
    if archive.is_file():
        with zipfile.ZipFile(archive) as z:
            for k in ('image', 'mask'):
                member = z.read(candidate[f'source_{k}_member'])
                if hashlib.sha256(member).hexdigest() != candidate[f'{k}_member_sha256']:
                    raise ValueError('Original downloaded archive member changed')
        upstream_status = 'Original local archive members independently authenticated'
    write(SOURCE, {'verified_utc': now(), 'source_dataset_doi': candidate['source_dataset'],
          'license': 'CC0 1.0, dataset credit Merit Fernhout (2023), 4TU.ResearchData',
          'source_archive_status': upstream_status, 'source_member': candidate['source_image_member'],
          'crop_xyxy': candidate['crop_xyxy_end_exclusive'], 'shape': list(labels.shape), 'dtype': str(labels.dtype),
          'phase_counts': bins, 'phase_names': PHASES, 'original_orientation_preserved': True,
          'overlay_and_display_scale_not_in_data': not source['added_overlay_ruler_text'],
          'physical_um_per_pixel': None, 'approximate_annotation': recipe['annotation_method'],
          'selection_limit': candidate['selection_rationale'], 'not_representative_volume': True,
          'artifacts': {path.relative_to(REPO).as_posix(): sha(path) for path in paths}})
    return bins


def seed_inventory():
    seeds = set()
    names = git('ls-tree', '-r', '--name-only', '-z', START, 'experiments').decode().split('\0')
    for name in names:
        match = re.search(r'(?:^|[/_])seed[_-]?(\d+)(?:[/_.-]|$)', name, re.I)
        if match:
            seeds.add(int(match[1]))
        if Path(name).name in ('EVALUATOR_ONLY_SEEDS.json', 'SEED_REGISTRY.json'):
            for v in read(REPO/name).values():
                if isinstance(v, list):
                    seeds.update(x for x in v if type(x) is int)
    return seeds


def register(request):
    foundation = RUN/'protocol/FOUNDATION.json'
    if foundation.exists() or BASE.exists():
        raise FileExistsError('Prior v0.7.7 execution or registration exists')
    assert git('rev-parse','HEAD').decode().strip() == START
    old = read(V076/'summary/FINAL_PACKAGE_HASHES.json')['files']
    for name, digest in old.items():
        if sha(REPO/name) != digest:
            raise ValueError(f'Preserved v0.7.6 artifact changed: {name}')
    if set().union(*map(set,SEEDS.values())) & (seen := seed_inventory()):
        raise ValueError('Seed overlap with archived inventory')
    disk = shutil.disk_usage(artifact_root())
    mem = psutil.virtual_memory()
    prior = read(V076/'protocol/PROTOCOL.json')['resource_limits']
    GiB = 2**30
    budget = {'maximum_native_jobs': 720, 'native_campaign_seconds': 43200,
              'raw_storage_budget_bytes': 400*GiB, 'disk_reserve_bytes': 100*GiB,
              'solve_timeout_s': prior['solve_timeout_s'], 'readback_timeout_s': prior['readback_timeout_s']}
    if disk.free < budget['raw_storage_budget_bytes'] + budget['disk_reserve_bytes']:
        raise ValueError('Insufficient registered storage headroom')
    for folder in (RUN,DOC):
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'.gitattributes').write_text('* -text\n',encoding='utf-8',newline='\n')
    write(RUN/'audit/V076_AUTHENTICATION.json', {'commit':START,'files_verified':len(old),
          'prior_native_receipt_sha256':sha(V076/'audit/FINAL_INTEGRITY.json'),
          'primary':read(V076/'analysis/MEASURED_RESULTS.json')['primary']['overall'],
          'prior_literature_sha256':sha(REPO/'docs/pipeline_v0.7.6/V0_7_6_LITERATURE_AND_RESEARCH_GAP.md')})
    write(RUN/'protocol/EVALUATOR_ONLY_SEEDS.json', SEEDS)
    shutil.copyfile(request, RUN/'protocol/USER_REQUEST.txt')
    write(foundation, {'registered_utc':now(),'starting_head':START,'request_sha256':sha(request),
          'scope':'F1 finite transverse C/PEEK catalog, explicit void and separate X/Y loading',
          'research_questions':['cross-family numerical applicability','directional control at fixed composition',
          'nonredundant matrix stress control','measured feedback effect','task-dependent effect','conventional method comparison'],
          'seed_overlap':False,'historical_seed_count':len(seen),
          'preferred_pairs_per_task':6,'balanced_fallback_pairs_per_qualified_task':4,
          'decisions':5,'logical_queries':4,'primary_mesh':2,'strain':.005,'full_checkpoints':[.001,.002,.003,.004,.005],
          'stress_metric':'Matrix element-associated area-weighted Q95 von Mises / actual signed nominal stress magnitude',
          'H3_limit_distinct_realizations':2,'resource_limits':budget,
          'observed_at_registration':{'disk_free_bytes':disk.free,'available_RAM_bytes':mem.available},
          'planning_ceiling':{'primary_directional_source_solves':312,'largest_H2_elements_upper_bound':262144,
             'H3_elements_ceiling':1048576,'configured_root':str(BASE),'execution':'serial licensed SMP two cores with independent native reopen'},
          'scope_priority':'qualification, target calibration, entire common chosen development and selected held-out cohorts, balanced confirmation, then unselected catalog completion if capacity permits. Available balanced design is frozen before any model decisions.',
          'data_boundaries':'Separate target, development and heldout. No native runs until frozen geometry catalog. No LLM calls until verified direction, stress and target gates.',
          'literature_sha256':sha(DOC/'V0_7_7_LITERATURE_UPDATE.md')})
    print(f'Authenticated {len(old)} v0.7.6 package hashes and registered fresh partitions.',flush=True)


def check_raw():
    counts=Counter()
    rows=[]
    for study in (V073,V074,V075,V076):
        for path in sorted((study/'native_result_manifests').glob('*/NATIVE_ARTIFACTS.json')):
            for filename, record in read(path).items():
                source=Path(record['path'])
                if not source.is_file() and 'solver' in source.parts:
                    source=artifact_root().joinpath(*source.parts[source.parts.index('solver'):])
                actual=sha(source) if source.is_file() else None
                status='UNAVAILABLE' if actual is None else ('AUTHENTICATED' if actual==record['sha256'] else 'HASH_MISMATCH')
                counts[status]+=1
                rows.append({'manifest':path.relative_to(REPO).as_posix(),'filename':filename,'state':status,
                             'observed_sha256':actual,'expected_sha256':record['sha256']})
    write(RUN/'audit/HISTORICAL_RAW_AVAILABILITY.json',{'checked_utc':now(),'counts':dict(counts),'artifacts':rows})
    print(dict(counts),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('register','reference','audit-raw'))
    parser.add_argument('--request',type=Path)
    args=parser.parse_args()
    if args.operation=='register':
        if not args.request:
            parser.error('--request is required')
        register(args.request)
    elif args.operation=='reference':
        print(reference_identity())
    else:
        check_raw()
