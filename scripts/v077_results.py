"""Summarize measured decisions, evidence, and scientific dispositions for F1."""
import argparse
from collections import Counter
import json
from statistics import mean

import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.stats import spearmanr

from scripts.v070_protocol import read,sha,write
from scripts.v077_analysis import ANALYSIS,CONFIRM,HOLD
from scripts.v077_mechanics import FINAL,ROUTE
from scripts.v077_protocol import REPO,RUN,V076,now
from scripts.v077_reporting import TABLE,csv_table
from scripts.v077_synthesis import grid,num,percent,report
from scripts.v077_targets import TARGETS,scores
from scripts.v077_trials import ASSIGN,CONV,PROPERTIES,REGISTERED,ROOT,TRANSCRIPT

PROJECT_DEVIATION=RUN/'protocol/CHATGPT_PROJECT_CONTEXT_DEVIATION.json'


def native_confirmation():
    selected=read(CONFIRM)
    records=selected['observations']
    held=read(HOLD)['measurements']
    target=read(TARGETS)
    q=read(ROUTE)['primary_stress_quantile_if_qualified'] or 95
    rows=[]
    for cfg,levels in records.items():
        original=next(r for r in held[cfg]['trials'] if r['seed']==selected['seed'])
        reference_scores={t:scores({'trials':[original]},t,target)['attempts'][0] for t in target['objectives']}
        for level,axes in levels.items():
            if level=='status':
                rows.append({'configuration_id':cfg,'seed':selected['seed'],'task':'ALL','mesh':None,'direction':'BOTH',
                             'status':axes,'E_MPa':None,'S_y':None,'task_loss':None,'hit_2pct':None,
                             'loss_shift_from_primary':None,'hit_changed':None})
                continue
            x,y=axes['X'],axes['Y']
            strain=y.get('matrix_stress_ratio',{})
            row={'seed':selected['seed'],'complete':x['accepted'] and y['accepted'],
                 'E_x_MPa':x.get('E_MPa'),'E_y_MPa':y.get('E_MPa'),'S_y':strain.get(str(q)),
                 'S_y_diagnostics':strain}
            for t in target['objectives']:
                paired=scores({'trials':[row]},t,target)['attempts'][0]
                for axis,actual in axes.items():
                    rows.append({'configuration_id':cfg,'seed':selected['seed'],'task':t,'mesh':level,'direction':axis,
                         'status':actual.get('status'),'E_MPa':actual.get('E_MPa'),'S_y':row['S_y'] if axis=='Y' else None,
                         'task_loss':paired['loss'],'hit_2pct':paired['hit_2'],
                         'loss_shift_from_primary':paired['loss']-reference_scores[t]['loss'],
                         'hit_changed':paired['hit_2']!=reference_scores[t]['hit_2']})
    csv_table(TABLE/'HELDOUT_NATIVE_NUMERICAL_VERIFICATION.csv',rows)
    changed=sum(r['hit_changed'] is True for r in rows if r['direction']=='Y')
    shift=max((abs(r['loss_shift_from_primary']) for r in rows if r['loss_shift_from_primary'] is not None),default=None)
    report('V0_7_7_NUMERICAL_VERIFICATION.md','Native mesh sensitivity of held-out outcomes',
           f"The frozen balanced selection chose {', '.join(selected['selection']['selected']) or 'no configuration'} at one held-out seed. {len(selected['selection']['deferred_strata'])} representative method-task strata remained uncovered under this rule.",
           f'The paired task table reports {changed} observed joint classification changes across outcomes, counting each task and mesh once. The largest absolute task-loss shift was {percent(shift)} percentage points. See the native H1/H2 comparisons, analytical controls and bounded H3 qualification separately.',
           'The comparison addresses discretization of identical label fields and perfect-bond plane-stress assumptions. Shape resolution, representative-volume uncertainty and mechanical calibration are independent limitations.')
    return {'changed':changed,'max_shift':shift,'rows':len(rows)}


