"""Regenerate the v0.8.3 scientific tables, revised figures and review PDFs."""
from collections import Counter
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from scripts import v080_build, v081_figures
from scripts.v079_discovery import csv_write
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, campaign, read, table, write
from scripts.v082_benchmark import ROOT_OUT as SINGLE, measurements
from scripts.v081_baseline import references
from scripts.v083_audit import OUT as AUDIT
from scripts.v083_benchmark import OUT, PLAN, RUN
from scripts.v082_publication import latex_table as base_latex_table

PAPER = ROOT/'manuscript/v0.8.3'
GENERATED = PAPER/'supplementary/generated'
PUBLICATION = RUN/'publication'


def latex_table(caption, label, columns, entries):
    result = base_latex_table(caption, label, columns, [tuple(map(str, row)) for row in entries])
    return result.replace(r'\begin{table}[tbp]', r'\begin{table}[H]', 1)


def tex(path, body):
    path.write_text(body.strip()+'\n', encoding='utf-8', newline='\n')


def key(value):
    return value.replace('_', r'\_\allowbreak{}').replace('%', r'\%')


def number(value, digits=3):
    return '--' if value is None or value == '' else f'{float(value):.{digits}f}'


def exact_row(field, seed, method, r, ref):
    new = method == 'multigrid'
    native_key = 'native_array'
    out = np.load(ROOT/r['array'], allow_pickle=False)
    raw = np.load(ROOT/r[native_key], allow_pickle=False)
    actual_changes = int(np.count_nonzero(out != raw))
    expected = r['reassigned_pixels'] if new else r['changed_pixels']
    assert actual_changes == expected
    assert np.array_equal(np.bincount(out.ravel(), minlength=3), np.bincount(ref.ravel(), minlength=3))
    pre, post = (measurements(field, x, ref) for x in (raw, out))
    assert bool(r['eligible']) == (not post['failures'])
    pre_void, post_void = int(np.count_nonzero(raw == 2)), int(np.count_nonzero(out == 2))
    return {'field': field, 'seed': seed, 'method': method, 'changed': actual_changes,
            'changed_fraction': actual_changes / raw.size, 'eligible': r['eligible'], 'seconds': r['seconds'],
            'peak_bytes': r.get('process_peak_working_set_bytes'), 'counts_exact': True,
            'pre_void': pre_void, 'post_void': post_void, 'native_exact': not 'EXACT_COMPOSITION' in pre['failures'],
            'visible': post['visible'], 'visible_pre': pre['visible'],
            'strict_raw_diagnostic': post['historical_withheld'], 'strict_pre': pre['historical_withheld'],
            'strict_assigned': post['historical_withheld'] if r['eligible'] else 5.,
            'nonoverlap_raw_diagnostic': post['strict_independent'], 'nonoverlap_pre': pre['strict_independent'],
            'nonoverlap_assigned': post['strict_independent'] if r['eligible'] else 5.,
            'native_fiber_fragmented': 'fiber.fragmentation' in pre['failures'],
            'fiber_fragmented': 'fiber.fragmentation' in post['failures'],
            'native_void_fragmented': 'void.fragmentation' in pre['failures'],
            'void_fragmented': 'void.fragmentation' in post['failures'],
            'topology_failed': 'SOLID_NOT_FOUR_CONNECTED_IN_BOTH_DIRECTIONS' in post['failures'],
            'native_topology_failed': 'SOLID_NOT_FOUR_CONNECTED_IN_BOTH_DIRECTIONS' in pre['failures'],
            'score_cost': r['assigned_score_cost'] if new else r['total_assigned_score_cost'],
            'native_array': r[native_key], 'native_sha256': sha(ROOT/r[native_key]),
            'array': r['array'], 'array_sha256': sha(ROOT/r['array'])}


