"""Build human-readable tables directly from frozen scientific method records."""

from metamaterial_eval.composites.microscopy import SCALES, VISIBLE
from scripts.v076_catalog import CATALOG as P3_CATALOG
from scripts.v077_mechanics import CATALOG as F1_CATALOG
from scripts.v077_geometry import stable_candidates
from scripts.v078_structure import VISIBLE_SCALES, WITHHELD_SCALES
from scripts.v079_descriptors import ENHANCED_SCALES, MECHANICAL_SCALES, WITHHELD_SCALES as NOVEL_WITHHELD
from scripts.v080_recalculate import ROOT, campaign, read
from scripts.v081_native import RUN

DEST=ROOT/'manuscript/v0.8.1/supplementary/generated'


def escape(x):
    text=str(x)
    for key,value in (('\\',r'\textbackslash{}'),('_',r'\_\allowbreak{}'),('%',r'\%'),('&',r'\&'),('#',r'\#')):
        text=text.replace(key,value)
    return text


def matrix(file,columns,rows,spec):
    start=[r'\begin{longtable}{'+spec+'}',r'\toprule',' & '.join(columns)+r' \\',r'\midrule',r'\endhead']
    body=[' & '.join(escape(x) for x in line)+r' \\' for line in rows]
    (DEST/file).write_text('\n'.join(start+body+[r'\bottomrule',r'\end{longtable}'])+'\n',encoding='utf-8',newline='\n')


