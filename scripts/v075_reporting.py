"""Render v0.7.5 findings from committed assignment and measured outcomes."""
import argparse
from collections import Counter
from statistics import mean, median

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from PIL import Image

from scripts.v070_protocol import read, sha, write
from scripts.v073_analysis import csv_table
from scripts.v075_execute import STRUCTURES, verify_structure_freeze
from scripts.v075_protocol import DOC, REPO, RUN, TRIALS, now
from scripts.v075_trials import ASSIGNMENT, FROZEN

ARTIFACT = '../../experiments/pipeline_v0.7.5/run_001'
OUTPUT = RUN / 'script_level_analysis'
COLORS = {'IF': '#176b87', 'NF': '#a4461f'}


def pct(value):
    return '—' if value is None else f'{100 * value:.3f}'


def number(value):
    return '—' if value is None else f'{value:.3f}'


def md(filename, headings, rows, before, after):
    parts = [before.strip(), '', '| ' + ' | '.join(headings) + ' |',
             '| ' + ' | '.join('---' for _ in headings) + ' |']
    parts.extend('| ' + ' | '.join(map(str, row)) + ' |' for row in rows)
    parts.extend(['', after.strip(), ''])
    (DOC / filename).write_text('\n'.join(parts), encoding='utf-8', newline='\n')


def assignment_report():
    allocation = read(ASSIGNMENT)
    pretreatment = RUN / 'assignment/PRETREATMENT_FROZEN.json'
    assert sha(pretreatment) == allocation['pretreatment_sha256']
    rows = []
    for pair in allocation['pairs']:
        members = {row['trial_id']: row for row in pair['pretreatment_members']}
        row = {k: v for k, v in pair.items() if k != 'pretreatment_members'}
        for arm in ('IF', 'NF'):
            member = members[pair[arm]]
            for key in ('initial_mean_target_error', 'feasible', 'mechanically_accepted'):
                row[f'{arm}_{key}'] = member[key]
        rows.append(row)
    csv_table(RUN / 'assignment/MATCHED_ASSIGNMENT.csv', rows)
    balance = allocation['balance']
    md('V0_7_5_MATCHED_ASSIGNMENT.md',
       ['Pair', 'IF', 'IF error (%)', 'IF feasible/accepted', 'NF', 'NF error (%)', 'NF feasible/accepted'],
       [[r['pair_id'], r['IF'], pct(r['IF_initial_mean_target_error']),
         f'{r["IF_feasible"]}/{r["IF_mechanically_accepted"]}', r['NF'],
         pct(r['NF_initial_mean_target_error']), f'{r["NF_feasible"]}/{r["NF_mechanically_accepted"]}']
        for r in rows],
       f"""# Matched assignment

The registered sorter used only the three initial development attempts per conversation. It ranked
missing accepted mechanical means last, followed by ascending mean absolute relative target error,
descending feasibility count, descending native acceptance count and trial ID. The adjacent ranks
formed six pairs. One PCG64 draw per pair with seed {allocation['seed']} selected the IF member.
""",
       f"""Available development mean target error was {pct(balance['IF']['mean_available_target_error'])}%
for IF and {pct(balance['NF']['mean_available_target_error'])}% for NF. Missing error counts were
{balance['IF']['missing_baseline_errors']} and {balance['NF']['missing_baseline_errors']}, respectively.
The development observations determine pairing and the IF feedback. They do not contribute to the
held-out endpoint.

[Allocation and random draws]({ARTIFACT}/assignment/MATCHED_ASSIGNMENT_FROZEN.json) ·
[Pretreatment measurements]({ARTIFACT}/assignment/PRETREATMENT_FROZEN.json)
""")