def comparison():
    cfg = read(PLAN)
    prior = {(r['field'], r['seed']): r for r in read(SINGLE/'heldout/GEOMETRY.json')['observations']}
    later = {(r['field'], r['seed']): r for r in read(OUT/'GEOMETRY.json')['observations']}
    assert len(later) == 12
    refs = references()
    rows = [exact_row(f, s, label, dataset[f, s], refs[f]) for f in cfg['fields'] for s in cfg['seeds']
            for label, dataset in (('single grid', prior), ('multigrid', later))]
    csv_write(PUBLICATION/'MCRPY_CONFIGURATIONS_BY_SEED.csv', rows)
    field_rows = []
    for field in cfg['fields']:
        for method in ('single grid', 'multigrid'):
            cohort = [r for r in rows if r['field'] == field and r['method'] == method]
            means = ('changed', 'changed_fraction', 'seconds', 'visible', 'visible_pre', 'strict_raw_diagnostic',
                     'strict_pre', 'strict_assigned', 'nonoverlap_raw_diagnostic', 'nonoverlap_pre', 'nonoverlap_assigned')
            counts = ('eligible', 'counts_exact', 'native_exact', 'native_fiber_fragmented', 'fiber_fragmented',
                      'native_void_fragmented', 'void_fragmented', 'native_topology_failed', 'topology_failed')
            field_rows.append({'field': field, 'method': method, 'assigned': len(cohort),
                               **{k: mean(r[k] for r in cohort) for k in means},
                               **{k: sum(r[k] for r in cohort) for k in counts},
                               'native_void_absent': sum(r['pre_void'] == 0 for r in cohort)})
    actual = list(later.values())
    effort = {'gradient_calls': sum(s['nfev'] for r in actual for s in r['stages']),
              'scipy_iterations': sum(s['nit'] for r in actual for s in r['stages']),
              'seconds': sum(r['seconds'] for r in actual),
              'max_peak_bytes': max(r['process_peak_working_set_bytes'] or 0 for r in actual),
              'arrays_compressed_bytes': sum(r['archive_bytes'] for r in actual),
              'end_status': dict(Counter(s['message'] for r in actual for s in r['stages']))}
    result = {'field_summaries': field_rows, 'effort': effort, 'native': read(OUT/'NATIVE_DESIGNATIONS.json')}
    write(PUBLICATION/'CONFIGURATION_COMPARISON.json', result)
    return rows, result


def figure_multiresolution(rows):
    ref = references()['F1_EXT_02']
    e = [r for r in rows if r['field'] == 'F1_EXT_02' and r['seed'] == 12720]
    fig, axes = plt.subplots(2, 3, figsize=(7.25, 4.8), layout='constrained')
    for ix, r in enumerate(e):
        v081_figures.image(axes[ix, 0], ref, 'Reference' if ix == 0 else 'Reference (same field)',
                           v081_figures.F1, 'ad'[ix])
        prefix = r['method'].capitalize()
        for j, (column, ext) in enumerate(((1, 'native_array'), (2, 'array'))):
            img = np.load(ROOT/r[ext], allow_pickle=False)
            title = prefix + (' argmax' if column == 1 else ' exact count')
            v081_figures.image(axes[ix, column], img, title, v081_figures.F1, 'bcef'[ix*2+j])
    path = PAPER/'figures/fig11.pdf'
    v081_figures.export(fig, path)
    return e, path


def historical_figures():
    previous = ROOT/'experiments/pipeline_v0.8.1/run_001'
    recalc = read(v081_figures.RECALC)
    ablation = read(previous/'manuscript_figures/MEASUREMENT_SUMMARY.json')
    from scripts.v081_reanalysis import historical
    variants = historical()[1]
    original = v081_figures.export
    orig_out = v081_figures.OUT

    def export(fig, name):
        if name == 7:
            fig.axes[0].set_title('F1_EXT_02 discovery ablations')
        if name == 9:
            fig.axes[3].set_title('Visible-only exchange')
            fig.axes[4].set(xticks=[1, 2, 3, 4], xticklabels=['11000', '11001', '11002', '11003'],
                            xlabel='Registered seed')
            fig.axes[5].set_title('Fixed fiber, seed 12400')
        original(fig, name)

    v081_figures.OUT = PAPER/'figures'
    v081_figures.export = export
    try:
        v081_figures.mechanism(recalc['v079'], variants)
        v081_figures.new_experiments(ablation)
    finally:
        v081_figures.OUT = orig_out
        v081_figures.export = original