def decision_table():
    reg=read(REGISTERED)
    assignment=read(ASSIGN)
    task_map=reg['trial_task']
    match={p[arm]:p['pair_id'] for p in assignment['pairs'] for arm in ('IF','NF')}
    decisions=[]
    for trial in reg['trial_order']:
        folder=ROOT/trial
        task=task_map[trial]
        for turn in range(1,6):
            item=read(folder/f'DECISION_{turn}.json')
            packet=reg['initial_prompts'][task] if turn==1 else read(folder/f'PACKET_{turn}.json')
            receipt=read(TRANSCRIPT/trial/f'TURN_{turn}.json')
            decisions.append({'trial_id':trial,'task':task,'assignment':assignment['arms'][trial],
               'pair_id':match[trial],'decision_turn':turn,'query_number':turn if turn<=4 else None,
               'configuration_id':(item['decision'] or {}).get('configuration_id'),'status':item['status'],
               'response_sha256':item['original_response_sha256'],'packet_sha256':packet['sha256'],
               'mechanical_appendix':packet.get('mechanical_appendix_present',False),
               'conversation_continuity':item['conversation_id']==read(folder/'DECISION_1.json')['conversation_id'],
               'visible_model':receipt['visible_model'],'visible_effort':receipt['visible_effort'],
               'context_or_interface_deviation':receipt.get('deviation'),
               'changed_visible_route':bool(receipt.get('observed_project_route')),
               'observed_utc':receipt.get('captured_utc')})
    csv_table(TABLE/'LLM_DECISIONS.csv',decisions)
    observations=read(CONV)['trajectory_records']
    conventional=[]
    chosen=read(TARGETS)
    for trail in observations:
        for query,(cfg,response) in enumerate(zip(trail['decisions'][:4],trail['queries']),1):
            task=trail['task']
            obs=scores(response,task,chosen)
            completed=[item for item in response['trials'] if item['complete']]
            properties={f'mean_{column}':mean(r[column] for r in completed) if completed and column in PROPERTIES[task] else None
                        for column in ('E_y_MPa','E_x_MPa','S_y')}
            conventional.append({'method':trail['method'],'task':task,'matched_start_id':trail['trial_id'],
                'initial_configuration':trail['decisions'][0],'query_number':query,'query_configuration':cfg,
                'query_loss':obs['mean_loss'],'mechanically_complete':obs['accepted'],'attempts':obs['attempted'],
                'final_recommendation':trail['decisions'][-1],'query_count':len(trail['queries']),
                'development_cache_hits':response['direction_cache_hits'],'elapsed_seconds':trail['elapsed_seconds'],
                **properties})
    csv_table(TABLE/'CONVENTIONAL_TRAJECTORIES.csv',conventional)
    recovered_project_note=('After the first feedback round the user reported moving all 24 originals to Pipeline Tests. '
        'The remaining prompts stayed in each same conversation. Every project-context receipt preserves the original canonical ID and visible route. '
        'Project retrieval or cross-chat mechanical information carryover is unobservable.' if PROJECT_DEVIATION.is_file() else '')
    report('V0_7_7_LLM_EXPERIMENT.md','Genuine ordinary ChatGPT decisions',
           f'The retained dataset contains {len(reg["trial_order"])} conversations initiated independently as standalone chats and {len(decisions)} original displayed replies. Observed model and effort labels are {dict(Counter((r["visible_model"],r["visible_effort"]) for r in decisions))}. A displayed label cannot identify an internal checkpoint or hidden account context.',
           f'{len(assignment["pairs"])} pairs were randomized within task, including {sum(p["same_start"] for p in assignment["pairs"])} exact initial-ID matches. Matched assignments follow private four-seed initial evaluation. All model prompts, actual replies and prompt and response hashes are stored with the trial records.',
           f'Original reply dispositions are {dict(Counter(row["status"] for row in decisions))}. Captured continuity checks and IF mechanical-appendix status are available turn by turn. Each conversation used five scheduled decisions and four logical query slots.',
           f'{sum(bool(row["context_or_interface_deviation"]) for row in decisions)} turn receipts record a context or interface deviation. These observations remain in the assigned-cohort analysis. The strict sensitivity excludes affected pairs.',
           recovered_project_note)
    return decisions


