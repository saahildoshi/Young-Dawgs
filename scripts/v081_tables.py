"""Export review tables with explicit data availability and frozen definitions."""
from hashlib import sha256

import numpy as np
from scipy.stats import wasserstein_distance

from metamaterial_eval.composites.microscopy import SCALES, VISIBLE
from scripts.v078_cohort import PLAN as PRIOR_DRAW, archive_positions
from scripts.v078_sources import INVENTORY
from scripts.v078_structure import VISIBLE_SCALES, WITHHELD_SCALES, distributions
from scripts.v079_descriptors import DEFINITIONS, ENHANCED_SCALES, MECHANICAL_SCALES
from scripts.v079_descriptors import WITHHELD_SCALES as NOVEL_WITHHELD
from scripts.v079_discovery import csv_write
from scripts.v080_recalculate import ROOT, campaign, read, table
from scripts.v081_baseline import references
from scripts.v081_native import PLAN, RUN
from scripts.v081_results import paired, records


OUT = RUN / 'tables'
PILOT_FORMULAS = {
    'reinforcement_fraction': 'N(label 5)/N(all)',
    'fiber_fraction': 'N(label 1)/N(all)',
    'void_fraction': 'N(label 2)/N(all)',
    'complete_regions': 'count of complete four-connected carbide components',
    'complete_fiber_regions': 'count of complete four-connected fiber components',
    'diameter_mean_px': 'mean(2*sqrt(A/pi)) over complete carbide components',
    'diameter_std_px': 'population SD(2*sqrt(A/pi)) over complete carbide components',
    'aspect_mean': 'mean(sqrt(lambda_max/lambda_min)) of defined carbide moment ratios',
    'nearest_neighbor_mean_px': 'mean of complete-carbide centroid nearest-neighbor distances',
    'nearest_neighbor_cv': 'population SD/mean of complete-carbide centroid nearest-neighbor distances',
    'interface_density': 'N(unlike horizontal or vertical edges)/N(all)',
    'S2_x_8': 'finite S2(carbide,8,x)',
    'S2_y_8': 'finite S2(carbide,8,y)',
    'matrix_lcc': 'max(area of four-connected matrix component)/matrix area',
    'fiber_diameter_mean_px': 'mean(2*sqrt(A/pi)) over complete fibers',
    'fiber_diameter_std_px': 'population SD(2*sqrt(A/pi)) over complete fibers',
    'fiber_nearest_neighbor_mean_px': 'mean of complete-fiber centroid nearest-neighbor distances',
    'fiber_S2_x_8': 'finite S2(fiber,8,x)',
    'fiber_S2_y_8': 'finite S2(fiber,8,y)',
    'matrix_fiber_interface': 'N(unordered matrix-fiber adjacent edges)/N(all)',
    'void_regions': 'count of four-connected void annotation components including boundary',
    'void_diameter_mean_px': 'mean(2*sqrt(A/pi)) over complete voids',
    'void_S2_x_8': 'finite S2(void,8,x)',
}
EXTERNAL_FORMULAS = {
    'fiber.complete': 'count of complete four-connected fiber components',
    'fiber.diameter_mean_px': 'mean(2*sqrt(A/pi)) over complete fibers',
    'fiber.diameter_sd_px': 'population SD(2*sqrt(A/pi)) over complete fibers',
    'fiber.centroid_nn_mean_px': 'mean of complete-fiber centroid nearest-neighbor distances',
    'fiber.S2_x_minus_y_8': 'finite S2(fiber,8,x) - finite S2(fiber,8,y)',
    'void.count4': 'count of four-connected void components including boundary',
    'void.diameter_mean_px': 'mean(2*sqrt(A/pi)) over complete void components',
    'fiber.aspect_q90': 'q90 of defined sqrt(lambda_max/lambda_min) for complete fibers',
    'fiber.centroid_nn_cv': 'population SD/mean of complete-fiber centroid nearest-neighbor distances',
    'fiber.window_32px_fraction_sd': 'population SD of fiber area fractions in disjoint 32x32 blocks',
    'fiber.window_16px_fraction_sd': 'population SD of fiber area fractions in disjoint 16x16 blocks',
    'fiber.S2_mean_16': 'mean of finite S2(fiber,16,x) and finite S2(fiber,16,y)',
    'fiber.S2_mean_32': 'mean of finite S2(fiber,32,x) and finite S2(fiber,32,y)',
    'interface_density_0_1': 'N(unordered matrix-fiber adjacent edges)/N(all)',
    'void.largest_component_fraction': 'max(four-connected void area)/void area',
    'void.aspect_q90': 'q90 of defined sqrt(lambda_max/lambda_min) for complete voids',
    'fiber_void.fiber_pixels_within_2px_of_void_fraction': 'N(fiber within Euclidean distance 2 of void)/fiber area',
}