def decks(compare):
    rows = compare['field_summaries']
    native = compare['native']['observations']
    sections = []
    sections.append(latex_table(
        r'MCRpy sensitivity on common seed IDs. Exact-count eligibility and void or fiber fragmentation are after projection. The raw non-overlap loss is a diagnostic on projected layouts, including failures. Each assigned score is 5.000.',
        'tab:mg', ['Field', 'Grid', 'Eligible', 'Mean changes', 'Fiber frag.', 'Void frag.', 'Raw non-overlap', 'Sec.'],
        [(key(r['field']), 'Single' if r['method']=='single grid' else 'Multi', f"{r['eligible']}/4",
          number(r['changed'], 0), f"{r['fiber_fragmented']}/4", f"{r['void_fragmented']}/4",
          number(r['nonoverlap_raw_diagnostic']), number(r['seconds'], 1)) for r in rows]))
    whole = table(AUDIT/'WHOLE_GENERATOR_PER_SEED.csv')
    for name, field in (('02', 'F1_EXT_02'), ('04', 'F1_EXT_04')):
        sections.append(latex_table(
            fr'Whole-generator H2 contrasts for F1\_EXT\_{name}. Each row is one shared seed. Moduli are MPa, joint error is percent, gain is neutral minus ranked in percentage points. Full directional errors and hit status are in the CSV.',
            'tab:whole'+name, ['Seed', 'Neutral $E_x$', 'Neutral $E_y$', 'Ranked $E_x$', 'Ranked $E_y$', 'N err.', 'R err.', 'Gain'],
            [(r['seed'], *[number(r[k], 1) for k in ('neutral_Ex_MPa','neutral_Ey_MPa','ranked_Ex_MPa','ranked_Ey_MPa')],
              *[number(100*float(r[k])) for k in ('neutral_joint_error','ranked_joint_error','gain')])
             for r in whole if r['field']==field]))
    sections.append(latex_table(
        r'All assigned topology-gated exact-fiber slots. A dash is a missing native comparison.',
        'tab:exactfiber', ['Field', 'Seed', 'Gated pair', 'H2 gain (pp)'],
        [(key(r['field']), r['seed'], 'Eligible' if r['eligible']=='True' else 'Exhausted',
          number(100*float(r['gain'])) if r['gain'] else '--') for r in table(AUDIT/'FIXED_FIBER_PAIR_LEDGER.csv')]))
    gate = table(AUDIT/'FIELD_GATE_CONSTANTS.csv')
    sections.append(latex_table(
        r'Field-relative gate and exact phase counts. The matrix count repeats for F1 to keep phase rules visible. Phase 1 in P3 is matrix and phase 5 is reinforcement.',
        'tab:gate', ['Field', 'Matrix', 'Phase', 'Count', 'Max extent', 'Max noise', 'Allow span'],
        [(key(r['field']), r['native_count_0_or_1'], r['native_label'], r['phase_count'],
          r['max_component_extent_px'], number(r['max_noise_fraction'], 5),
          'Yes' if r['permit_spanning_if_reference_spans']=='True' else 'No') for r in gate]))
    r1 = [r for r in table(AUDIT/'PROSPECTIVE_CANDIDATE_POOL.csv')
          if r['representation']=='R1' and r['primary']=='True']
    sections.append(latex_table(
        r'Primary prospective hybrid pool. The even original control vectors are each retained with both branch options.',
        'tab:r1pool', ['Candidate', 'Original controls', 'Fiber spread', 'Organization', 'Dispersion', 'Association', 'Ranked void'],
        [(key(r['id']), f"F{2*(int(r['slot'])//2):02d}", r['fiber_size_spread'], r['fiber_organization'],
          r['void_dispersion'], r['fiber_void_association'], 'Yes' if r['ranked_void']=='True' else 'No') for r in r1]))
    outcomes = table(AUDIT/'PROSPECTIVE_FINAL_LOGICAL_SLOTS.csv')
    scientific_keys = {name: str(i+1) for i,name in enumerate(dict.fromkeys(r['key'] for r in outcomes))}
    sections.append(latex_table(
        r'Prospective logical mechanical assignments at seed 11500. Shared geometry indices represent byte-identical inputs within this ledger. Full native identity and geometry mapping are in the CSV.',
        'tab:finalslots', ['Field', 'Method', 'Geometry', r'Joint error (\%)'],
        [(key(r['field']), key(r['method']), scientific_keys[r['key']], number(100*float(r['joint_error'])))
         for r in outcomes]))
    sections.append(latex_table(
        'Scheduled multigrid mechanical slots. All stopped at the common geometry gate.',
        'tab:mgmech', ['Field', 'Seed', 'Mesh', 'Axes', 'Accepted solves'],
        [(key(r['field']), r['seed'], 'H2', 'X and Y', str(r['accepted_source_solves'])) for r in native]))
    neutral = table(AUDIT/'INDEPENDENT_STREAM_BRANCH_OUTCOMES.csv')
    sections.append(latex_table(
        r'Independent-stream branch-level strict losses. A failed branch contributes 5 to the assigned contrast.',
        'tab:branchloss', ['Field', 'Seed', 'Neutral strict', 'Ranked strict', 'Assigned difference'],
        [(key(f), seed, number(n), number(a), number(n-a))
         for f in ('F1_EXT_02', 'F1_EXT_04') for seed in range(12400, 12404)
         for n, a in [[float(next(r['strict_loss'] for r in neutral if r['field']==f and int(r['seed'])==seed
                          and r['arm']==arm)) for arm in ('INDEPENDENT_ORIGINAL','INDEPENDENT_RANKED_VOID')]]]))
    sections.append(latex_table(
        r'Whole-generator directional diagnostics. The two directional errors are percentages, the strict columns are dimensionless.',
        'tab:whole-detail', ['Field', 'Seed', 'N X', 'N Y', 'R X', 'R Y', 'N strict', 'R strict', 'N/R joint hit'],
        [(r['field'][-2:], r['seed'], *[number(100*float(r[k])) for k in
          ('neutral_X_error','neutral_Y_error','ranked_X_error','ranked_Y_error')],
          number(r['neutral_strict_loss']), number(r['ranked_strict_loss']),
          '/'.join('Y' if r[f'{arm}_joint_hit_2']=='True' else 'N' for arm in ('neutral','ranked'))) for r in whole]))
    sections.extend((target_table(), extended_table()))
    tex(GENERATED/'v083_results.tex',
        r'\section{Complete seed, target, and prospective tables}'+'\n\n'+'\n\n'.join(sections))


