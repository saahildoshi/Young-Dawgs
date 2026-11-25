"""Prospective target scoring, matching and budget-limited conventional design."""
from collections import defaultdict
import hashlib
import math
from statistics import mean, stdev

import numpy as np

from scripts.v070_protocol import read
from scripts.v076_catalog import CATALOG

PARAMETERS = ('aspect_scale', 'orientation_kappa', 'orientation_degrees', 'placement_field_scale')
GP = {'prior_loss': .05, 'signal_sd': .035, 'nugget_sd': .0025,
      'length_scale': .65, 'exploration': .70, 'random_root_seed': 76031,
      'exact_tie_round_decimals': 12}


def target_scores(values, target, cap=.10):
    if not values or not math.isfinite(target) or target <= 0 or not 0 < cap <= 1:
        raise ValueError('Invalid cohort, target, or cap')
    accepted = [e for e in values if e is not None]
    if any(not math.isfinite(e) or e <= 0 for e in accepted):
        raise ValueError('Unaccepted or invalid modulus')
    signed = [(e - target) / target if e is not None else None for e in values]
    absolute = [abs(error) if error is not None else None for error in signed]
    losses = [min(error, cap) if error is not None else cap for error in absolute]
    biases = [x for x in signed if x is not None]
    hits = {str(band): sum(target * (1 - band) - 1e-10 <= e <= target * (1 + band) + 1e-10
                           for e in accepted) for band in (.01, .02)}
    return {'attempted': len(values), 'accepted': len(accepted),
            'mean_loss': mean(losses), 'per_attempt_loss': losses,
            'signed_relative_error': signed, 'absolute_relative_error': absolute,
            'uncapped_mean_absolute_error': mean(map(abs, biases)) if biases else None,
            'mean_relative_bias': mean(biases) if biases else None,
            'mean_MPa': mean(accepted) if accepted else None,
            'sample_SD_MPa': stdev(accepted) if len(accepted) > 1 else None,
            'hits': hits, 'all_attempt_hit_rates': {k: n / len(values) for k, n in hits.items()},
            'accepted_only_hit_rates': {k: n / len(accepted) if accepted else None for k, n in hits.items()}}


def match_allocate(pre, targets, seed):
    """Exact initial design first, then sorted loss, structure failures and trial ID."""
    rng = np.random.Generator(np.random.PCG64(seed))
    pair_rows = []
    for target in sorted(targets):
        rows = {k: v for k, v in pre.items() if v['target'] == target}
        if not rows or len(rows) % 2:
            raise ValueError('Each target must have a nonempty even count')
        buckets = defaultdict(list)
        for trial, row in sorted(rows.items()):
            if row['configuration_id'] is not None:
                buckets[row['configuration_id']].append(trial)
        exact = []
        used = set()
        for _, ids in sorted(buckets.items()):
            for first, second in zip(ids[::2], ids[1::2]):
                exact.append((first, second, True))
                used.update((first, second))
        remaining = sorted(set(rows) - used, key=lambda trial: (
            rows[trial]['loss'], -rows[trial]['structural_feasible'], trial))
        closest = [(a, b, False) for a, b in zip(remaining[::2], remaining[1::2])]
        for index, (a, b, exact_match) in enumerate(exact + closest, 1):
            orient = int(rng.integers(0, 2))
            pair_rows.append({'target': target, 'pair_id': f'{target}{index:02d}',
                              'initial_configuration_match': exact_match,
                              'IF': (a, b)[orient], 'NF': (b, a)[orient]})
    return pair_rows


def parameter_features(catalog):
    """Use geometry-free controls with a doubled-angle orientation vector."""
    features = []
    for name in sorted(catalog):
        aspect, kappa, angle, field = (catalog[name]['parameters'][key] for key in PARAMETERS)
        rad = math.radians(angle * 2)
        features.append(((aspect - .90) / .30, kappa * math.cos(rad), kappa * math.sin(rad), field / 1.35))
    return np.asarray(features)


def posterior(catalog, observations):
    names = sorted(catalog)
    if not 1 <= len(observations) <= 2 or set(observations) - set(names):
        raise ValueError('Only the one or two queried catalog designs are permitted')
    x = parameter_features(catalog)
    squared = ((x[:, None, :] - x[None, :, :]) ** 2).sum(axis=2)
    kernel = GP['signal_sd'] ** 2 * np.exp(-squared / (2 * GP['length_scale'] ** 2))
    indices = [names.index(name) for name in observations]
    observed = np.asarray(list(observations.values()), dtype=float)
    if not np.isfinite(observed).all() or np.min(observed) < 0 or np.max(observed) > .10:
        raise ValueError('Invalid registered loss')
    cross = kernel[:, indices]
    cov = kernel[np.ix_(indices, indices)] + GP['nugget_sd'] ** 2 * np.eye(len(indices))
    mu = GP['prior_loss'] + cross @ np.linalg.solve(cov, observed - GP['prior_loss'])
    sd = np.sqrt(np.maximum(0, np.diag(kernel) - (cross * np.linalg.solve(cov, cross.T).T).sum(axis=1)))
    return dict(zip(names, zip(mu, sd)))


def local_rng(trial):
    digest = hashlib.sha256(f'{GP["random_root_seed"]}:{trial}'.encode()).digest()
    return np.random.Generator(np.random.PCG64(int.from_bytes(digest[:8], 'big')))


def trajectory(method, start, trial, query, catalog=None):
    """Call query exactly twice. Provide no catalog-wide observations or results."""
    if catalog is None:
        catalog = read(CATALOG)['entries']
    if start not in catalog or len(catalog) < 2 or method not in {'random', 'model_based'}:
        raise ValueError('Unknown method/start or insufficient catalog')
    first = query(start)
    remaining = sorted(set(catalog) - {start})
    if method == 'random':
        index = int(local_rng(trial).integers(len(remaining)))
        second = remaining[index]
    else:
        p = posterior(catalog, {start: first})
        second = min(remaining, key=lambda name: (
            round(p[name][0] - GP['exploration'] * p[name][1], GP['exact_tie_round_decimals']), name))
    observations = {start: first, second: query(second)}
    if method == 'random':
        final = min(observations, key=lambda name: (observations[name], name))
    else:
        expected = {name: min(.1, max(0., mu)) for name, (mu, _) in posterior(catalog, observations).items()}
        expected.update(observations)
        final = min(expected, key=lambda name: (round(expected[name], GP['exact_tie_round_decimals']), name))
    return {'method': method, 'trial_id': trial, 'configurations': [start, second, final],
            'logical_queries': 2, 'observed_losses': observations,
            'final_was_queried': final in observations}