def specification():
    def row(key, group, formula, scale, source, target=None):
        if key.endswith(('_mean_px', '_sd_px', '_std_px')):
            units, bounds = 'pixel', '[0,+inf)'
        elif key in ('complete_regions','void_regions','complete_fiber_regions','fiber.complete','void.count4'):
            units, bounds = 'components', '[0,65536]'
        elif 'aspect' in key:
            units, bounds = '1', '[1,+inf) when defined'
        elif key.endswith('_cv') or 'interface' in key:
            units, bounds = '1', '[0,+inf)'
        else:
            units, bounds = '1', '[-1,1]' if 'minus' in key else '[0,1]'
        return {'descriptor':key,'formula':formula,'scale':scale,'target':target,'group':group,
                'units':units,'bounds':bounds,'implementation':source}
    rows=[]
    for family, metrics in SCALES.items():
        targets=read(campaign(0)/f'references/{family}/descriptors.json')
        for key,scale in metrics.items():
            group=f'{family} pilot '+('visible' if key in VISIBLE[family] else 'withheld')
            rows.append(row(key,group,PILOT_FORMULAS[key],scale,
                            'metamaterial_eval/composites/microscopy.py:describe',targets.get(key)))
    for group, metrics in (('v078 visible',VISIBLE_SCALES),('v078 inclusive withheld',WITHHELD_SCALES)):
        rows.extend(row(key,group,EXTERNAL_FORMULAS[key],scale,
                        'scripts/v078_structure.py', 'field conditioned') for key,scale in metrics.items())
    for group,metrics in (('enhanced spatial',ENHANCED_SCALES),('mechanical feature',MECHANICAL_SCALES),
                          ('independent withheld',NOVEL_WITHHELD)):
        for key,scale in metrics.items():
            directional=key.endswith(('_x','_y'))
            definition=DEFINITIONS[key[:-2] if directional else key]
            axis=f' Along {key[-1]}.' if directional else ''
            rows.append(row(key,group,definition+axis,scale,'scripts/v079_descriptors.py:describe','field conditioned'))
    csv_write(OUT/'DESCRIPTOR_SPECIFICATION.csv',rows)


def add_native(stage, geometries, *, fixed=False):
    outcomes={(r['field'],r['arm'],r['seed']):r for r in records(stage)}
    anchors={(r['field'],r['seed']):r['fiber_sha256'] for r in geometries if fixed and r['arm']=='FIXED_NEUTRAL'}
    rows=[]
    for geo in geometries:
        key=(geo['field'],geo['arm'],geo['seed'])
        result=outcomes.get(key,{})
        a=np.load(ROOT/geo['array'],allow_pickle=False) if geo.get('array') else None
        composition={int(p):int(n) for p,n in zip(*np.unique(a,return_counts=True))} if a is not None else None
        selected=geo.get('selected')
        attempts=geo.get('candidates')
        failure=geo.get('failures')
        if failure is None and isinstance(selected,int) and isinstance(attempts,list):
            failure=attempts[selected].get('failures')
        entry={k:v for k,v in geo.items() if k not in ('array','candidates','attempt_failures')}
        entry.update(composition=composition,failures=failure,Ex_MPa=result.get('Ex_MPa'),Ey_MPa=result.get('Ey_MPa'),
                     joint_error=result.get('joint_error'),direction_status=result.get('direction_status'),
                     joint_hit_1=result.get('joint_hit_1'),joint_hit_2=result.get('joint_hit_2'),
                     failure_aware_mechanical_loss=result.get('loss_by_cap'),
                     native_status=('REGISTERED' if key in outcomes else 'NOT_ASSIGNED'))
        if fixed:
            digest=lambda phase: sha256((a==phase).tobytes()).hexdigest() if a is not None else None
            fiber_hash=digest(1)
            anchor=anchors.get((geo['field'],geo['seed']))
            equality=fiber_hash==anchor if fiber_hash and anchor and geo['arm']!='FIXED_NEUTRAL' else None
            entry.update(fiber_mask_sha256=fiber_hash,void_mask_sha256=digest(2),
                         rng_policy='Frozen neutral fiber anchor; conditional mask seed',exact_fiber_equality=equality)
        rows.append(entry)
    return rows