def statistical_tables(measured):
    effect=measured['primary']
    trajectories=[]
    for r in effect['trajectory_rows']:
        final=r['final_metrics']
        success=[a for a in final['attempts'] if a['scored']]
        trajectories.append({'trial_id':r['trial_id'],'method':r['method'],'task':r['task'],
            'init_configuration':r['decisions'][0],'final_configuration':r['decisions'][-1],
            'initial_loss':r['heldout_decision_losses'][0],'final_loss':r['heldout_decision_losses'][-1],
            'improvement':r['improvement'],'accepted_count':final['accepted'],'attempts':final['attempted'],
            'mean_vertical_error':mean(abs(s['ey']) for s in success) if success else None,
            'mean_horizontal_error':mean(abs(s['ex']) for s in success) if success and r['task']=='T2' else None,
            'mean_stress_limit_violation':mean(s['violation'] for s in success) if success and r['task']=='T3' else None,
            'hits_1pct':final['hits_1'],'hits_2pct':final['hits_2'],'catalog_regret':r['catalog_regret'],
            'repeated_queries':sum(r['repeat_flags']),
            'final_previously_queried':r['final_previously_queried'],
            'development_incumbent_improvement':r['development_incumbent_improvement'],
            'development_direction_cache_hits':r['development_cache_hits']})
    csv_table(TABLE/'HELDOUT_TASK_OUTCOMES.csv',trajectories)
    contrast=effect['complexity_contrast']
    pairs=[{**r,'task_level_effect':effect['task_effects'][r['task']]['estimate'],
                 'registered_task_contrast':contrast['estimate'] if contrast else None}
           for r in effect['matched_pairs']]
    csv_table(TABLE/'MATCHED_FEEDBACK_EFFECTS.csv',pairs)
    summary=[]
    for task,methods in effect['methods'].items():
        for method,x in methods.items():
            summary.append((task,method,x['trajectories'],percent(x['mean_final_loss']),percent(x['mean_improvement']),
                           percent(x['mean_hit2']),percent(x['mean_regret'])))
    tab=grid(('Task','Method','Trajectories','Final loss (%)','Improvement (pp)','Joint hit (%)','Regret (pp)'),summary)
    effect_lines=grid(('Task','Pairs','Mean effect (pp)','Median (pp)','Between-pair SD (pp)','Exact p','IF / NF / ties'),
      [(t,e['eligible_pairs'],percent(e['estimate']),percent(e['median']),percent(e['SD']),num(e['p'],5),
        f'{e["IF_favor"]} / {e["NF_favor"]} / {e["ties"]}') for t,e in effect['task_effects'].items()])
    report('V0_7_7_HELDOUT_RESULTS.md','Independent F1 held-out realizations',
           f'The common held-out cohort contains {effect["n_seeds"]} fixed realizations per measured configuration. Structure and mechanics are assessed independently by attempt. The denominator retains failed attempts and includes the same realization seeds across methods.',
           tab,
           ('The regret denominator was the full admitted catalog.' if measured['empirical_pareto']['catalog_complete'] else
            'Regret is relative to the catalog designs with observed held-out results. The catalog was only partially evaluated.'))
    overall=effect['overall']
    strict=measured['sensitivity']['initial_registered_alternatives']['strict']['overall']
    context=('All 24 enrolled chats were moved to one project during the study. With no eligible strict standalone pairs, the retained result describes the assigned comparison under a shared project. Cross-chat information retrieval and its effect on the control arm are unknown.' if PROJECT_DEVIATION.is_file() and not strict['eligible_pairs'] else
             f'The strict-compliance subset has {strict["eligible_pairs"]} eligible pairs.')
    contrast_text=(f'The registered three-task contrast was {percent(contrast["estimate"])} pp, with exact sharp-null p = {num(contrast["p"],5)}.' if contrast else
                   'The prespecified three-task contrast was unavailable because the full task set did not qualify.')
    report('V0_7_7_TASK_DEPENDENT_FEEDBACK_ANALYSIS.md','Matched mechanical feedback and task heterogeneity',
           f'The equal-task mean paired improvement effect was {percent(overall["estimate"])} pp, with exact sharp-null p = {num(overall["p"],5)} over {overall["eligible_pairs"]} conversation pairs.',
           effect_lines,contrast_text,context,
           'The exact test enumerates within-pair assignments under the sharp no-effect null. The task contrast involves differences in target form, relative difficulty, and IF response dimensions. Pair standard deviations characterize between-pair variation. Reusing exact geometry outcomes across choices creates shared outcomes and does not increase the number of independent assignments.',
           'Registered alternative caps and weights, observed per-seed and per-pair omissions, accepted-only accuracy, strict compliance and available stress-quantile alternatives are stored in statistical_analysis/MEASURED_RESULTS.json.')
    report('V0_7_7_OPTIMIZER_BENCHMARK.md','Comparison at the common four-query budget',
           tab,
           'Method averages are descriptive over matched starts. A deterministic conventional policy can repeat the same trajectory across starts with the same ID. Uncapped accepted-only observations, individual response component errors and all-attempt losses are separately available.')
    return effect_lines,tab,contrast_text