def structural_figure():
    frozen = verify_structure_freeze()
    assignment = read(ASSIGNMENT)['arms']
    seed = read(RUN / 'protocol/EVALUATOR_ONLY_SEEDS.json')['heldout'][0]
    fig = plt.figure(figsize=(15, 8.7), layout='constrained', facecolor='white')
    sources = {STRUCTURES.relative_to(REPO).as_posix(): sha(STRUCTURES)}
    for tile, trial in zip(fig.subfigures(3, 4).flat, TRIALS):
        tile.patch.set_facecolor('#f4f6f8')
        tile.suptitle(f'{trial}  |  {assignment[trial]}', color='#263c56', fontsize=11, weight='bold')
        for revision, axis in enumerate(tile.subplots(1, 2)):
            folder = RUN / 'structures' / trial / f'r{revision}/heldout'
            path = folder / f'seed_{seed}.json'
            relative = path.relative_to(REPO).as_posix()
            sources[relative] = frozen['files'][relative]
            row = read(path)
            axis.set_title(('Initial', 'Revised')[revision], fontsize=8, color='#425568')
            axis.set_box_aspect(1)
            axis.axis('off')
            if row['status'] == 'GENERATED':
                png = path.with_suffix('.png')
                relative = png.relative_to(REPO).as_posix()
                sources[relative] = frozen['files'][relative]
                with Image.open(png) as source:
                    axis.imshow(source.convert('RGB'), interpolation='nearest')
            else:
                message = {'CODE_AUDIT_FAILED': 'Source audit\nfailed',
                    'EXECUTION_ERROR': 'Construction\nfailed'}.get(row['status'], row['status'])
                axis.text(.5, .5, message, transform=axis.transAxes, va='center', ha='center',
                          color='#544638', fontsize=9)
    fig.suptitle(f'P3 held-out geometry  |  Fixed seed {seed} for every generator',
                 fontsize=17, weight='bold', color='#263c56')
    fig.legend(handles=[Patch(facecolor='#2d4664', label='Matrix, label 1'),
                        Patch(facecolor='#ebaa37', label='Provisional reinforcement, label 5')],
               loc='outside lower center', ncols=2, frameon=False, fontsize=9)
    output = RUN / 'figures/P3_HELDOUT_FIXED_SEED_GEOMETRY.png'
    fig.savefig(output, dpi=165)
    plt.close(fig)
    write(RUN / 'figures/P3_HELDOUT_GEOMETRY_PROVENANCE.json', {'seed': seed, 'sources': sources,
          'figure': output.relative_to(REPO).as_posix(), 'figure_sha256': sha(output)})


