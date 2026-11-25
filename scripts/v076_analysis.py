"""Conversation-level estimands with shared outcomes and exact matched inference."""
import argparse
from itertools import product
import math
from statistics import mean, median, stdev

from scripts.v070_protocol import read, sha, write
from scripts.v076_cohorts import FINAL, assert_final_seal
from scripts.v076_design import target_scores
from scripts.v076_evaluation import HELDOUT
from scripts.v076_protocol import RUN, SEEDS, TARGETS, now
from scripts.v076_trials import ASSIGNMENT, CONVENTIONAL, REGISTERED, trial_path

ANALYSIS = RUN / 'analysis/MEASURED_RESULTS.json'


def weighted_effect(pairs):
    if not pairs:
        return None
    strata = {t: [row['effect'] for row in pairs if row['target'] == t] for t in sorted({row['target'] for row in pairs})}
    return mean(mean(values) for values in strata.values())


def matched_summary(pairs):
    if not pairs:
        return {'pairs': 0, 'mean_effect': None, 'exact_two_sided_p': None}
    effects = [row['effect'] for row in pairs]
    observed = weighted_effect(pairs)
    counts = {t: sum(row['target'] == t for row in pairs) for t in {row['target'] for row in pairs}}
    terms = [r['effect'] / counts[r['target']] / len(counts) for r in pairs]
    extreme = sum(abs(math.fsum(x * s for x, s in zip(terms, signs))) >= abs(observed) - 1e-12
                  for signs in product((-1, 1), repeat=len(terms)))
    return {'pairs': len(effects), 'mean_effect': observed, 'median_effect': median(effects),
        'between_pair_SD': stdev(effects) if len(effects) >= 2 else None,
        'exact_two_sided_p': extreme / (2 ** len(effects)),
        'IF_favoring': sum(x > 1e-12 for x in effects), 'NF_favoring': sum(x < -1e-12 for x in effects),
        'ties': sum(abs(x) <= 1e-12 for x in effects),
        'leave_one_pair_out': {r['pair_id']: weighted_effect(pairs[:index] + pairs[index + 1:])
                               for index, r in enumerate(pairs)}}


def holdout_scores(configs, target, cap, cohorts, seeds):
    result = []
    for config in configs:
        name = config or 'INVALID_DECISION'
        cohort = cohorts[name]
        attempts = [row for row in cohort['attempts'] if row['seed'] in seeds]
        if len(attempts) != len(seeds):
            raise ValueError(f'Incomplete registered held-out cohort for {name}')
        scores = target_scores([row['apparent_modulus_MPa'] for row in attempts], TARGETS[target], cap)
        scores['structurally_feasible'] = sum(r['structural_feasible'] for r in attempts)
        scores['exact_composition'] = sum(r['exact_composition'] for r in attempts)
        result.append(scores)
    return result


def summarize(trajectories, pairs, cohorts, cap, seeds, strict=False):
    by_trial = {}
    scores_for_catalog = {t: {name: holdout_scores([name], t, cap, cohorts, seeds)[0]['mean_loss']
                         for name in cohorts if name != 'INVALID_DECISION'} for t in TARGETS}
    for row in trajectories:
        choices = row['configurations']
        scores = holdout_scores(choices, row['target'], cap, cohorts, seeds)
        loss = [score['mean_loss'] for score in scores]
        result = dict(row, heldout_scores=scores, heldout_losses=loss, improvement=loss[0] - loss[-1],
                      repetition=choices[1] == choices[0] or choices[-1] in choices[:2],
                      final_was_queried=choices[-1] is not None and choices[-1] in choices[:2],
                      observed_catalog_regret=loss[-1] - min(scores_for_catalog[row['target']].values()))
        by_trial[(row['method'], row['trial_id'])] = result
    effects = []
    for pair in pairs:
        a = by_trial[('IF', pair['IF'])]
        b = by_trial[('NF', pair['NF'])]
        if strict and not (a['strict'] and b['strict']):
            continue
        effects.append({**pair, 'effect': a['improvement'] - b['improvement'],
                        'final_loss_advantage_IF': b['heldout_losses'][-1] - a['heldout_losses'][-1],
                        'IF_improvement': a['improvement'], 'NF_improvement': b['improvement']})
    by_stratum = {}
    for target in TARGETS:
        by_stratum[target] = {}
        for method in ('IF', 'NF', 'random', 'model_based'):
            rows = [r for (arm, _), r in by_trial.items() if arm == method and r['target'] == target]
            if rows:
                by_stratum[target][method] = {
                    'trajectories': len(rows), 'unique_final_configurations': len({r['configurations'][-1] for r in rows}),
                    'mean_final_loss': mean(r['heldout_losses'][-1] for r in rows),
                    'mean_improvement': mean(r['improvement'] for r in rows),
                    'mean_observed_catalog_regret': mean(r['observed_catalog_regret'] for r in rows),
                    'mean_all_attempt_final_hits': {str(band): mean(
                        r['heldout_scores'][-1]['all_attempt_hit_rates'][str(band)] for r in rows)
                        for band in (.01, .02)}}
    return {'cap': cap, 'cohort_seed_count': len(seeds), 'strict_pair_sample': strict,
            'trajectories': list(by_trial.values()), 'pairs': effects, 'overall': matched_summary(effects),
            'by_target': {t: matched_summary([r for r in effects if r['target'] == t]) for t in TARGETS},
            'methods_by_target': by_stratum,
            'observed_catalog_min': {t: min(rows.items(), key=lambda item: (item[1], item[0]))
                                    for t, rows in scores_for_catalog.items()}}