def outcomes():
    reference=references()
    target_distributions={field:distributions(a) for field,a in reference.items()}
    for stage in ('visible_exchange_baseline','external_reconstruction_baseline'):
        geometry=records(stage,'GEOMETRY.json')
        rows=add_native(stage,geometry)
        common_information=stage.startswith('visible')
        objective=('Registered visible morphology; feasibility first' if common_information
                   else 'Finite multiscale pair-count loss; supplemental terminal visible morphology')
        for row,geo in zip(rows,geometry,strict=True):
            row['objective']=objective
            candidates=geo['candidates']
            row['complete_layout_starts']=len(candidates)
            row['full_visible_evaluations']=(sum(r['visible_evaluations'] for r in candidates)
                                             if common_information else len(candidates))
            row['incremental_pair_count_updates']=(0 if common_information else len(candidates)*
                                                   sum(read(PLAN)['baseline']['sweeps_per_level']))
            row['accepted_exchanges']=(sum(r['eligible_proposals'] for r in candidates) if common_information else
                                        sum(sum(r['accepted_swaps']) for r in candidates))
            array=np.load(ROOT/geo['array'],allow_pickle=False)
            if row['field']=='P3':
                array=(array==5).astype(np.uint8)
            d=distributions(array)
            target=target_distributions[row['field']]
            for key in target:
                row['distribution_W1_'+key]=(wasserstein_distance(d[key],target[key])
                                            if d[key] and target[key] else None)
        csv_write(OUT/(stage.upper()+'.csv'),rows)
    prior=table(campaign(8)/'reproducibility/tables/HELDOUT_STRUCTURAL_OUTCOMES.csv')
    ext_lookup={(r['field'],int(r['seed'])):r for r in prior if r['condition']=='B_EXTENDED'}
    ext=[r | {'historical_case':ext_lookup[r['field'],r['seed']]['case']} for r in records('extended_calibration_mechanics')]
    if ext:
        csv_write(OUT/'EXTENDED_CALIBRATION.csv',ext)
    for stage in ('multiseed_mechanism','mesh_verification','constitutive_sensitivity'):
        data=records(stage)
        if not data:
            continue
        contrasts={(r['field'],r['seed'],r['mesh']):r for r in paired(data)}
        mode='Plane strain' if stage=='constitutive_sensitivity' else 'Plane stress, unit thickness'
        rows=[]
        for r in data:
            contrast=contrasts.get((r['field'],r['seed'],r['mesh']),{})
            for axis in ('X','Y'):
                rows.append({'field':r['field'],'seed':r['seed'],'arm':r['arm'],'geometry_hash':r['sha256'],
                             'mesh':r['mesh'],'constitutive_assumption':mode,'direction':axis,
                             'apparent_modulus_MPa':r['E'+axis.lower()+'_MPa'],
                             'strict_loss':r['strict_loss'],'joint_error':r['joint_error'],
                             'native_status':r['direction_status'][axis],
                             'stress_energy':r['phase_sharing'][axis],
                             'paired_contrast':contrast.get('complete_delta')})
        csv_write(OUT/(stage.upper()+'.csv'),rows)
    fixed='fixed_fiber_counterfactuals'
    data=records(fixed)
    rows=add_native(fixed,records(fixed,'GEOMETRY.json')+records(fixed,'TOPOLOGY_GATED.json'),fixed=True)
    contrasts={(r['field'],r['seed']):r for r in paired(data,('FIXED_NEUTRAL','FIXED_RANKED_GATED'))}
    for row in rows:
        key=(row['field'],row['seed'])
        row['paired_contrast']=contrasts.get(key,{}).get('complete_delta') if row['arm'] in (
            'FIXED_NEUTRAL','FIXED_RANKED_GATED') else None
    csv_write(OUT/'COUNTERFACTUALS.csv',rows)
    ablations=read(campaign(9)/'mechanism_ablations/ABLATION_OUTCOMES.json')['observations']
    csv_write(OUT/'HISTORICAL_ABLATION_SLOTS.csv',ablations)


def provenance():
    archive=read(INVENTORY/'F1_ORIGINAL_PAIRS.json')
    groups=read(RUN/'prospective_porous_fields/SOURCE_SCREEN.json')['known_study_groups']
    permitted=set().union(*map(set,read(PRIOR_DRAW)['F1_eligible_by_scan_group'].values()))
    rows=[]
    for record in archive:
        image=record['image_member']
        group=record['archive_filename_group']
        pixels=record['native_phase_counts']
        crop=archive_positions(record) if image in permitted else None
        disposition=('NOT_IN_AUTHENTICATED_NATIVE_COORDINATE_POOL' if image not in permitted
                     else 'PREVIOUSLY_USED_ELIGIBLE_GROUP' if group in groups else 'ELIGIBILITY_REQUIRES_REVIEW')
        rows.append({'source_image':image,'annotation':record['mask_member'],'scan_group':group,
                     'physical_specimen':None,'crop':crop,
                     'void_fraction':pixels.get('2',0)/sum(pixels.values()) if sum(pixels.values()) else None,
                     'independence':'Archive image only; physical specimen unknown',
                     'selection_disposition':disposition,
                     'in_coordinate_qualified_pool':image in permitted})
    csv_write(OUT/'PROSPECTIVE_SOURCE_INVENTORY.csv',rows)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    specification()
    outcomes()
    provenance()
