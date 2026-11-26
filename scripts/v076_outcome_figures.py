"""Plot actual decision trajectories and measured catalog outcomes after the hold-out release."""
from statistics import mean

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np

from scripts.v070_protocol import read, write
from scripts.v076_analysis import ANALYSIS
from scripts.v076_catalog import CATALOG
from scripts.v076_evaluation import HELDOUT
from scripts.v076_native_report import FIG, PALETTE, figure
from scripts.v076_protocol import TARGETS, V075

METHODS = ('IF', 'NF', 'random', 'model_based')
METHOD_LABEL = ('LLM-IF', 'LLM-NF', 'Random search', 'Model-based')


def schematic():
    fig, ax = plt.subplots(figsize=(12, 4.0), layout='constrained')
    ax.set(xlim=(0, 12), ylim=(0, 4))
    ax.axis('off')
    stages = [(1.35, 2.05, 'Fixed P3 generator\nand geometry-only\ncatalog'),
              (4.00, 2.8, '24 standalone chats\nCommon initial choice\nMatched randomization'),
              (4.00, 1.25, 'Conventional controls\nRandom and model-based\nMatched starts'),
              (7.10, 3.15, 'LLM-IF\nGeometry + native H2'),
              (7.10, 2.22, 'LLM-NF\nGeometry only'),
              (7.10, 1.25, 'Two development\nqueries per trajectory'),
              (10.53, 2.15, 'Freeze final choices\nEvaluate on independent\nheld-out realizations')]
    for x, y, label in stages:
        width = 2.42 if x < 5 else 2.60
        panel = FancyBboxPatch((x - width / 2, y - .36), width, .72, boxstyle='round,pad=0.04',
                               facecolor='#f0f4f4', edgecolor='#587578')
        ax.add_patch(panel)
        ax.text(x, y, label, ha='center', va='center', fontsize=9)
    for (a, b) in [((2.62, 2.16), (2.74, 2.8)), ((2.62, 1.93), (2.74, 1.25)),
                   ((5.25, 2.92), (5.73, 3.14)), ((5.25, 2.65), (5.73, 2.24)),
                   ((5.25, 1.25), (5.73, 1.25)), ((8.46, 3.11), (9.16, 2.41)),
                   ((8.46, 2.22), (9.16, 2.20)), ((8.46, 1.25), (9.16, 1.96))]:
        ax.annotate('', b, a, arrowprops={'arrowstyle': '-|>', 'color': '#516b6b', 'linewidth': 1})
    fig.suptitle('Controlled parametric inverse design · study schematic', fontsize=15)
    figure(fig, '01_study_framework_schematic')


def geometry_mechanics(cohorts):
    names = sorted(name for name in cohorts if name != 'INVALID_DECISION')
    values = {name: [r['apparent_modulus_MPa'] for r in cohorts[name]['attempts']
                    if r['apparent_modulus_MPa'] is not None] for name in names}
    cat = read(CATALOG)['entries']
    fig, axs = plt.subplots(1, 2, figsize=(11.5, 4.5), layout='constrained')
    columns = [('aspect', 'Calibration mean area-weighted aspect ratio'),
               ('vertical_alignment', 'Calibration mean vertical alignment')]
    for ax, (descriptor, description) in zip(axs, columns):
        for name in names:
            x = cat[name]['morphology_means'][descriptor]
            ax.scatter([x] * len(values[name]), values[name], color='#3d6970', s=16, alpha=.32)
            if values[name]:
                y = mean(values[name])
                ax.scatter(x, y, facecolor='white', edgecolor='#3d6970', zorder=4, s=32)
                ax.annotate(name, (x, y), xytext=(3, 5), textcoords='offset points', fontsize=7)
        ax.set(xlabel=description, ylabel='Held-out apparent H2 modulus (MPa)')
    fig.suptitle('Descriptive relationships across the fixed P3 catalog', fontsize=13)
    figure(fig, '03_structure_mechanics')
    fig, ax = plt.subplots(figsize=(9, 4.4), layout='constrained')
    for index, (name, v) in enumerate(values.items()):
        ax.scatter([index] * len(v), v, color='#263c59', s=22, alpha=.52)
        if v:
            ax.scatter(index, mean(v), facecolor='white', edgecolor='#263c59', zorder=4, s=55)
    for color, (t, target) in zip(PALETTE[1:3], TARGETS.items()):
        ax.axhspan(target * .98, target * 1.02, color=color, alpha=.08)
        ax.axhline(target, color=color, ls='--', lw=1, label=f'Target {t} · {target} MPa')
    ax.set(xticks=range(len(names)), xticklabels=names, ylabel='Apparent H2 modulus (MPa)',
           title='Registered targets and held-out outcomes by configuration')
    ax.legend(frameon=False, ncols=2)
    figure(fig, '04_targets_catalog')


