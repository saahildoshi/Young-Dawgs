"""Inventory supplied source archives without admitting additional trial fields."""
import hashlib
from pathlib import Path
import re
from zipfile import ZipFile

from scripts.v070_protocol import read,sha,write
from scripts.v077_protocol import REPO,RUN,SOURCE,now

SOURCE_TREE=REPO/'experiments/pipeline_v0.7.0'
F1=SOURCE_TREE/'reference_correction_001/candidates/F1_CPEEK_transverse_with_void/CANDIDATE.json'
P3=SOURCE_TREE/'reference_preparation_002/particle/P3_NiWC_dispersed_reprecipitates/CANDIDATE.json'
DEST=RUN/'audit/INDEPENDENT_SOURCE_FIELDS.json'


def inventory_f1():
    reference=read(F1)
    archive=Path(reference['source_image_archive'])
    if not archive.is_file():
        return {'archive':'UNAVAILABLE','source_sha256':sha(F1)}
    records={}
    with ZipFile(archive) as source:
        entries=source.namelist()
    for dataset in ('Data set I','Data set II','Data set III','Test data set'):
        files=[p for p in entries if p.lower().startswith(dataset.lower()+'/') and 'augment' not in p.lower()]
        ims={Path(p).stem for p in files if re.search(r'/images?/.*\.(tiff?|png|bmp|jpe?g)$',p,re.I)}
        labs={Path(p).stem for p in files if re.search(r'/masks?/.*\.(tiff?|png|bmp|jpe?g)$',p,re.I)}
        groups={s.split('_cut_')[0] for s in ims if '_cut_' in s}
        records[dataset]={'original_image_members':len(ims),'original_label_members':len(labs),
                          'paired_member_names':len(ims&labs),'parent_filename_prefixes':sorted(groups)}
    return {'source_sha256':sha(F1),'archive':archive.name,'inventory':records,
            'phase_legend':'Native mask IDs 0 matrix, 1 fiber cross-section, 2 void. Annotations are approximate.',
            'attribution':'Merit Fernhout (2023), 4TU.ResearchData, CC0 1.0',
            'doi':read(SOURCE)['source_dataset_doi'],
            'independence':'Tile names establish distinct stored tiles. Parent prefix is a grouping lead. Dataset II mixes Dataset I images with a second material, so its reused records cannot support external validation.',
            'source_notes':'The author README describes C/PEEK and C/LM-PEAK and different pixel radii. Tile metadata do not establish physical scales or calibrated material constants.'}


def inventory_p3():
    reference=read(P3)
    images,masks=(Path(reference[k]) for k in ('image_archive','mask_archive'))
    if not images.is_file() or not masks.is_file():
        return {'archive':'UNAVAILABLE','source_sha256':sha(P3)}
    with ZipFile(images) as a,ZipFile(masks) as b:
        im={Path(s).stem for s in a.namelist() if s.lower().endswith('.bmp')}
        ma={Path(s).stem for s in b.namelist() if s.lower().endswith('.bmp')}
        original=(hashlib.sha256(a.read(reference['image_member'])).hexdigest()==reference['image_member_sha256'] and
                  hashlib.sha256(b.read(reference['mask_member'])).hexdigest()==reference['mask_member_sha256'])
    groups={m.group(0) for name in im&ma if (m:=re.match(r'.+?_x\d+_y\d+',name))}
    return {'source_sha256':sha(P3),'image_mask_pair_count':len(im&ma),'source_coordinate_stem_count':len(groups),
            'p3_supplied_augmentation_pair_authenticated':original,
            'doi':'https://doi.org/10.5281/zenodo.17315241','attribution':'Mutahar Safdar (2025), CC BY 4.0',
            'independence':'Original acquisition mapping, overlap, and specimen IDs are unverified. Multiple variants of a coordinate stem share source geometry.',
            'phase_scale_and_material':'Label 5 identity stays provisional. No physical pixel calibration or constituent characterization can be derived from the archive names.'}


if __name__=='__main__':
    write(DEST,{'checked_utc':now(),'F1':inventory_f1(),'P3':inventory_p3(),
                'scope':'Archive-only source inventory. No new trial field admitted.'})