def target_table():
    rows = table(AUDIT/'REFERENCE_TARGETS_AND_SCALES.csv')
    wanted = ['historical_visible', 'historical_inclusive', 'enhanced_spatial',
              'mechanically_motivated', 'prospective_holdout']
    fields = ['F1', 'F1_EXT_01', 'F1_EXT_02', 'F1_EXT_03', 'F1_EXT_04', 'F1_CONF_01', 'F1_CONF_02']
    references = {(r['group'],r['key'],r['field']): r for r in rows}
    terms = [(r['group'],r['key'],r['scale']) for r in rows if r['field']=='F1' and r['group'] in wanted]
    out = [r'{\scriptsize\setlength{\tabcolsep}{4pt}', r'\begin{longtable}{@{}p{.34\linewidth}rrrrrrrr@{}}',
           r'\caption{F1 phase-field targets for each unique group membership. Columns 01--04 are discovery scan groups. C1 and C2 are the prospective fields. Full precision, group membership and native P3 targets are in the compact audit.}\label{tab:targets}\\',
           r'\toprule Key & Scale & F1 & 01 & 02 & 03 & 04 & C1 & C2\\\midrule\endfirsthead',
           r'\toprule Key & Scale & F1 & 01 & 02 & 03 & 04 & C1 & C2\\\midrule\endhead']
    old = None
    for group, name, scale in terms:
        if group != old:
            out.append(r'\multicolumn{9}{@{}l}{\itshape '+group.replace('_',' ')+r'}\\')
            old = group
        values = [number(references[group,name,f]['target'], 4) for f in fields]
        out.append(' & '.join([key(name), scale, *values])+r'\\')
    out.extend((r'\bottomrule',r'\end{longtable}', '}'))
    return '\n'.join(out)


def extended_table():
    old = read(campaign(8)/'generalization_analysis/COMPARATIVE_ANALYSIS.json')['field_summary']
    rows = [r for r in old if r['condition']=='B_EXTENDED']
    return latex_table(r'Historical extended conventional calibration in v0.7.8. The later H2 follow-up values appear in main Table 3.',
                       'tab:extendedhist', ['Field', 'Structural eligible', 'Strict loss', 'Original H2 slots'],
                       [(key(r['field']), f"{r['structural_accepted']}/{r['structural_attempts']}",
                         number(r['structural_loss']), str(r['mechanical_attempts'])) for r in rows])