def trajectories_and_benchmark(primary):
    rows = primary['trajectories']
    for style in ('trajectories', 'final'):
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), layout='constrained', sharey=True)
        for target, ax in zip(TARGETS, axes):
            for index, method in enumerate(METHODS):
                cohort = [r for r in rows if r['method'] == method and r['target'] == target]
                v = 100 * np.array([r['heldout_losses'] for r in cohort])
                if style == 'trajectories':
                    if len(v):
                        ax.plot(range(1, 4), v.T, alpha=.12, color=PALETTE[index])
                        ax.plot(range(1, 4), v.mean(axis=0), 'o-', lw=2, color=PALETTE[index], label=METHOD_LABEL[index])
                    ax.set(xticks=[1, 2, 3], xticklabels=['Initial', 'Second', 'Final'])
                elif len(v):
                    ax.scatter(index + np.linspace(-.13, .13, len(v)), v[:, -1], alpha=.65, color=PALETTE[index], s=21)
                    ax.scatter(index, v[:, -1].mean(), color='white', edgecolor=PALETTE[index], zorder=4, s=45)
            if style == 'final':
                ax.set_xticks(range(4), METHOD_LABEL, rotation=24, ha='right')
            ax.set_title(f'Target {target} ({TARGETS[target]} MPa)')
        axes[0].set_ylabel('Held-out capped target loss (%)')
        if style == 'trajectories':
            axes[1].legend(frameon=False, fontsize=8)
        fig.suptitle('Retrospective held-out scores along actual trajectories' if style == 'trajectories'
                     else 'Final held-out performance by registered trajectory')
        figure(fig, '05_sequential_trajectories' if style == 'trajectories' else '06_final_performance')
    fig, ax = plt.subplots(figsize=(8, 4), layout='constrained')
    for index, row in enumerate(primary['pairs']):
        ax.scatter(index, 100 * row['effect'], s=37, color=PALETTE[0 if row['target'] == 'A' else 2])
    ax.axhline(0, color='#666666', lw=.7)
    result = primary['overall']['mean_effect']
    if result is not None:
        ax.axhline(100 * result, ls='--', color='#a5432c', label='Equal-target mean')
        ax.legend(frameon=False)
    ax.set(xticks=range(len(primary['pairs'])), xticklabels=[row['pair_id'] for row in primary['pairs']],
           ylabel='IF minus NF improvement (percentage points)', title='Effects within randomized conversation pairs')
    figure(fig, '07_matched_feedback_effect')
    fig, axs = plt.subplots(2, 3, figsize=(12, 6.2), layout='constrained', sharey='col')
    for target, axes in zip(TARGETS, axs):
        for j, ax in enumerate(axes):
            summary = primary['methods_by_target'][target]
            statistics = [
                ('Final loss (%)', lambda row: 100 * row['mean_final_loss']),
                ('All-attempt 2% hit rate (%)', lambda row: 100 * row['mean_all_attempt_final_hits']['0.02']),
                ('Observed catalog regret (pp)', lambda row: 100 * row['mean_observed_catalog_regret'])]
            title, get = statistics[j]
            for k, method in enumerate(METHODS):
                if method in summary:
                    ax.bar(k, get(summary[method]), color=PALETTE[k])
            ax.set_title(f'Target {target} · {title}', fontsize=9)
            if j == 1:
                ax.set_ylim(0, 100)
            if target == 'B':
                ax.set_xticks(range(4), METHOD_LABEL, rotation=24, ha='right')
            else:
                ax.set_xticks([])
    fig.suptitle('Budget-matched optimizer comparison · shared finite catalog')
    figure(fig, '08_optimizer_comparison')


def historical_reliability(cohorts):
    prior = read(V075 / 'summary/MEASURED_RESULTS.json')['mechanics']
    measured = [row for name, cohort in cohorts.items() if name != 'INVALID_DECISION'
                for row in cohort['attempts']]
    attempted = len(measured)
    feasible = sum(row['structural_feasible'] for row in measured)
    fig, ax = plt.subplots(figsize=(8.1, 3.5), layout='constrained')
    names = ['v0.7.5 code revision · H1', 'v0.7.5 code revision · H2 subset',
             'v0.7.6 fixed catalog · evaluated H2']
    values = [(prior[mesh]['structurally_feasible'], prior[mesh]['slots']) for mesh in ('H1', 'H2')]
    values.append((feasible, attempted))
    for idx, (num, den) in enumerate(values):
        ax.barh(idx, 100 * num / den, color=PALETTE[idx])
        ax.text(100 * num / den - 1.2, idx, f'{num}/{den}', ha='right', va='center',
                color='white', weight='bold')
    ax.set(xlim=(0, 104), yticks=range(3), yticklabels=names,
           xlabel='Structurally feasible share of held-out attempts (%)',
           title='Historical comparison across different designs and cohorts')
    ax.invert_yaxis()
    figure(fig, '11_descriptive_historical_reliability')
    write(FIG / '11_descriptive_historical_reliability_DATA.json',
          {'comparison_design': 'Descriptive across separate experiments and seed cohorts',
           'groups': {name: {'passed': num, 'attempted': den}
                      for name, (num, den) in zip(names, values)}})


if __name__ == '__main__':
    result = read(ANALYSIS)
    cohorts = read(HELDOUT)['heldout_cohorts']
    geometry_mechanics(cohorts)
    trajectories_and_benchmark(result['primary'])
    historical_reliability(cohorts)