def associations(measured):
    cohort=read(HOLD)['measurements']
    catalog=read(RUN/'design_catalog/STUDY_CATALOG_FROZEN.json')['entries']
    observed={}
    ligaments={}
    for cfg,cases in cohort.items():
        valid=[r for r in cases['trials'] if r['complete']]
        if not valid:continue
        share=[]
        matrix_distance=[]
        for r in valid:
            identity=r['geometry']
            path=RUN/'directional_mechanics'/f"{cfg}_{r['seed']}_Y_H2_{cases['route']}.json"
            native=read(path)
            if native['identity']['geometry_array_sha256']!=identity['array_sha256']:
                raise ValueError('Structure and material energy record use different source arrays')
            share.append(native['phase_results']['2']['elastic_energy_share'])
            file=REPO/identity['source_array_path']
            if sha(file)!=identity['array_sha256']:
                raise ValueError('Held-out matrix-distance source has changed')
            matrix=np.load(file,allow_pickle=False)==0
            matrix_distance.append(float(np.median(distance_transform_edt(matrix)[matrix])))
        ligaments[cfg]=mean(matrix_distance)
        observed[cfg]={
            'E_y_MPa':mean(r['E_y_MPa'] for r in valid),
            'E_x_MPa':mean(r['E_x_MPa'] for r in valid),
            'E_x_over_E_y':mean(r['E_x_MPa']/r['E_y_MPa'] for r in valid),
            'S_y':mean(r['S_y'] for r in valid),'Y_fiber_energy_share':mean(share)}
    variables=('fiber.diameter_sd_px','fiber.S2_x_minus_y_lag8','fiber.centroid_nn_cv',
               'void.largest_component_fraction','void.window_32px_fraction_sd','void.aspect_q90',
               'fiber_void.fiber_pixels_within_2px_of_void_fraction','matrix.median_distance_to_other_phase_px')
    data=[]
    if len(observed)>=3:
        for v in variables:
            for p in next(iter(observed.values())):
                x=[ligaments[c] if v.startswith('matrix.') else catalog[c]['descriptor_means'][v] for c in observed]
                y=[a[p] for a in observed.values()]
                rho=float(spearmanr(x,y).statistic) if len(set(x))>1 and len(set(y))>1 else None
                data.append({'catalog_feature':v,'mechanical_response':p,'configuration_count':len(observed),
                             'spearman_rho':rho if rho is not None and np.isfinite(rho) else None})
    csv_table(TABLE/'STRUCTURE_PROPERTY_ASSOCIATIONS.csv',data)
    front=measured['empirical_pareto']
    report('V0_7_7_PARETO_AND_STRUCTURE_PROPERTY_ANALYSIS.md','Observed finite-catalog structure–property relationships',
           f'{len(observed)} designs provided complete held-out mechanical observations for at least one realization. The empirical combined property vector is nondominated for {", ".join(front["nondominated"]) or "no observed design"}. The task-specific plots separate joint performance from scalarized rank.',
           'The structure–property table gives descriptive Spearman correlations across configuration-level means. The matrix descriptor summarizes distance from matrix pixels to the nearest fiber or void as an exploratory spacing measure. Cross-sectional size dispersion, organization and pore localization can vary jointly. The correlations do not identify isolated causal effects of a morphology parameter.',
           grid(('Morphology descriptor','Mechanical response','Design count','Spearman rho'),
                [(r['catalog_feature'],r['mechanical_response'],r['configuration_count'],num(r['spearman_rho'])) for r in data]))