def final_figures(script_rows, pairs, meshes):
    figures = RUN / 'figures'
    panels = []
    fig, axes = plt.subplots(1, 2, figsize=(9, 5), sharey=True, layout='constrained')
    for arm, ax in zip(('IF', 'NF'), axes):
        endpoints = []
        for row in script_rows:
            if row['arm'] != arm:
                continue
            values = [row[version]['loss'] * 100 for version in ('initial', 'revised')]
            ax.plot([0, 1], values, 'o-', alpha=.72, color=COLORS[arm], linewidth=1.25)
            endpoints.append((values[1], row['trial_id'][-3:]))
        label_height = -.55
        for value, label in sorted(endpoints):
            label_height = max(value, label_height + .44)
            ax.annotate(label, (1, value), xytext=(1.13, label_height), va='center',
                        fontsize=8, color=COLORS[arm],
                        arrowprops={'arrowstyle': '-', 'color': COLORS[arm], 'linewidth': .55})
        ax.set(title={'IF': 'Informative feedback', 'NF': 'Control'}[arm], xticks=[0, 1],
               xticklabels=['Initial', 'Revision'], xlim=(-.2, 1.34))
        ax.grid(axis='y', alpha=.23)
    axes[0].set_ylabel('Mean six-attempt loss (%)')
    fig.suptitle('P3 held-out target loss by conversation')
    panels.append(figures / 'P3_HELDOUT_INITIAL_REVISED_LOSS.png')
    fig.savefig(panels[-1], dpi=175)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 4.6), layout='constrained')
    for i, row in enumerate(pairs):
        values = [row[f'{arm}_improvement'] * 100 for arm in ('IF', 'NF')]
        positions = [i - .08, i + .08]
        ax.plot(values, positions, '-', color='#8c8c8c', alpha=.75, zorder=1)
        for arm, value, position in zip(('IF', 'NF'), values, positions):
            ax.scatter(value, position, color=COLORS[arm], zorder=2, label=arm if i == 0 else None)
    ax.axvline(0, linestyle='--', color='#606060', linewidth=1)
    ax.set(yticks=range(len(pairs)), yticklabels=[r['pair_id'] for r in pairs],
           xlabel='Initial loss minus revised loss (percentage points)',
           title='Within-conversation improvement by randomized pair')
    ax.legend(loc='upper right')
    ax.invert_yaxis()
    panels.append(figures / 'P3_MATCHED_PAIR_IMPROVEMENT.png')
    fig.savefig(panels[-1], dpi=175)
    plt.close(fig)

    measured = [r for r in meshes if r['H1_MPa'] is not None and r['H2_MPa'] is not None]
    if measured:
        fig, ax = plt.subplots(figsize=(7, 5.5), layout='constrained')
        xs = [r['H1_MPa'] for r in measured]
        ys = [r['H2_MPa'] for r in measured]
        lo, hi = min(xs + ys), max(xs + ys)
        ax.plot([lo, hi], [lo, hi], linestyle='--', color='#606060', label='Equal apparent modulus')
        for r in (0, 1):
            rows = [m for m in measured if m['revision'] == r]
            ax.scatter([m['H1_MPa'] for m in rows], [m['H2_MPa'] for m in rows],
                       alpha=.75, s=27, label=('Initial', 'Revision')[r])
        ax.set(xlabel='H1 apparent modulus (MPa)', ylabel='H2 apparent modulus (MPa)',
               title='Same-specimen H1 and H2 numerical sensitivity')
        ax.set_aspect('equal', adjustable='box')
        ax.legend()
        panels.append(figures / 'P3_HELDOUT_H1_H2.png')
        fig.savefig(panels[-1], dpi=175)
        plt.close(fig)
    return panels