def compute():
    DEST.mkdir(parents=True,exist_ok=True)
    descriptors=[]
    for family, entries in SCALES.items():
        targets=read(campaign(0)/f'references/{family}/descriptors.json')
        for key,scale in entries.items():
            value=targets.get(key)
            descriptors.append((family,key,'Visible' if key in VISIBLE[family] else 'Withheld',f'{scale:.5g}',
                                f'{value:.7g}' if isinstance(value,(int,float)) else 'Undefined'))
    matrix('pilot_descriptors.tex',['Family','Descriptor','Exposure','Scale','Target'],
           descriptors,r'lp{.37\linewidth}lrr')
    later=[]
    for label, items in [('F1 visible',VISIBLE_SCALES),('F1 withheld',WITHHELD_SCALES),
                          ('Spatial extension',ENHANCED_SCALES),('Mechanical features',MECHANICAL_SCALES),
                          ('Independent holdout',NOVEL_WITHHELD)]:
        later.extend((label,key,f'{scale:.5g}') for key,scale in items.items())
    matrix('later_descriptors.tex',['Role','Descriptor','Scale'],later,r'lp{.55\linewidth}r')
    morphology=read(campaign(3)/'protocol/FEASIBILITY_FROZEN.json')
    matrix('p3_bounds.tex',['Statistic','Lower','Upper'],
           [(k,*v) for k,v in morphology['new_descriptor_bounds'].items()]
           +[(k,'false','false') for k in morphology['must_be_false']],r'p{.64\linewidth}rr')
    points=read(P3_CATALOG)['entries']
    p3keys=('aspect_scale','orientation_kappa','orientation_degrees','placement_field_scale')
    matrix('p3_catalog.tex',['ID','Aspect','Alignment','Degrees','Field'],
           [(k,*(points[k]['parameters'][name] for name in p3keys)) for k in sorted(points)],'lrrrr')
    f1keys=('fiber_size_spread','fiber_organization','void_dispersion','fiber_void_association')
    points=stable_candidates()
    qualified=set(read(F1_CATALOG)['entries'])
    matrix('f1_catalog.tex',['ID','Size spread','Organization','Void dispersion','Association','Catalog'],
           [(k,*(points[k][name] for name in f1keys),'Yes' if k in qualified else 'No') for k in sorted(points)],'lrlrrl')
    model=read(campaign(9)/'grouped_model_validation/GROUPED_MODEL_RESULTS.json')
    fit=model['all_discovery_model']
    matrix('ridge_model.tex',['Input difference','Spread','Lo','Hi','X weight','Y weight'],
           [(k,*(f'{v:.6g}' for v in (s,lo,hi,*w))) for k,s,lo,hi,w in zip(
              fit['features'],fit['spread'],fit['range_lo'],fit['range_hi'],fit['coefficients'],strict=True)],r'p{.27\linewidth}rrrrr')
    folds=[x for x in model['scores'] if x['endpoint']=='relative' and not x['omit_F1_EXT_02']]
    matrix('ridge_folds.tex',['Group','Model','Test slots','Joint MAE (pp)'],
           [(r['group'],r['model'],r['test_count'],f"{100*r['mean_joint_MAE']:.3f}") for r in folds],'llrr')
    audit=read(RUN/'statistical_reanalysis/AUDIT.json')
    matrix('exact_tests.tex',['Comparison','Pairs','Nonzero','Effect (pp)','Two-sided tail'],
           [(r['comparison'],r['pairs'],r['nonzero'],f"{100*r['mean_fraction']:+.5f}", f"{r['exact_weak_tail']:.8g}")
            for r in audit['MATCHED_TESTS']],r'p{.45\linewidth}rrrr')
    matrix('failure_table.tex',['Mesh','Arm','Revision','Complete','Assigned','Uncapped mean'],
            [(f"H{r['mesh']}",r['arm'],r['revision'],r['complete'],r['total'],f"{100*r['uncapped_complete_mean']:.3f}")
             for r in audit['P3_FAILURE_COMPONENTS']],'lllrrr')
    matrix('cap_table.tex',['Mesh','Cap','Observed','Clipping','Missing','Sum'],
           [(f"H{r['mesh']}",f"{100*r['cap']:.0f}%",*(f"{100*r[k]:+.4f}" for k in
            ('accepted_error_component','accepted_clipping_component','missing_penalty_component','total')))
            for r in audit['P3_CAP_DECOMPOSITION'] if r['scope']=='main'],'llrrrr')
    matrix('adaptation.tex',['Policy','Eligible/slots','Strict loss','Native slots','Mean error'],
           [(r['case'].replace('F1_EXT_02_','').replace('V078_',''),f"{r['eligible']}/{r['structural_slots']}",
             f"{r['strict_loss']:.3f}",r['mechanical_slots'],
             f"{100*r['mechanical_loss']:.3f}" if r['mechanical_loss'] is not None else 'Historical gap')
            for r in audit['F1_EXT02_TRAJECTORIES']],'llrrr')
    matrix('fallback.tex',['Field','Generator','Valid','Fallback','Eligible fallback/slots','Selected fallback/slots'],
           [(r['field'],r['representation'],r['valid_candidate_slots'],r['fallback_valid_slots'],
              f"{r['fallback_eligible_slots']}/{r['eligible_slots']}",f"{r['winner_fallback_slots']}/{r['winner_valid_slots']}")
             for r in audit['RIDGE_FALLBACK']],'llrrll')
    controls=read(RUN/'statistical_reanalysis/COLD_START_AND_GATES.json')
    matrix('cold_start.tex',['Family','Task','Policy','Start','Final','Optimum'],
           [(r['campaign'],r['task'],r['method'],*(f'{100*r[name]:.3f}%' for name in
             ('shared_initial_loss','final_loss','heldout_catalog_optimum')))
            for r in controls['cold_start']],'lllrrr')
    matrix('interface.tex',['Study','Captures','Observed selector','Effort','Dates (UTC)'],
           [(r['campaign'],r['records'],r['visible_label'],r['effort'],
             r['earliest_capture']+' to '+r['latest_capture']) for r in controls['interface_metadata']],
           r'lrp{.29\linewidth}p{.13\linewidth}p{.23\linewidth}')
    arms=[r for r in audit['ABLATION_ALL_ARMS'] if r['field']=='F1_EXT_02']
    matrix('ablation.tex',['Arm','Valid/slots','Visible','Strict','Packing attempts'],
           [(r['arm'],f"{r['valid']}/{r['slots']}",f"{r['visible_loss']:.3f}",f"{r['strict_loss']:.3f}",
             f"{r['fiber_candidates_mean']:.3f}") for r in arms],'llrrr')


if __name__=='__main__':
    compute()