def observed_trajectories():
    reg = read(REGISTERED)
    assignment = read(ASSIGNMENT)
    decisions = read(FINAL)['llm_decisions']
    outcomes = {trial: [row['configuration_id'] for row in decisions if row['trial'] == trial]
                for trial in reg['initial_order']}
    trials = []
    for trial, choices in outcomes.items():
        receipts = [read(trial_path(trial, f'DECISION_{turn}.json')) for turn in (1, 2, 3)]
        settings = [(row['metadata'].get('visible_model'), row['metadata'].get('visible_effort'))
                    for row in receipts]
        lapse = [row for row in receipts if row['metadata'].get('deviation')]
        queries = [read(trial_path(trial, f'PRIVATE_QUERY_{turn}.json')) for turn in (1, 2)]
        target = reg['trials_in_initial_submission_order'][trial]
        trials.append({'trial_id': trial, 'target': target, 'method': assignment['arms'][trial],
            'configurations': choices, 'strict': not lapse and len(set(settings)) == 1,
            'observed_visible_settings': settings, 'decision_status': [row['status'] for row in receipts],
            'rationales': [row['decision']['rationale'] if row['decision'] else None for row in receipts],
            'logical_queries': sum(row['logical_queries'] for row in queries),
            'development_losses': [row['scores'][target]['0.1']['mean_loss'] for row in queries],
            'development_cache_hits': sum(row['cached_realization_requests'] for row in queries)})
    for row in read(CONVENTIONAL)['trials']:
        trials.append({key: row[key] for key in ('method', 'target', 'trial_id', 'configurations', 'logical_queries')}
            | {'development_losses': list(row['observed_losses'].values()),
               'development_cache_hits': sum(q['cached_realization_requests'] for q in row['development_queries'])})
    return trials


def analyze():
    assert_final_seal()
    full = read(HELDOUT)
    if full['frozen_decisions_sha256'] != sha(FINAL):
        raise ValueError('Held-out attribution does not match the frozen decisions')
    cohort = full['heldout_cohorts']
    trajectories = observed_trajectories()
    pairs = read(ASSIGNMENT)['pairs']
    seeds = SEEDS['heldout']
    primary = summarize(trajectories, pairs, cohort, .10, seeds)
    by_cap = {str(cap): summarize(trajectories, pairs, cohort, cap, seeds) for cap in (.05, .20)}
    strict = summarize(trajectories, pairs, cohort, .10, seeds, strict=True)
    cohort_loo = {seed: summarize(trajectories, pairs, cohort, .10, [x for x in seeds if x != seed])['overall']
                  for seed in seeds}
    write(ANALYSIS, {'heldout_source_sha256': sha(HELDOUT), 'analysis_utc': now(),
          'complete_catalog_attempted': full['complete_catalog_attempted'], 'primary': primary,
          'sensitivity_by_cap': by_cap, 'strict_compliance': strict, 'leave_one_seed_out': cohort_loo,
          'inference_unit': 'Randomized LLM conversation, analyzed within matched pair and target. Generator seed outcomes are reused across trajectories.'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    analyze()
