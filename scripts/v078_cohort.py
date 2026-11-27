"""Freeze and materialize the prospective native C/PEEK reference cohort."""
import argparse
from collections import defaultdict
from io import BytesIO
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from scripts.v077_geometry import topology
from scripts.v078_sources import (
    DOC, F1_ARCHIVE, F1_GROUP, HIST_F1, INVENTORY, REPO, RUN, array_sha, digest, now, pixels, read, sha, write,
)


SELECTION = RUN / 'field_selection'
PLAN = SELECTION / 'SELECTION_FROZEN.json'
COHORT = SELECTION / 'REFERENCE_COHORT_FROZEN.json'
STABLE_SEED = 78119
COUNT = 4


def overlap(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def archive_positions(row):
    y, x = row['filename_array_yx']
    return [x, y, x + 256, y + 256]


def register():
    if PLAN.exists():
        raise FileExistsError('Field-selection plan already frozen')
    if not (RUN / 'protocol/FOUNDATION.json').is_file():
        raise ValueError('Independent validation has not been registered')
    audit = INVENTORY / 'AUTHENTICATED_ARCHIVES.json'
    source = read(audit)
    f1_inventory = INVENTORY / 'F1_ORIGINAL_PAIRS.json'
    if sha(f1_inventory) != source['pair_inventory_sha256'][f1_inventory.name]:
        raise ValueError('Source inventory file differs from its seal')
    rows = [entry for entry in read(f1_inventory) if entry['dataset'] == 'Data set I']
    historical = read(HIST_F1)
    historical_group = F1_GROUP.fullmatch(Path(historical['source_image_member']).stem)['parent']
    historical_stem = historical_group.rsplit('_', 1)[0]
    duplicates = defaultdict(list)
    for row in rows:
        duplicates[row['dihedral_image_sha256']].append(row['image_member'])
    corroborated = {
        r['archive_filename_group'] for r in source['F1']['coordinate_evidence']
        if r['adjacent_pair_count'] > 0 and r['median_horizontal_seam_mean_abs_difference'] <
        min(r['median_perpendicular_seam_mean_abs_difference'], r['median_nonadjacent_horizontal_control'])
    }
    pool = defaultdict(list)
    excluded = {}
    for row in rows:
        reasons = row['exclusion_reasons'].copy()
        group = row['archive_filename_group']
        if group not in corroborated:
            reasons.append('NO_CORROBORATED_SCAN_COORDINATES')
        if group and group.rsplit('_', 1)[0] == historical_stem:
            reasons.append('HISTORICAL_OR_POSSIBLY_RELATED_LATERAL_SCAN')
        if len(duplicates[row['dihedral_image_sha256']]) > 1:
            reasons.append('UNRESOLVED_EXACT_OR_ROTATED_DUPLICATE_WITHIN_DATA_SET_I')
        if reasons:
            excluded[row['image_member']] = reasons
        else:
            pool[group].append(row['image_member'])
    if len(pool) < COUNT:
        raise ValueError('Insufficient distinct documented archive scan groups')
    write(PLAN, {
        'frozen_utc': now(), 'source_audit_sha256': sha(audit), 'original_pair_inventory_sha256': sha(f1_inventory),
        'P3_status': source['P3']['disposition'], 'P3_planned_fields': 0, 'F1_planned_fields': COUNT,
        'F1_eligible_total': sum(map(len, pool.values())), 'F1_eligible_by_scan_group': dict(sorted(pool.items())),
        'F1_excluded_Dataset_I': excluded, 'phase_fractions_used_in_sampling': False,
        'mechanical_outcomes_used_in_sampling': False, 'generator_outcomes_used_in_sampling': False,
        'independence_level': 'External native fields from distinct source filename scan groups, with specimen independence unresolved',
        'selection_seed': STABLE_SEED,
        'draw': 'NumPy PCG64 permutation of sorted group keys, first four groups. In draw order, draw one uniform integer index per sorted group list.',
        'overlap_policy': 'Native 256x256 field per selected group, with the entire historical filename stem excluded. Within-group rectangles use corroborated Y/X suffixes. Exact and dihedral image duplicates excluded within Dataset I.',
        'availability_rule': 'F1 proceeds as a one-family, four-field cohort. Hold P3 primary validation until original image and annotation are authenticated.',
    })


def sample_members(plan):
    pool = plan['F1_eligible_by_scan_group']
    rng = np.random.Generator(np.random.PCG64(plan['selection_seed']))
    chosen_groups = rng.permutation(sorted(pool))[:plan['F1_planned_fields']]
    return [sorted(pool[group])[rng.integers(len(pool[group]))] for group in chosen_groups]


def qualified_array(source, row, folder):
    image_bytes, annotation = (source.read(row[key]) for key in ('image_member', 'mask_member'))
    if digest(image_bytes) != row['image_sha256'] or digest(annotation) != row['mask_sha256']:
        raise ValueError(f"Changed archive member for {row['original_tile_id']}")
    image, labels = map(pixels, (image_bytes, annotation))
    if array_sha(image) != row['image_array_sha256'] or array_sha(labels) != row['mask_array_sha256']:
        raise ValueError('Decoded source pixels changed')
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'source_image.tif').write_bytes(image_bytes)
    (folder / 'source_annotation.png').write_bytes(annotation)
    file = folder / 'evaluation_only_labels.npy'
    np.save(file, labels, allow_pickle=False)
    for phase, color in ((1, (25, 184, 159)), (2, (214, 81, 59))):
        if phase == 1:
            overlay = image.copy()
        mask = labels == phase
        overlay[mask] = np.rint(.63 * image[mask] + .37 * np.asarray(color)).astype(np.uint8)
    Image.fromarray(overlay).save(folder / 'annotation_review.png')
    void = labels == 2
    void_components, _ = ndi.label(void)
    areas = np.bincount(void_components.ravel())[1:]
    solid = topology(~void)
    return {
        'categorical_array_sha256': sha(file), 'categorical_array_path': file.relative_to(REPO).as_posix(),
        'exact_phase_counts': {str(k): int((labels == k).sum()) for k in range(3)},
        'reference_mechanical_topology': solid, 'eligible_for_primary_mechanics': solid['jointly_admissible'],
        'review_overlay_is_evaluator_only': True, 'boundary_uncertainty': 'Circular approximate fiber outlines and intensity-thresholded voids',
        'void_pixels_in_components_under_three_pixels': int(areas[areas < 3].sum()),
        'native_contract': '256x256 uint8. Native matrix 0, transverse fiber sections 1, void 2. Zero-count void allowed.',
        'imaging': 'Digital microscopy of a transverse C/PEEK section at TPRC. Acquisition scale and specimen preparation unavailable.',
        'resampled': False, 'pixel_scale_um': None, 'scope': 'New external archive field, physical specimen and section unavailable',
        'display_annotation_in_native_arrays': False,
    }