def synthesis():
    measured=read(ANALYSIS)
    if measured['source_sha256']!=sha(HOLD):
        raise ValueError('Measured F1 analysis differs from the retained held-out data')
    decisions=decision_table()
    effects,methods,contrast=statistical_tables(measured)
    mesh=native_confirmation()
    associations(measured)
    f1=measured['primary']['overall']
    p3=read(V076/'analysis/MEASURED_RESULTS.json')['primary']['overall']
    table=grid(('Study','Independent pairs','Matched effect (pp)','Exact p'),
       [('Historical P3 v0.7.6',p3['pairs'],percent(p3['mean_effect']),num(p3['exact_two_sided_p'],5)),
        ('Registered F1 v0.7.7',f1['eligible_pairs'],percent(f1['estimate']),num(f1['p'],5))])
    report('V0_7_7_CROSS_FAMILY_INTERPRETATION.md','Historical P3 and current F1 computational results',
           table,
           'P3 used scalar vertical stiffness on a two-phase particle crop, with the reinforcement label provisionally attributed to reprecipitated carbides. F1 uses transverse cross-sections and a separate explicit void phase from a different source and mechanical route. The historical P3 and contemporaneous F1 matched estimates remain separate. Differences between experiments cannot be assigned to phase count or morphology alone.',
           contrast)
    report('MANUSCRIPT_RESULTS_V077.md','Results from the F1 computational benchmark',
           f'The fixed generator follows authenticated F1 morphology with exact composition. Twelve designs entered licensed native X/Y calibration. The experiment retained {len(decisions)} genuine ordinary ChatGPT decisions.',
           '## Registered primary comparison\n\n'+effects+'\n\n'+contrast,
           '## Registered secondary method comparison\n\n'+methods,
           f'## Numerical sensitivity and exploratory structure–property evidence\n\nThe balanced native subset recorded {mesh["changed"]} changes in joint target-hit status. Individual geometry outcomes, Pareto data and phase fields are retained alongside the analysis and figures.')
    report('MANUSCRIPT_DISCUSSION_V077.md','Discussion of conditional transfer to F1',
           'The fixed-composition approach extends to a transverse fiber composite with explicit pores. A common connected, finite 2D solid allows direct comparison of independent X and Y loading. Modeling voids by missing elements changes local load paths and supports the matrix stress diagnostic under the registered discretization.',
           contrast+' The measured comparison used task-specific packets, fixed query allowances and a limited set of conversation pairs. The sharp-null test and sensitivity analyses characterize the retained cohorts. Replication would be needed to assess effect heterogeneity beyond them.',
           ('The user moved all study chats to one project after enrollment. The measured feedback appendices remain auditable, while context carryover between chats is unobservable. The shared context limits causal interpretation and leaves no eligible strict standalone comparison.' if PROJECT_DEVIATION.is_file() else ''),
           'Comparisons with random search, the GP policy and the physics heuristic are specific to the finite catalog and observed budget. Physical constituent properties, pixel calibration, damage mechanisms, interfacial debonding and representative-volume relevance remain unverified.',
           'The minimum generalization experiment is a preregistered replication using independently sampled, nonoverlapping fields with authenticated specimen identities and annotation provenance. Physical-performance claims would additionally require independently characterized material properties and numerical and experimental calibration.')
    report('V0_7_7_PAPER_READINESS.md','Paper readiness and minimum replication',
           'The finite-catalog computational benchmark supports a narrowly specified research question and a documented matched-protocol comparison. Source authentication, code, validated native fields, and graph data are available for verification.',
           'Cross-field generalization is unresolved, and paper claims about physical design or material failure require additional experiments. Replicate on independently chosen fields and estimate treatment precision at the conversation level before extending the scope of any empirical claim.',
           'The observed F1–P3 comparison supports discussion of methodological progression across two selected families. It cannot identify a general relationship between morphological family, number of target properties and feedback benefit.')
    targets=read(TARGETS)
    names=', '.join(sorted(targets['objectives']))
    dr_title='Technical summary for Dr. Wang'
    dr_paragraphs=(
       f'F1 used an authenticated transverse carbon-fiber/PEEK micrograph and approximate three-phase annotation. A fixed generator varied fiber-section size spread, center organization, pore lobe spacing and spatial association while preserving exact composition. The licensed X/Y plane-stress route retained empty voids and native phase and matrix stress evidence.',
       f'Qualified objectives were {names}. The common vertical calibration target was {targets["T_y_MPa"]} MPa. Observed task gains and descriptive comparators are reported below.',
       effects,contrast,methods,table,
       'The most direct publication-critical experiment is independent specimen-level field replication. A contemporaneous P3/F1 crossed-task design would be needed for an attribution to material family. A query-budget experiment is needed only for claims about an optimum number of design queries.')
    report('DR_WANG_RESEARCH_SUMMARY.md',dr_title,*dr_paragraphs)
    report('V0_7_7_HANDOFF.md','Young Dawgs F1 research handoff',
           f'The experiment captured {len(decisions)} genuine ordinary ChatGPT decisions under {names}, with four development query opportunities per trajectory. Primary and numerical outcomes are linked below.',
           effects,contrast,methods,
           'See V0_7_7_TARGET_REGISTRATION for calibration decisions, V0_7_7_NUMERICAL_VERIFICATION for the native mesh subset, and V0_7_7_VALIDATION for explicit scientific dispositions.',
           'The reference remains a selected 2D field with uncertain circular annotations. Material constants are illustrative. Prior P3 results remain historically distinct. Source and response hashes, exact prompts, and Git history support reproduction.',
           ('The user moved the 24 original conversations to one project during the trial. Shared project context may allow information carryover. All observed replies remain in the assigned analysis, and the strict standalone result is unavailable.' if PROJECT_DEVIATION.is_file() else ''))
    write(RUN/'reproducibility/RESULTS_SUMMARY.json',{'generated_utc':now(),'genuine_decisions':len(decisions),
           'frozen_decision_sha256':sha(FINAL),'analyses_sha256':sha(ANALYSIS),'numerical_confirmation':mesh,
           'feedback':f1,'task_contrast':measured['primary']['complexity_contrast']})


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('native_confirmation','decision_table','synthesis'))
    globals()[cli.parse_args().stage]()
