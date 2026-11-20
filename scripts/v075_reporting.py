"""Render v0.7.5 findings from committed assignment and measured outcomes."""
import argparse
from collections import Counter
from statistics import mean, median

import matplotlib.pyplot as plt

from scripts.v070_protocol import read, sha, write
from scripts.v073_analysis import csv_table
from scripts.v075_protocol import DOC, REPO, RUN, TRIALS, now
from scripts.v075_trials import ASSIGNMENT, FROZEN

ARTIFACT = '../../experiments/pipeline_v0.7.5/run_001'
OUTPUT = RUN / 'script_level_analysis'
COLORS = {'IF': '#176b87', 'NF': '#a4461f'}


def pct(value):
    return '—' if value is None else f'{100 * value:.3f}'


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


def final_figures(script_rows, pairs, meshes):
    figures = RUN / 'figures'
    panels = []
    fig, axes = plt.subplots(1, 2, figsize=(9, 5), sharey=True, layout='constrained')
    for arm, ax in zip(('IF', 'NF'), axes):
        for row in script_rows:
            if row['arm'] != arm:
                continue
            values = [row[version]['loss'] * 100 for version in ('initial', 'revised')]
            ax.plot([0, 1], values, 'o-', alpha=.72, color=COLORS[arm], linewidth=1.25)
            ax.annotate(row['trial_id'][-3:], (1, values[1]), xytext=(5, 0),
                        textcoords='offset points', fontsize=8)
        ax.set(title=arm, xticks=[0, 1], xticklabels=['Initial', 'Revision'], xlim=(-.2, 1.27))
        ax.grid(axis='y', alpha=.23)
    axes[0].set_ylabel('Mean six-attempt loss (%)')
    fig.suptitle('P3 held-out target loss by conversation')
    panels.append(figures / 'P3_HELDOUT_INITIAL_REVISED_LOSS.png')
    fig.savefig(panels[-1], dpi=175)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 4.6), layout='constrained')
    for i, row in enumerate(pairs):
        values = [row[f'{arm}_improvement'] * 100 for arm in ('IF', 'NF')]
        ax.plot(values, [i, i], '-', color='#8c8c8c', alpha=.75, zorder=1)
        for arm, value in zip(('IF', 'NF'), values):
            ax.scatter(value, i, color=COLORS[arm], zorder=2, label=arm if i == 0 else None)
    ax.axvline(0, linestyle='--', color='#606060', linewidth=1)
    ax.set(yticks=range(len(pairs)), yticklabels=[r['pair_id'] for r in pairs],
           xlabel='Initial loss minus revised loss (percentage points)',
           title='Within-conversation improvement by randomized pair')
    ax.legend()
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
    count_all_valid = sum(row['initial']['feasible'] == 6 for row in scripts)
    count_revised_valid = sum(row['revised']['feasible'] == 6 for row in scripts)
    md('V0_7_5_HELDOUT_RESULTS.md',
       ['Conversation', 'Arm', 'Initial feasible', 'Initial accepted/hits', 'Initial loss (%)',
        'Revision feasible', 'Revision accepted/hits', 'Revision loss (%)'],
       [[r['trial_id'], r['arm'], r['initial']['feasible'],
         f'{r["initial"]["accepted"]}/{r["initial"]["target_hits"]}', pct(r['initial']['loss']),
         r['revised']['feasible'], f'{r["revised"]["accepted"]}/{r["revised"]["target_hits"]}',
         pct(r['revised']['loss'])] for r in scripts],
       f"""# Held-out P3 outcomes

All 144 registered H1 attempts were accounted for. {generated} returned usable arrays and
{exact} had exact composition. The morphology gate accepted {feasible}, and native mechanics
accepted {accepted}. The six-seed morphology criterion passed for {count_all_valid} initial
and {count_revised_valid} revised
generators. There were {hit} accepted target-band hits. H1 mechanical dispositions were
{', '.join(f'{name} ({n})' for name, n in sorted(states.items()))}.
""",
       f"""Each script has six registered slots. The loss averages capped absolute target errors
and registered failures across all six. The target-band comparison uses 1607.2–1672.8 MPa.

[Attempt table]({ARTIFACT}/script_level_analysis/HELDOUT_ATTEMPTS.csv) ·
[Native curves]({ARTIFACT}/script_level_analysis/NATIVE_CURVES.csv) ·
[Initial and revised target loss]({ARTIFACT}/figures/{panels[0].name})
""")
    effect = paired['mean']
    final_loss = {arm: mean(r['revised']['loss'] for r in scripts if r['arm'] == arm)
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

The same three registered seeds were eligible for H2 in every script version. {len(supported)} of
72 refinement slots had accepted measurements on both meshes. Median and maximum relative modulus
shifts were {pct(median(shifts) if shifts else None)}% and {pct(max(shifts, default=None))}%.
Target-hit status changed for {changes} of the specimens with both results. The all-attempt
improvement direction matched for {direction_count} of 12 conversations on the fixed subset.
The paired feedback contrast was {pct(mesh_effect['H1'])} pp on H1 and {pct(mesh_effect['H2'])} pp on H2.
""",
       f"""Independent readbacks qualify each accepted level. The magnitude of the H1-to-H2 contrast
change was {pct(abs(mesh_effect['H2'] - mesh_effect['H1']))} pp. Two levels characterize the
observed numerical sensitivity for the fixed subset. An asymptotic convergence rate remains unknown.

[Specimen-level mesh table]({ARTIFACT}/script_level_analysis/MESH_CONFIRMATION.csv)
""" + (f' · [Mesh plot]({ARTIFACT}/figures/{panels[2].name})' if len(panels) > 2 else ''))
    scenarios = [(f'{float(k):.0%} failure penalty', v) for k, v in sensitivity['penalty'].items()]
    scenarios += [('Accepted-only uncapped', sensitivity['uncapped_accepted_only']),
                  ('Strict registered turns', sensitivity['strict_counts'])]
    scenarios += [(f'Fixed subset {k}', v) for k, v in sensitivity['fixed_H1_H2_subset'].items()]
    omit = [(row['excluded_trial'], row['matched_pairs']['mean'])
            for row in sensitivity['leave_one_conversation_out']]
    signs = {value > 0 for _, value in omit if value is not None}
    md('V0_7_5_SENSITIVITY_ANALYSIS.md',
       ['Analysis', 'Complete pairs', 'Matched IF minus NF (pp)'],
       [[label, data['matched_pairs']['paired_n'], pct(data['matched_pairs']['mean'])]
        for label, data in scenarios] + [[f'Exclude {trial}', 5, pct(value)] for trial, value in omit],
       """# Sensitivity of the feedback contrast

The primary estimate includes all randomized conversations and all six attempted seeds per script.
Each sensitivity estimate applies its stated penalty, eligibility condition or mesh subset.
""",
       f"""Leave-one-conversation-out contrasts {'include both positive and nonpositive estimates' if len(signs) > 1 else 'remain on the same side of zero'}.
Accepted-only analyses condition on successful native evaluation. The fixed H1/H2 comparison
uses the same registered seed subset. See the individual pair changes and context evidence before
interpreting any average as a feedback-specific effect.

[All sensitivity estimates]({ARTIFACT}/script_level_analysis/SENSITIVITY.json)
""")
    revisions = [r for r in frozen['responses'] if r['revision'] == 1]
    assert {r['trial_id'] for r in revisions} == set(TRIALS)
    csv_table(OUTPUT / 'REVISION_INVENTORY.csv', [{k: r.get(k) for k in (
        'trial_id', 'arm', 'chat_url', 'conversation_id', 'prompt_sha256', 'response_capture_sha256',
        'code_sha256', 'observed_user_turns', 'observed_assistant_turns', 'strict_turn_count',
        'observed_project_context')} for r in revisions])
    sources = ('PRIMARY_ANALYSIS.json', 'SENSITIVITY.json', 'HELDOUT_ATTEMPTS.json',
               'MESH_CONFIRMATION.json', 'H1_H2_IMPROVEMENT.json')
    write(OUTPUT / 'FIGURE_PROVENANCE.json', {'created_utc': now(), 'frozen_sha256': sha(FROZEN),
          'sources': {name: sha(OUTPUT / name) for name in sources},
          'figures': {p.relative_to(REPO).as_posix(): sha(p) for p in panels}})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assignment-only', action='store_true')
    args = parser.parse_args()
    assignment_report()
    if not args.assignment_only:
        final_report()