def select(downloads):
    if COHORT.exists():
        raise FileExistsError('Reference cohort already frozen')
    plan = read(PLAN)
    audit = INVENTORY / 'AUTHENTICATED_ARCHIVES.json'
    path = INVENTORY / 'F1_ORIGINAL_PAIRS.json'
    if sha(audit) != plan['source_audit_sha256'] or sha(path) != plan['original_pair_inventory_sha256']:
        raise ValueError('Source audit or inventory changed after plan lock')
    pool = {row['image_member']: row for row in read(path) if row['dataset'] == 'Data set I'}
    chosen = [pool[name] for name in sample_members(plan)]
    for left, right in combinations(chosen, 2):
        if left['dihedral_image_sha256'] == right['dihedral_image_sha256'] or (
            left['archive_filename_group'] == right['archive_filename_group'] and
            overlap(archive_positions(left), archive_positions(right))
        ):
            raise ValueError('Selected crops are duplicate or overlapping')
    archive = downloads / F1_ARCHIVE
    source_info = read(audit)['F1']
    if sha(archive) != source_info['sha256']:
        raise ValueError('Selected field archive no longer authenticates')
    fields = {}
    with ZipFile(archive) as file, ZipFile(BytesIO(file.read('Data sets.zip'))) as source:
        for idx, row in enumerate(chosen, 1):
            ref = f'F1_EXT_{idx:02d}'
            folder = RUN / 'f1_external_references' / ref
            fields[ref] = row | qualified_array(source, row, folder) | {
                'ref': ref, 'family': 'F1', 'license': source_info['license'], 'doi': source_info['doi'],
                'source_dataset_version': source_info['dataset_version'], 'source_archive_sha256': source_info['sha256'],
                'archival_xyxy_end_exclusive': archive_positions(row),
                'local_crop_xyxy_end_exclusive': [0, 0, 256, 256],
                'independence_class': 'EXTERNAL_NATIVE_FIELD_DISTINCT_SCAN_GROUP_SPECIMEN_UNKNOWN',
            }
            write(folder / 'REFERENCE.json', fields[ref])
    write(COHORT, {
        'frozen_utc': now(), 'selection_plan_sha256': sha(PLAN),
        'sampled_fields': fields, 'P3_primary_status': plan['P3_status'],
        'remaining_eligible_fields': sorted(set().union(*map(set, plan['F1_eligible_by_scan_group'].values()))
                                            - {row['image_member'] for row in chosen}),
    })
    lines = [
        '# Prospective external reference cohort', '',
        f"The frozen plan drew four native C/PEEK fields using PCG64 from {plan['F1_eligible_total']} eligible Dataset I fields.",
        'Each field is from a different archive scan group. Physical specimen and section identities remain unresolved.',
        'Both members of the historical filename stem were excluded to avoid possible lateral-scan reuse.', '',
        '| Field | Archive tile | Matrix | Transverse fibers | Void | Native solid topology |',
        '| --- | --- | ---: | ---: | ---: | --- |',
    ]
    for row in fields.values():
        counts = row['exact_phase_counts']
        eligible = 'qualified by geometry' if row['eligible_for_primary_mechanics'] else 'ineligible by geometry'
        lines.append(f"| {row['ref']} | {row['original_tile_id']} | {counts['0']} | {counts['1']} | {counts['2']} | {eligible} |")
    lines.extend(('', 'The evaluator keeps the exact native labels. Review overlays are separate derived images.',
                  'The source images stay at native resolution. Micrometer units are unavailable.',
                  'P3 primary validation remains on hold for unaugmented matched source files.',
                  'See the [source data audit](V0_7_8_SOURCE_DATASET_AUDIT.md).'))
    (DOC / 'V0_7_8_EXTERNAL_REFERENCE_COHORT.md').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    print('F1 frozen references', {ref: row['exact_phase_counts'] for ref, row in fields.items()}, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('register', 'select'))
    parser.add_argument('--downloads', type=Path, default=Path.home() / 'Downloads')
    args = parser.parse_args()
    if args.action == 'register':
        register()
    else:
        select(args.downloads)
