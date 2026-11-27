"""Authenticate microscopy archives and inventory source relationships before sampling."""
import argparse
from collections import Counter, defaultdict
import hashlib
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile

import numpy as np
from PIL import Image

from scripts.v070_protocol import REPO, read, sha, write
from scripts.v075_protocol import now
from scripts.v077_field_audit import F1 as HIST_F1, P3 as HIST_P3


RUN = REPO / 'experiments/pipeline_v0.7.8/run_001'
DOC = REPO / 'docs/pipeline_v0.7.8'
INVENTORY = RUN / 'source_dataset_inventory'
F1_URL = 'https://research.utwente.nl/en/datasets/annotated-images-of-microscopy-images-from-carbon-fibre-composite-2/'
P3_URL = 'https://zenodo.org/records/17315241'
SAFDAR_PAPER = 'https://juser.fz-juelich.de/record/1047296/files/1-s2.0-S1044580325009349-main.pdf'
SAFDAR_CODE = 'https://github.com/Mutahar-Safdar/SEM_Segmentation_ViTs'
F1_ARCHIVE = 'Annotated images of microscopy images from carbon fibre composites_1_all.zip'
F1_GROUP = re.compile(r'(?P<parent>.+)_cut_(?P<row>\d+)_(?P<column>\d+)$')
P3_FILE = re.compile(r'(sem\d+)_x(\d+)_y(\d+)_(.+)$')
P3_ARCHIVES = {
    'AugmentedImages.zip': '34a1aae8215d2f04ad6334824aae64c2',
    'AugmentedMasks.zip': '1d4f32dc996cdc00009c4e8c8d88592e',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pixels(data):
    with Image.open(BytesIO(data)) as image:
        return np.array(image)


def array_sha(array):
    header = f'{array.shape}:{array.dtype}:'.encode('ascii')
    return digest(header + array.tobytes())


def dihedral_sha(array):
    rotated = [np.rot90(array, k) for k in range(4)]
    return min(array_sha(variant) for image in rotated for variant in (image, image[:, ::-1]))


def phase_counts(labels):
    values, counts = np.unique(labels, return_counts=True)
    return {str(int(value)): int(count) for value, count in zip(values, counts)}


def source_files(archive, root, role):
    records = {}
    for name in archive.namelist():
        path = PurePosixPath(name)
        if not name.startswith(root) or path.parent.name.lower() not in role:
            continue
        if path.suffix.lower() not in ('.tif', '.tiff', '.png', '.bmp', '.jpg', '.jpeg'):
            continue
        if path.stem in records:
            raise ValueError(f'Ambiguous paired member {name}')
        records[path.stem] = name
    return records


def duplicate_status(rows, field):
    by_hash = defaultdict(list)
    for row in rows:
        by_hash[row[field]].append(row['image_member'])
    return [names for names in by_hash.values() if len(names) > 1]


def verify_historical(archive, name, expected):
    if digest(archive.read(name)) != expected:
        raise ValueError(f'Historical archive member does not match locked identity: {name}')


def coordinate_evidence(group_arrays):
    """Corroborate the plausible column-offset reading via unmodified RGB edge continuity."""
    rows = []
    for prefix, tiles in sorted(group_arrays.items()):
        adjacent = []
        orthogonal = []
        separated = []
        for (y, x), image in sorted(tiles.items()):
            nxt = tiles.get((y, x + 256))
            farther = tiles.get((y, x + 2048))
            if nxt is not None:
                adjacent.append(np.mean(np.abs(image[:, -1] - nxt[:, 0])))
                orthogonal.append(np.mean(np.abs(image[-1, :] - nxt[0, :])))
            if farther is not None:
                separated.append(np.mean(np.abs(image[:, -1] - farther[:, 0])))
        rows.append({
            'archive_filename_group': prefix, 'tile_count': len(tiles), 'adjacent_pair_count': len(adjacent),
            'median_horizontal_seam_mean_abs_difference': float(np.median(adjacent)) if adjacent else None,
            'median_perpendicular_seam_mean_abs_difference': float(np.median(orthogonal)) if orthogonal else None,
            'median_nonadjacent_horizontal_control': float(np.median(separated)) if separated else None,
            'evidence_scope': 'Pixel continuity supports column offsets within filename groups. Physical specimen and section identities remain unknown.',
        })
    return rows


def audit_f1(downloads):
    path = downloads / F1_ARCHIVE
    historic = read(HIST_F1)
    archive_sha = sha(path)
    prior_record = read(HIST_F1.parents[2] / 'sources/SOURCE_ARCHIVES.json')
    expected = [row['SHA256'] for row in prior_record['local_archives']
                if Path(row['path']).name == F1_ARCHIVE]
    if expected != [archive_sha]:
        raise ValueError('F1 archive does not match the recorded historical download')
    records = []
    groups = defaultdict(dict)
    collection = {}
    with ZipFile(path) as outer, ZipFile(BytesIO(outer.read('Data sets.zip'))) as source:
        readme = outer.read('READ ME.txt')
        for role in ('image', 'mask'):
            verify_historical(source, historic[f'source_{role}_member'], historic[f'{role}_member_sha256'])
        for dataset in ('Data set I', 'Data set II', 'Data set III', 'Test data set'):
            prefix = f'{dataset}/'
            original = prefix if dataset == 'Test data set' else prefix + 'Original data set/'
            images = source_files(source, original, {'image', 'images'})
            masks = source_files(source, original, {'mask', 'masks'})
            collection[dataset] = {
                'paired_originals': len(images.keys() & masks.keys()),
                'unpaired_images': sorted(images.keys() - masks.keys()),
                'unpaired_masks': sorted(masks.keys() - images.keys()),
                'excluded_augmented_members': sum(
                    n.startswith(prefix) and '/Augmented data set/' in n and not n.endswith('/')
                    for n in source.namelist()
                ),
            }
            for name in sorted(images.keys() & masks.keys()):
                image_bytes, mask_bytes = (source.read(member) for member in (images[name], masks[name]))
                image, labels = pixels(image_bytes), pixels(mask_bytes)
                counts = phase_counts(labels)
                match = F1_GROUP.fullmatch(name)
                group = match['parent'] if match else None
                y, x = (int(match['row']), int(match['column'])) if match else (None, None)
                if dataset == 'Data set I' and image.shape == (256, 256, 3) and match:
                    groups[group][y, x] = image.astype(np.int16)
                historic_tile = images[name] == historic['source_image_member']
                reasons = []
                if dataset != 'Data set I':
                    reasons.append('OTHER_SOURCE_POOL_WITH_REUSED_OR_MIXED_MATERIAL_RECORDS')
                if historic_tile:
                    reasons.append('HISTORICAL_F1')
                if not match:
                    reasons.append('CROP_COORDINATES_UNVERIFIED')
                known_labels = (labels.dtype == np.uint8 and labels.shape == (256, 256)
                                and counts.keys() <= {'0', '1', '2'} and {'0', '1'} <= counts.keys())
                if image.shape[:2] != (256, 256) or not known_labels:
                    reasons.append('NATIVE_CATEGORICAL_PAIR_CONTRACT_FAILED')
                records.append({
                    'dataset': dataset, 'original_tile_id': name,
                    'material': 'C/PEEK' if dataset == 'Data set I' else None,
                    'physical_specimen_id': None, 'section_id': None, 'original_acquisition_id': None,
                    'archive_filename_group': group,
                    'filename_array_yx': [y, x] if match else None,
                    'image_member': images[name], 'mask_member': masks[name],
                    'image_sha256': digest(image_bytes), 'mask_sha256': digest(mask_bytes),
                    'image_array_sha256': array_sha(image), 'mask_array_sha256': array_sha(labels),
                    'dihedral_image_sha256': dihedral_sha(image),
                    'image_shape': list(image.shape), 'mask_shape': list(labels.shape),
                    'native_phase_counts': counts, 'physical_um_per_pixel': None,
                    'augmentation': None, 'exclusion_reasons': reasons,
                })
    summary = {
        'title': 'Annotated images of microscopy images from carbon fibre composites',
        'author': 'Merit Fernhout', 'dataset_version': 1, 'doi': '10.4121/bf11171a-1f57-4a8a-9768-757850d13665',
        'dataset_record': F1_URL, 'license': 'CC0 1.0', 'archive': path.name, 'sha256': archive_sha,
        'whole_archive_matches_previous_v070_receipt': True,
        'per_member_scope': 'All unaugmented public archive tiles paired by stem; only documented Data set I C/PEEK considered for admission',
        'publisher_doi_record': 'https://api.datacite.org/dois/10.4121/bf11171a-1f57-4a8a-9768-757850d13665',
        'README_sha256': digest(readme), 'historical_original_and_mask_verified': True,
        'dataset_sets': collection, 'original_pair_count': len(records),
        'native_annotation': '0 matrix, 1 circular approximations to transverse fiber boundaries, 2 thresholded void',
        'physical_pixel_scale_verified': False, 'physical_specimen_identifiers_verified': False,
        'associated_publication': None,
        'publication_note': 'The bundled README mentions a future thesis. No linked, authenticated specimen map was located.',
        'eligible_scope_candidate': 'Native C/PEEK tiles from Data set I with scan-group and coordinate evidence.',
        'coordinate_evidence': coordinate_evidence(groups),
        'exact_duplicate_groups': duplicate_status(records, 'image_array_sha256'),
        'dihedral_equivalent_groups': duplicate_status(records, 'dihedral_image_sha256'),
    }
    return summary, records, readme


def audit_p3(downloads):
    image_name, mask_name = P3_ARCHIVES
    archive_files = [downloads / name for name in P3_ARCHIVES]
    archive_info = {}
    for path in archive_files:
        with path.open('rb') as stream:
            md5 = hashlib.file_digest(stream, 'md5').hexdigest()
        if md5 != P3_ARCHIVES[path.name]:
            raise ValueError(f'Published Zenodo transport checksum mismatch: {path.name}')
        archive_info[path.name] = {'sha256': sha(path), 'published_md5_verified': md5}
    historic = read(HIST_P3)
    rows = []
    with ZipFile(downloads / image_name) as images, ZipFile(downloads / mask_name) as masks:
        verify_historical(images, historic['image_member'], historic['image_member_sha256'])
        verify_historical(masks, historic['mask_member'], historic['mask_member_sha256'])
        parts = [{PurePosixPath(member).stem: member for member in archive.namelist()
                  if member.lower().endswith('.bmp')} for archive in (images, masks)]
        if parts[0].keys() != parts[1].keys():
            raise ValueError('Public P3 image and mask members are not paired')
        for name in sorted(parts[0]):
            match = P3_FILE.fullmatch(name)
            if not match:
                raise ValueError(f'Unclassified public P3 member: {name}')
            scan, x, y, variant = match.groups()
            image_bytes = images.read(parts[0][name])
            mask_bytes = masks.read(parts[1][name])
            image, labels = pixels(image_bytes), pixels(mask_bytes)
            rows.append({
                'image_member': parts[0][name], 'mask_member': parts[1][name],
                'image_sha256': digest(image_bytes), 'mask_sha256': digest(mask_bytes),
                'image_array_sha256': array_sha(image), 'mask_array_sha256': array_sha(labels),
                'dihedral_image_sha256': dihedral_sha(image), 'family': 'P3 Ni-WC',
                'physical_specimen_id': None, 'section_id': None, 'scan_group_from_filename': scan,
                'source_crop_stem': f'{scan}_x{x}_y{y}', 'full_crop_origin_xy': [int(x), int(y)],
                'image_shape': list(image.shape), 'mask_shape': list(labels.shape),
                'augmentation': variant, 'native_phase_counts': phase_counts(labels),
                'physical_um_per_pixel': None, 'exclusion_reasons': ['AUGMENTED_ARCHIVE_MEMBER'],
            })
    return {
        'title': 'Scanning Electron Microscopy (SEM) Dataset of Additively Manufactured Ni-WC Metal Matrix Composites for Semantic Segmentation',
        'author': 'Mutahar Safdar', 'version': 'Version 1 including published files', 'doi': '10.5281/zenodo.17315241',
        'dataset_record': P3_URL, 'license': 'CC BY 4.0', 'attribution_and_modification_disclosure_required': True,
        'paper': {'doi': '10.1016/j.matchar.2025.115645', 'url': SAFDAR_PAPER, 'author_code': SAFDAR_CODE},
        'archive_files': archive_info, 'pairs': len(rows),
        'original_crops_in_download': 0,
        'variant_counts': dict(Counter(r['augmentation'] for r in rows)),
        'source_crop_stems': len({r['source_crop_stem'] for r in rows}),
        'scan_groups': sorted({r['scan_group_from_filename'] for r in rows}),
        'paper_source_relationship': 'Four 1280-by-960 SEM images at different magnifications, cut into 45 overlapping crops before augmentation.',
        'paper_reported_crop_overlap_fraction': 0.5,
        'historical_augmentation_and_mask_verified': True,
        'annotation': 'Author-supplied per-pixel Supervisely annotation. Paper documents named classes and manual brush procedure.',
        'native_ids': sorted({int(k) for row in rows for k in row['native_phase_counts']}),
        'raw_numeric_codebook': 'A direct native numeric phase legend was not found in the public archive, article or linked model notebooks.',
        'historic_decoding': {'1': 'matrix working interpretation', '5': 'provisionally reprecipitated carbides'},
        'primary_eligible_original_fields': 0,
        'disposition': 'HOLD_UNAUGMENTED_MATCHED_IMAGE_AND_ANNOTATION_UNAVAILABLE',
        'exact_duplicate_groups': duplicate_status(rows, 'image_array_sha256'),
        'dihedral_equivalent_groups': duplicate_status(rows, 'dihedral_image_sha256'),
    }, rows


def inventory(downloads):
    target = INVENTORY / 'AUTHENTICATED_ARCHIVES.json'
    if target.exists():
        raise FileExistsError('Source inventory already sealed')
    f1, f1_rows, readme = audit_f1(downloads)
    p3, p3_rows = audit_p3(downloads)
    write(INVENTORY / 'F1_ORIGINAL_PAIRS.json', f1_rows)
    write(INVENTORY / 'P3_AUGMENTED_PAIRS.json', p3_rows)
    (INVENTORY / 'FERNHOUT_ARCHIVE_README.txt').write_bytes(readme)
    write(target, {'recorded_utc': now(), 'F1': f1, 'P3': p3,
                   'pair_inventory_sha256': {name: sha(INVENTORY / name) for name in (
                       'F1_ORIGINAL_PAIRS.json', 'P3_AUGMENTED_PAIRS.json')}})
    print(f"F1 {len(f1_rows)} original field pairs; P3 {len(p3_rows)} augmented field pairs; P3 primary originals unavailable.", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--downloads', type=Path, default=Path.home() / 'Downloads')
    inventory(parser.parse_args().downloads)
