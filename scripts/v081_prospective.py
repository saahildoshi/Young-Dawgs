"""Select porous original archive tiles using only frozen source-side criteria."""
import argparse
from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy import ndimage as ndi

from scripts.v077_geometry import topology
from scripts.v078_cohort import COHORT, PLAN as OLD_DRAW, archive_positions, qualified_array
from scripts.v078_sources import F1_ARCHIVE, INVENTORY, digest, pixels
from scripts.v078_structure import reference_labels, visible
from scripts.v079_hybrid import generate
from scripts.v081_controls import attempt, save
from scripts.v081_native import PLAN, RUN, slot
from scripts.v080_evidence import sha
from scripts.v080_recalculate import campaign, read, write

OUT = RUN/'prospective_porous_fields'


def select():
    archive=Path.home()/'Downloads'/F1_ARCHIVE
    reference=read(INVENTORY/'AUTHENTICATED_ARCHIVES.json')
    source=INVENTORY/'F1_ORIGINAL_PAIRS.json'
    assert sha(source)==read(OLD_DRAW)['original_pair_inventory_sha256']
    permitted=set().union(*map(set,read(OLD_DRAW)['F1_eligible_by_scan_group'].values()))
    old=read(COHORT)['sampled_fields'] | read(campaign(9)/'confirmation_cohort/CONFIRMATION_MANIFEST.json')['fields']
    groups={r['archive_filename_group'] for r in old.values()}
    images={r['dihedral_image_sha256'] for r in old.values()}
    rule=read(PLAN)['source_selection']
    choices={}
    exclusion=Counter()
    audited=[]
    if not archive.is_file():
        write(OUT/'FIELDS_FROZEN.json',{'status':'HOLD_ARCHIVE_UNAVAILABLE','fields':{},
            'registration_sha256':sha(PLAN)})
        return
    assert sha(archive)==reference['F1']['sha256']
    with ZipFile(archive) as outer, ZipFile(BytesIO(outer.read('Data sets.zip'))) as data:
        for row in sorted(read(source),key=lambda r:(r['archive_filename_group'] or '',r['image_member'])):
            group=row['archive_filename_group']
            if row['image_member'] not in permitted or group in groups or row['dihedral_image_sha256'] in images:
                exclusion['INELIGIBLE_OR_USED_GROUP']+=1
                continue
            count=int(row['native_phase_counts'].get('2',0))
            lo,hi=rule['void_count_inclusive']
            if count<lo or count>hi:
                exclusion['VOID_COUNT_OUTSIDE_REGISTERED_RANGE']+=1
                continue
            body=data.read(row['mask_member'])
            assert digest(body)==row['mask_sha256']
            labels=pixels(body)
            components=ndi.label(labels==2)[1]
            note={'group':group,'archive_member':row['image_member'],'void_pixels':count,'void_components':components}
            audited.append(note)
            if components<rule['minimum_components'] or not topology(labels!=2)['jointly_admissible']:
                note['status']='COMPONENT_COUNT_OR_SOLID_TOPOLOGY'
                exclusion[note['status']]+=1
                continue
            stratum='low' if count<=511 else 'high'
            note['status']='ELIGIBLE'
            note['stratum']=stratum
            if stratum in choices or any(x['archive_filename_group']==group for x in choices.values()):
                continue
            chosen_key=f'F1_POROUS_{stratum.upper()}'
            choices[stratum]=row | qualified_array(data,row,OUT/chosen_key) | {
                'field':chosen_key,'stratum':stratum,'void_component_count':components,
                'archive_bounds':archive_positions(row),'license':'CC0 1.0',
                'independence':'Previously unused original archive scan group; physical specimen unknown.'}
    write(OUT/'SOURCE_SCREEN.json',{'exclusions':dict(exclusion),'considered':audited,
        'known_study_groups':sorted(groups),'archive_sha256':sha(archive),'source_index_sha256':sha(source)})
    write(OUT/'FIELDS_FROZEN.json',{'registration_sha256':sha(PLAN),'source_screen_sha256':sha(OUT/'SOURCE_SCREEN.json'),
        'status':'ARCHIVE_FIELD_COHORT' if choices else 'HOLD_PROSPECTIVE_POROUS_REFERENCE_DATA_UNAVAILABLE',
        'fields':{r['field']:r for r in choices.values()}})
    print('Prospective source eligibility:', len(audited), 'fields selected:', sorted(choices),flush=True)


def realize():
    manifest=OUT/'FIELDS_FROZEN.json'
    data=read(manifest)
    assert data['registration_sha256']==sha(PLAN)
    protocol=read(PLAN)['prospective']
    if not data['fields']:
        print(data['status'])
        return
    obs=[]
    native=[]
    for field,row in data['fields'].items():
        ref=reference_labels(row)
        counts=row['exact_phase_counts']
        target=visible(ref)
        native.append(slot(field,'REF',0,row['categorical_array_path'],row['categorical_array_sha256'],True,0.,reference=True))
        for seed in protocol['geometry_seeds']:
            for arm in protocol['arms']:
                args={'phase_counts':counts,'fiber_size_spread':1.,'fiber_organization':'parent',
                      'fiber_void_association':0.,'void_dispersion':1.}
                if arm=='RANKED_VOID':
                    args['mechanisms']={'ranked_void':True,'target':target}
                labels,error=attempt(lambda:generate(seed,args))
                outcome=save('prospective_porous_fields',field,arm,seed,labels,ref,error)
                obs.append(outcome)
                if seed==protocol['native_seed']:
                    native.append(outcome)
    ids={'registration_sha256':sha(PLAN),'source_sha256':sha(Path(__file__)),'manifest_sha256':sha(manifest)}
    write(OUT/'GEOMETRY.json',ids|{'observations':obs})
    write(OUT/'NATIVE_COHORT.json',ids|{'observations':native})
    print('Prospective realizations eligible:',sum(r['eligible'] for r in obs), '/',len(obs),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('select','realize'))
    (select if parser.parse_args().stage=='select' else realize)()