def registries(examples, figure):
    registry = table(ROOT/'manuscript/v0.8.2/FIGURE_PROVENANCE.csv')
    for row in registry:
        if row['figure'] in {'7','9'}:
            row['output_sha256'] = sha(PAPER/'figures'/f"fig{row['figure']}.pdf")
            row['plotting'] = 'scripts/v083_publication.py'
    for i, item in enumerate(examples):
        for j, label in enumerate('abc' if i == 0 else 'def'):
            source_path = [next(r['reference'] for r in read(OUT/'TARGET_REGISTRY.json')['observations']
                                if r['field']=='F1_EXT_02'), item['native_array'], item['array']][j]
            registry.append({'figure': '11', 'panel': label, 'source_experiment': 'v0.8.3 registered sensitivity',
                             'source_data': (PUBLICATION/'MCRPY_CONFIGURATIONS_BY_SEED.csv').relative_to(ROOT).as_posix(),
                             'source_geometry_or_native_identity': source_path + ' [sha256='+sha(ROOT/source_path)+']',
                             'analysis': 'scripts/v083_publication.py', 'plotting': 'scripts/v083_publication.py',
                             'selection': 'F1_EXT_02, first common seed 12720', 'selection_timing': 'Prespecified seed order',
                             'output_sha256': sha(figure), 'claims': 'C28'})
    csv_write(PAPER/'FIGURE_PROVENANCE.csv', registry)
    claims = table(ROOT/'manuscript/v0.8.2/MANUSCRIPT_CLAIM_REGISTRY.csv')
    descriptors = [
        ('C28','Multigrid reduces projection and fiber fragmentation. Eligibility remains zero.','publication/CONFIGURATION_COMPARISON.json',
         '12 slots on three previously studied F1 fields','Two native configurations with different objectives and budgets.'),
        ('C29','The strict v0.7.8 endpoint was finalized before its held-out scoring.','audit/STRICT_ENDPOINT_CHRONOLOGY.json',
         'Eight source prompts and four prior registration records','The inclusive endpoint preceded the strict addendum.'),
        ('C30','PAIR_06 drives loss-penalty sensitivity in the P3 code-revision estimate.','audit/STATISTICAL_INTERPRETATION.json',
         'Six assigned pairs','Restricted samples are descriptive sensitivities.'),
        ('C31','All eight exact-fiber anchor slots and three accepted pairs are reconciled.','audit/FIXED_FIBER_PAIR_LEDGER.csv',
         'Eight assigned pairs','Only field 02 yielded eligible H2 pairs.'),
        ('C32','Fallback causes and 15 logical prospective slots are audited.','audit/PROSPECTIVE_FALLBACK_SUMMARY.json',
         'Two fields, one scan group','Prospective samples had zero and 20 void pixels.')]
    ids = {r['claim_id'] for r in claims}
    for id_, statement, relative, den, limitation in descriptors:
        assert id_ not in ids
        path = RUN/relative
        item = dict.fromkeys(claims[0], '')
        item.update(claim_id=id_, manuscript_section='v0.8.3 revision', exact_proposed_claim=statement,
                    claim_type='Data-linked result or audit', experimental_version='0.8.3',
                    source_result_table=path.relative_to(ROOT).as_posix(), source_data_sha256=sha(path),
                    denominator=den, calculation_method='scripts/v083_audit.py and scripts/v083_publication.py',
                    approved_wording=statement, required_qualification=limitation,
                    claim_verification_status='VERIFIED_WITH_QUALIFICATION', final_disposition='RETAIN_WITH_QUALIFICATION')
        # Preserve the actual historical registry schema.
        claims.append({k:item[k] for k in claims[0]})
    csv_write(PAPER/'MANUSCRIPT_CLAIM_REGISTRY.csv', claims)


def main():
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    rows, result = comparison()
    historical_figures()
    example, figure = figure_multiresolution(rows)
    decks(result)
    registries(example, figure)
    v080_build.PAPER, v080_build.RUN = PAPER, RUN
    v080_build.compile_documents()


if __name__ == '__main__':
    main()