def final_report():
    primary = read(OUTPUT / 'PRIMARY_ANALYSIS.json')
    sensitivity = read(OUTPUT / 'SENSITIVITY.json')
    attempts = read(OUTPUT / 'HELDOUT_ATTEMPTS.json')
    meshes = read(OUTPUT / 'MESH_CONFIRMATION.json')
    deltas = read(OUTPUT / 'H1_H2_IMPROVEMENT.json')
    diagnostics = read(OUTPUT / 'STRUCTURAL_DIAGNOSTICS.json')
    frozen = read(FROZEN)
    scripts = primary['script_rows']
    paired = primary['matched_pairs']
    pairs = paired['pairs']
    assert len(scripts) == 12 and len(pairs) == 6
    assert Counter(r['mesh_level'] for r in attempts) == {1: 144, 2: 72}
    panels = final_figures(scripts, pairs, meshes)
    rows = [r for r in attempts if r['mesh_level'] == 1]
    generated = sum(r['generation_status'] == 'GENERATED' for r in rows)
    states = Counter(r['status'] for r in rows)
    accepted = sum(r['mechanical_accepted'] for r in rows)
    exact = sum(r['exact_composition'] for r in rows)
    feasible = sum(r['structural_feasible'] for r in rows)
    hit = sum(r['target_hit'] is True for r in rows)
    qualified = Counter(r['revision'] for r in diagnostics if r['fully_qualified_generator'])
    diverse = Counter(r['revision'] for r in diagnostics if r['diversity']['passed'])
    generation_status = Counter(r['generation_status'] for r in rows)
    md('V0_7_5_HELDOUT_RESULTS.md',
       ['Conversation', 'Arm', 'Initial feasible', 'Initial accepted/hits', 'Initial loss (%)',
        'Revision feasible', 'Revision accepted/hits', 'Revision loss (%)', 'Improvement (pp)'],
       [[r['trial_id'], r['arm'], r['initial']['feasible'],
         f'{r["initial"]["accepted"]}/{r["initial"]["target_hits"]}', pct(r['initial']['loss']),
         r['revised']['feasible'], f'{r["revised"]["accepted"]}/{r["revised"]["target_hits"]}',
         pct(r['revised']['loss']), pct(r['improvement'])] for r in scripts],
       f"""# Held-out P3 outcomes

All 144 registered H1 attempts were accounted for. {generated} returned arrays with the
registered shape, dtype and labels. {exact} had exact composition. The morphology gate
accepted {feasible}, and native mechanics accepted {accepted}. Full six-output qualifications
including diversity were {qualified[0]} initial and {qualified[1]} revised generators.
The diversity check passed for {diverse[0]} initial and {diverse[1]} revised generators.
There were {hit} accepted target-band hits. Generation dispositions were
{', '.join(f'{name} ({n})' for name, n in sorted(generation_status.items()))}.
H1 mechanical dispositions were
{', '.join(f'{name} ({n})' for name, n in sorted(states.items()))}.
""",
       f"""Each script has six registered slots. The loss averages capped absolute target errors
and registered failures across all six. The target-band comparison uses 1607.2–1672.8 MPa.

[Attempt table]({ARTIFACT}/script_level_analysis/HELDOUT_ATTEMPTS.csv) ·
[Native curves]({ARTIFACT}/script_level_analysis/NATIVE_CURVES.csv) ·
[Diversity and timing by generator]({ARTIFACT}/script_level_analysis/STRUCTURAL_DIAGNOSTICS.csv) ·
[Measured descriptor changes]({ARTIFACT}/script_level_analysis/MORPHOLOGY_CHANGE.csv) ·
[Initial and revised target loss]({ARTIFACT}/figures/{panels[0].name})

Descriptor means use available generated arrays with defined measurements. Generation times
cover the first call and include its internal search. Internal candidate counts were unavailable
from the registered output interface. Source and per-attempt files preserve the observable failures.
""")
    modulus_rows = [[r['trial_id'], r['arm'],
        *[value for version in ('initial', 'revised') for value in (
            number(r[version]['mean_modulus_MPa']), number(r[version]['sample_SD_MPa']),
            pct(r[version]['conditional_error']), r[version]['unaccepted'])]] for r in scripts]
    held_path = DOC / 'V0_7_5_HELDOUT_RESULTS.md'
    modulus_head = ['Conversation', 'Arm']
    for version in ('Initial', 'Revised'):
        modulus_head.extend(f'{version} {label}' for label in (
            'mean (MPa)', 'SD (MPa)', 'accepted-only error (%)', 'unaccepted'))
    modulus_lines = ['## Per-generator mechanical results', '',
        '| ' + ' | '.join(modulus_head) + ' |',
        '| ' + ' | '.join('---' for _ in modulus_head) + ' |']
    modulus_lines.extend('| ' + ' | '.join(map(str, row)) + ' |' for row in modulus_rows)
    with held_path.open('a', encoding='utf-8', newline='\n') as report:
        report.write('\n' + '\n'.join(modulus_lines) + '\n')
    effect = paired['mean']
    final_loss = {arm: mean(r['revised']['loss'] for r in scripts if r['arm'] == arm)
                  for arm in ('IF', 'NF')}
    initial_loss = {arm: mean(r['initial']['loss'] for r in scripts if r['arm'] == arm)
                    for arm in ('IF', 'NF')}
    improves = primary['unweighted_conversations']['means']
    md('V0_7_5_FEEDBACK_EFFECT_ANALYSIS.md',
       ['Pair', 'IF', 'IF improvement (pp)', 'NF', 'NF improvement (pp)', 'IF minus NF (pp)'],
       [[r['pair_id'], r['IF'], pct(r['IF_improvement']), r['NF'], pct(r['NF_improvement']),
         pct(r['pair_effect'])] for r in pairs],
       f"""# Mechanical feedback effect

The mean matched IF-minus-NF improvement was {pct(effect)} percentage points. Mean improvement
was {pct(improves['IF'])} pp for IF and {pct(improves['NF'])} pp for NF. Of six pairs,
{paired['favor_IF']} favored IF, {paired['favor_NF']} favored NF and {paired['ties']} tied.
Mean initial loss was {pct(initial_loss['IF'])}% for IF and {pct(initial_loss['NF'])}% for NF.
Mean final loss was {pct(final_loss['IF'])}% for IF and {pct(final_loss['NF'])}% for NF.
""",
       f"""The pair-effect median was {pct(paired['median'])} pp and sample SD was
{pct(paired['sample_SD'])} pp. The exploratory two-sided sign-flip p-value across the
64 possible pair assignments was {paired['exploratory_exact_two_sided_p']:.5f}. The randomization
interpretation assumes no interference and uses six pairs. Account context and backend routing
are incompletely observed, and these finite models provide no physical-material validation.

[Paired effect table]({ARTIFACT}/script_level_analysis/MATCHED_PAIR_OUTCOMES.csv) ·
[Pair plot]({ARTIFACT}/figures/{panels[1].name}) · [Sensitivity checks](V0_7_5_SENSITIVITY_ANALYSIS.md)
""")
    supported = [r for r in meshes if r['relative_modulus_shift'] is not None]
    shifts = [r['relative_modulus_shift'] for r in supported]
    changes = sum(r['H1_hit'] != r['H2_hit'] for r in supported)
    direction_count = sum(r['same_direction'] for r in deltas)
    mesh_effect = {k: v['matched_pairs']['mean'] for k, v in sensitivity['fixed_H1_H2_subset'].items()}
    md('V0_7_5_MESH_CONFIRMATION.md',
       ['Conversation', 'H1 subset improvement (pp)', 'H2 subset improvement (pp)', 'Direction retained'],
       [[r['trial_id'], pct(r['H1_refined_subset_improvement']), pct(r['H2_refined_subset_improvement']),
         'Yes' if r['same_direction'] else 'No'] for r in deltas],
       f"""# Mesh confirmation

H2 used the same three fixed seed slots for every script version and required eligible geometry.
H1 used one element per pixel and H2 used four, preserving the categorical interfaces and phase
areas. {len(supported)} of 72 refinement slots had accepted measurements on both meshes.
Median and maximum relative modulus
shifts were {pct(median(shifts) if shifts else None)}% and {pct(max(shifts, default=None))}%.
Target-hit status changed for {changes} of the specimens with both results. The all-attempt
improvement direction matched for {direction_count} of 12 conversations on the fixed subset.
The paired feedback contrast was {pct(mesh_effect['H1'])} pp on H1 and {pct(mesh_effect['H2'])} pp on H2.
""",
       f"""Independent readbacks qualify each accepted level. The magnitude of the H1-to-H2 contrast
change was {pct(abs(mesh_effect['H2'] - mesh_effect['H1']))} pp. Two levels characterize the
observed numerical sensitivity for the fixed subset. An asymptotic convergence rate remains unknown.

[Specimen-level mesh table]({ARTIFACT}/script_level_analysis/MESH_CONFIRMATION.csv)""" +
       (f' · [Mesh plot]({ARTIFACT}/figures/{panels[2].name})' if len(panels) > 2 else ''))
    scenarios = [(f'{float(k):.0%} failure penalty', v) for k, v in sensitivity['penalty'].items()]
    scenarios += [('Accepted-only uncapped', sensitivity['uncapped_accepted_only']),
                  ('Strict registered turns', sensitivity['strict_counts'])]
    scenarios += [(f'Fixed subset {k}', v) for k, v in sensitivity['fixed_H1_H2_subset'].items()]
    omit = [(row['excluded_trial'], row['matched_pairs']['paired_n'],
             row['matched_pairs']['mean'], row['unweighted_conversations']['IF_minus_NF'])
            for row in sensitivity['leave_one_conversation_out']]
    signs = {value > 0 for _, _, value, _ in omit if value is not None}
    md('V0_7_5_SENSITIVITY_ANALYSIS.md',
       ['Analysis', 'Complete pairs', 'Matched IF minus NF (pp)', 'Unweighted arm contrast (pp)'],
       [[label, data['matched_pairs']['paired_n'], pct(data['matched_pairs']['mean']),
         pct(data['unweighted_conversations']['IF_minus_NF'])] for label, data in scenarios]
       + [[f'Exclude {trial}', n, pct(value), pct(arm_effect)] for trial, n, value, arm_effect in omit],
       """# Sensitivity of the feedback contrast

The primary estimate includes all randomized conversations and all six attempted seeds per script.
The 5%, 10% and 20% conventions use the same value for the accepted-error cap and for failed attempts.
The accepted-only matched estimate requires a measured result for both script versions of both
members of a pair. The two incomplete pairs therefore contribute only to the all-attempt analysis.
""",
       f"""Leave-one-conversation-out contrasts {'include both positive and nonpositive estimates' if len(signs) > 1 else 'remain on the same side of zero'}.
Accepted-only analyses condition on successful native evaluation. The fixed H1/H2 comparison
uses the same registered seed subset. See the individual pair changes and context evidence before
interpreting any average as a feedback-specific effect.

[All sensitivity estimates]({ARTIFACT}/script_level_analysis/SENSITIVITY.json)
""")
    revisions = [r for r in frozen['responses'] if r['revision'] == 1]
    assert {r['trial_id'] for r in revisions} == set(TRIALS)
    observed_context = read(RUN / 'audit/REVISION_CONTEXT_REOBSERVATION.json')['records']
    project_ids = {r['id'] for r in observed_context if '/g/' in r.get('sidebar', '')}
    revision_inventory = []
    for r in revisions:
        trial = RUN / 'llm_trials' / r['trial_id']
        first = read(trial / 'RECEIPT_r0.json')
        revision_inventory.append({**{k: r[k] for k in ('trial_id', 'arm', 'chat_url',
            'conversation_id', 'prompt_sha256', 'response_capture_sha256', 'code_sha256',
            'observed_user_turns', 'observed_assistant_turns', 'strict_turn_count')},
            'same_conversation_verified': first['conversation_id'] == r['conversation_id'],
            'project_scoped_at_submission': '/g/' in r['observed_chat_url'],
            'observed_project_membership_during_run': r['conversation_id'] in project_ids,
            'source_audit_passed': r['audit']['passed'], 'source_audit_failures': r['audit']['failures']})
    csv_table(OUTPUT / 'REVISION_INVENTORY.csv', revision_inventory)
    write(OUTPUT / 'REVISION_INVENTORY.json', revision_inventory)
    changes = []
    for row in scripts:
        initial, revised = row['initial'], row['revised']
        change = {'trial_id': row['trial_id'], 'arm': row['arm'],
            'all_attempt_improvement': row['improvement']}
        for metric in ('conditional_error', 'feasibility_rate', 'target_hit_rate',
                       'mean_modulus_MPa', 'sample_SD_MPa'):
            a, b = initial[metric], revised[metric]
            change[metric + '_revised_minus_initial'] = b - a if a is not None and b is not None else None
        changes.append(change)
    csv_table(OUTPUT / 'WITHIN_CONVERSATION_CHANGES.csv', changes)
    sources = ('PRIMARY_ANALYSIS.json', 'SENSITIVITY.json', 'HELDOUT_ATTEMPTS.json',
               'MESH_CONFIRMATION.json', 'H1_H2_IMPROVEMENT.json')
    write(OUTPUT / 'FIGURE_PROVENANCE.json', {'created_utc': now(), 'frozen_sha256': sha(FROZEN),
          'sources': {name: sha(OUTPUT / name) for name in sources},
          'figures': {p.relative_to(REPO).as_posix(): sha(p) for p in panels}})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--assignment-only', action='store_true')
    group.add_argument('--geometry-only', action='store_true')
    args = parser.parse_args()
    if args.geometry_only:
        structural_figure()
    elif args.assignment_only:
        assignment_report()
    else:
        final_report()
