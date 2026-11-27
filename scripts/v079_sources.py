"""Register a metadata-only confirmation draw and open it after the method freeze."""
import argparse
import csv
from io import BytesIO
from pathlib import Path
import random
from zipfile import ZipFile

from scripts.v078_cohort import COHORT, PLAN, archive_positions, overlap, qualified_array
from scripts.v078_sources import F1_ARCHIVE, INVENTORY, now, read, sha, write
from scripts.v079_protocol import RUN

ROOT = RUN / 'confirmation_cohort'
DRAW = ROOT / 'SOURCE_DRAW_FROZEN.json'
METHODS = RUN / 'frozen_methods/ALL_V079_RECONSTRUCTION_METHODS_FROZEN.json'
MANIFEST = ROOT / 'CONFIRMATION_MANIFEST.json'
DRAW_SEED = 79031


def draw_unused(rows, studied, seed):
    groups = {row['archive_filename_group'] for row in studied.values()}
    used_hashes = {row['dihedral_image_sha256'] for row in studied.values()}
    pool = sorted((row for row in rows if row['archive_filename_group'] not in groups
                   and row['dihedral_image_sha256'] not in used_hashes
                   and row['augmentation'] is None and not row['exclusion_reasons']),
                  key=lambda row: row['image_member'])
    random.Random(seed).shuffle(pool)
    selected = []
    for row in pool:
        if any(row['dihedral_image_sha256'] == other['dihedral_image_sha256'] or
               (row['archive_filename_group'] == other['archive_filename_group'] and
                overlap(archive_positions(row), archive_positions(other))) for other in selected):
            continue
        selected.append(row)
        if len(selected) == 2:
            break
    return selected


def register():
    audit = read(INVENTORY / 'AUTHENTICATED_ARCHIVES.json')
    plan = read(PLAN)
    known = read(COHORT)['sampled_fields']
    pool = set().union(*map(set, plan['F1_eligible_by_scan_group'].values()))
    inventory = INVENTORY / 'F1_ORIGINAL_PAIRS.json'
    if sha(inventory) != plan['original_pair_inventory_sha256']:
        raise ValueError('Unsealed source inventory')
    rows = [row for row in read(inventory) if row['image_member'] in pool]
    selected = draw_unused(rows, known, DRAW_SEED)
    keys = ('archive_filename_group', 'original_tile_id', 'image_member', 'mask_member', 'image_sha256',
            'mask_sha256', 'physical_specimen_id', 'section_id', 'original_acquisition_id', 'physical_um_per_pixel')
    write(DRAW, {
        'registered_utc': now(), 'source_archive_sha256': audit['F1']['sha256'], 'inventory_sha256': sha(inventory),
        'seed': DRAW_SEED, 'rule': 'Deterministic shuffled draw of two nonoverlapping native tiles from unused archive groups.',
        'scope': 'Case B prospective archive-field confirmation. All fields in a shared scan group count as one group.',
        'specimen_status': 'HOLD_AUTHENTICATED_REFERENCE_DATA_UNAVAILABLE',
        'P3_status': audit['P3']['disposition'], 'morphology_and_mechanics_opened': False,
        'fields': {f'F1_CONF_{idx:02d}': {key: row[key] for key in keys} for idx, row in enumerate(selected, 1)},
    })
    destination = RUN / 'source_provenance/FIELD_INVENTORY.csv'
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['field', 'dataset', 'specimen', 'section', 'scan_group', 'original_acquisition',
                         'archive_image', 'annotation', 'independence', 'availability'])
        for use, fields in [('DISCOVERY', known), ('PROSPECTIVE_SCAN_GROUP', read(DRAW)['fields'])]:
            for field, row in fields.items():
                writer.writerow([field, audit['F1']['doi'], row['physical_specimen_id'], row['section_id'],
                                 row['archive_filename_group'], row['original_acquisition_id'],
                                 row['image_member'], row['mask_member'], use, 'NATIVE_PAIRED_ARCHIVE'])
        writer.writerow(['P3_external', audit['P3']['doi'], '', '', '', '', '', '', '',
                         audit['P3']['disposition']])


def open_fields(downloads):
    if MANIFEST.exists():
        raise FileExistsError(MANIFEST)
    state = read(METHODS)
    if state['confirmation_source_draw_sha256'] != sha(DRAW):
        raise ValueError('Confirmation source draw differs from method freeze')
    archive = downloads / F1_ARCHIVE
    plan = read(DRAW)
    inventory = INVENTORY / 'F1_ORIGINAL_PAIRS.json'
    if sha(archive) != plan['source_archive_sha256'] or sha(inventory) != plan['inventory_sha256']:
        raise ValueError('Confirmation source changed after registration')
    members = {row['image_member']: row for row in read(inventory)}
    fields = {}
    with ZipFile(archive) as file, ZipFile(BytesIO(file.read('Data sets.zip'))) as source:
        for field, identity in plan['fields'].items():
            row = members[identity['image_member']]
            assert all(row[key] == expected for key, expected in identity.items())
            fields[field] = row | qualified_array(source, row, ROOT / field) | {
                'archival_xyxy_end_exclusive': archive_positions(row), 'license': 'CC0 1.0',
                'doi': '10.4121/bf11171a-1f57-4a8a-9768-757850d13665',
                'independence_class': 'UNUSED_ARCHIVE_FIELD_SPECIMEN_UNKNOWN',
                'physical_specimen_id': None, 'section_id': None,
            }
    write(MANIFEST, {'opened_utc': now(), 'method_freeze_sha256': sha(METHODS), 'fields': fields})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['register', 'open'])
    parser.add_argument('--downloads', type=Path, default=Path.home() / 'Downloads')
    args = parser.parse_args()
    if args.stage == 'register':
        register()
    else:
        open_fields(args.downloads)
