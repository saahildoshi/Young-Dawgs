"""Build composition-only transfer modules from authenticated historical sources."""
import argparse
from pathlib import Path
from time import perf_counter

import numpy as np

from scripts.v077_geometry import load_generator
from scripts.v078_cohort import COHORT
from scripts.v078_sources import DOC, REPO, RUN, array_sha, now, read, sha, write


TRANSFER = RUN / 'composition_conditioning'
LOCK = TRANSFER / 'ADAPTERS_FROZEN.json'
PARENTS = {
    'P3': REPO / 'experiments/pipeline_v0.7.6/run_001/parameterized_generator',
    'F1': REPO / 'experiments/pipeline_v0.7.7/run_001/parametric_generator',
}
HIST_COUNTS = {'P3': {'1': 44805, '5': 20731}, 'F1': {'0': 34585, '1': 29668, '2': 1283}}


def adapter_path(family):
    return TRANSFER / f'{family}_composition_conditioned.py'


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f'Frozen source pattern is missing or ambiguous: {before}')
    return source.replace(before, after)


def composition_input(historical):
    minimum = {name: (0 if name == '2' else 1) for name in historical}
    return f"""    parameters = parameters.copy()
    counts = parameters.pop("phase_counts", {historical!r})
    if not isinstance(counts, dict) or counts.keys() != {historical!r}.keys():
        raise ValueError("Expected native phase counts with string phase IDs")
    minimum = {minimum!r}
    if any(type(value) is not int or value < minimum[key] for key, value in counts.items()) or sum(counts.values()) != SIZE**2:
        raise ValueError("Invalid native pixel phase counts")
"""


def build_f1(source):
    source = replace_once(source, '"F1_PARAMETRIC_FROZEN_V077"', '"F1_COMPOSITION_CONDITIONED_TRANSFER_V078"')
    source = replace_once(source, 'TARGET_AREA = 29668\nTARGET_VOID = 1283\n', '')
    source = source.replace('TARGET_AREA', 'target_area').replace('TARGET_VOID', 'target_void')
    substitutions = (
        ('def _void_is_admissible(void):', 'def _void_is_admissible(void, target_void):'),
        ('    ids, count = ndi.label(void)', '    if target_void == 0:\n        return not void.any()\n    ids, count = ndi.label(void)'),
        ('def _make_voids(rng, dispersion):', 'def _make_voids(rng, dispersion, target_void):\n    if target_void == 0:\n        return np.zeros((N, N), dtype=bool)'),
        ('def _pack_fibers(rng, void, radius_mean, contact_rate, parameters):',
         'def _pack_fibers(rng, void, radius_mean, contact_rate, parameters, target_area):'),
        ('def _score(metrics):', 'def _score(metrics, target_area):'),
        ('    options = DEFAULTS | parameters', composition_input(HIST_COUNTS['F1']) +
         '    target_area, target_void = counts["1"], counts["2"]\n    options = DEFAULTS | parameters'),
        ('_make_voids(rng, options["void_dispersion"])', '_make_voids(rng, options["void_dispersion"], target_void)'),
        ('_void_is_admissible(void[PAD:PAD + SIZE, PAD:PAD + SIZE])',
         '_void_is_admissible(void[PAD:PAD + SIZE, PAD:PAD + SIZE], target_void)'),
        ('_pack_fibers(rng, void, radius, contact, options)', '_pack_fibers(rng, void, radius, contact, options, target_area)'),
        ('score = _score(metrics)', 'score = _score(metrics, target_area)'),
    )
    for before, after in substitutions:
        source = replace_once(source, before, after)
    return source


def build_p3(source):
    substitutions = (
        ('"P3_PARAMETRIC_FROZEN_V076"', '"P3_COMPOSITION_CONDITIONED_TRANSFER_V078"'),
        ('FRACTION = 0.3163299560546875\n', ''),
        ('def _generate_candidate(seed, parameters):', 'def _generate_candidate(seed, parameters, count):'),
        ('FRACTION * SIZE**2 - sum(p.sum() for p in particles)', 'count - sum(p.sum() for p in particles)'),
        ('canvas = _exact_count(canvas, rng)', 'canvas = _exact_count(canvas, rng, count)'),
        ('def _exact_count(canvas, rng):', 'def _exact_count(canvas, rng, target):'),
        ('    target=20731\n', ''),
        ('def _structural_ok(a):', 'def _structural_ok(a, count):'),
        ('int((a==5).sum())!=20731', 'int((a==5).sum())!=count'),
        ('    if set(parameters) - DEFAULT_PARAMETERS.keys():',
         composition_input(HIST_COUNTS['P3']) + '    count = counts["5"]\n    if set(parameters) - DEFAULT_PARAMETERS.keys():'),
        ('_generate_candidate(candidate_seed, params)', '_generate_candidate(candidate_seed, params, count)'),
        ('if _structural_ok(a):return a', 'if _structural_ok(a, count):return a'),
    )
    for before, after in substitutions:
        source = replace_once(source, before, after)
    return source


def assert_contract(generated, counts):
    if not isinstance(generated, np.ndarray) or generated.shape != (256, 256) or generated.dtype != np.uint8:
        raise ValueError('Native uint8 256 by 256 array required')
    observed = {key: int(np.count_nonzero(generated == int(key))) for key in counts}
    if observed != counts or sum(observed.values()) != generated.size:
        raise ValueError(f'Native counts differ: {observed}')


def prepare():
    if LOCK.exists():
        raise FileExistsError('Composition-conditioned adapters already frozen')
    families = {}
    for family, build in (('P3', build_p3), ('F1', build_f1)):
        parent = PARENTS[family]
        frozen = read(parent / 'SOURCE_FROZEN.json')
        source = parent / 'generator.py'
        if sha(source) != frozen['sha256']:
            raise ValueError(f'{family} historical generator SHA mismatch')
        old = load_generator(source)
        path = adapter_path(family)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(build(source.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')
        module = load_generator(path)
        families[family] = {
            'identity': module.IDENTITY, 'sha256': sha(path), 'path': path.relative_to(REPO).as_posix(),
            'historical_sha256': sha(source), 'historical_lock_sha256': sha(parent / 'SOURCE_FROZEN.json'),
            'historical_path': source.relative_to(REPO).as_posix(),
            'historical_counts': HIST_COUNTS[family], 'maximum_internal_candidates': old.MAX_CANDIDATES,
            'defaults': getattr(old, 'DEFAULTS', getattr(old, 'DEFAULT_PARAMETERS', None)),
            'numeric_bounds': getattr(old, 'NUMERIC_BOUNDS', getattr(old, 'PARAMETER_BOUNDS', None)),
            'organization_options': list(old.ORGANIZATION) if family == 'F1' else None,
        }
    write(LOCK, {'frozen_utc': now(), 'cohort_sha256': sha(COHORT), 'families': families,
                 'intervention': 'Pass only native phase counts into existing allocation, exact-count checks and scoring. With zero requested F1 void pixels produce an empty void field.',
                 'geometry_rules': 'Historical internal morphology algorithms, constants, parametric bounds, and bounded candidate work retained.',
                 'role': 'Researcher-prepared source shared by A, B and C. These are not genuine new ChatGPT responses.'})


def verify():
    lock = read(LOCK)
    results = {}
    for family, seeds in (('P3', (7100, 7101, 7102)), ('F1', (9020, 9021, 9022))):
        frozen = lock['families'][family]
        source = REPO / frozen['historical_path']
        adapter = adapter_path(family)
        if sha(source) != frozen['historical_sha256'] or sha(adapter) != frozen['sha256']:
            raise ValueError('Source identity changed')
        old, new = load_generator(source), load_generator(adapter)
        rows = []
        for seed in seeds:
            started = perf_counter()
            try:
                prior = old.generate_microstructure(seed, {})
            except RuntimeError as error:
                try:
                    new.generate_microstructure(seed, {'phase_counts': HIST_COUNTS[family]})
                except RuntimeError as second:
                    if str(second) != str(error):
                        raise ValueError('Adapter changed the historical failure') from second
                    rows.append({'seed': seed, 'status': 'SAME_PRESERVED_FAILURE', 'reason': str(error)})
                    continue
                raise ValueError('The adapter changed the historical failure') from error
            generated = new.generate_microstructure(seed, {'phase_counts': HIST_COUNTS[family]})
            assert_contract(generated, HIST_COUNTS[family])
            if not np.array_equal(prior, generated):
                raise ValueError(f'{family} historical replay changed on seed {seed}')
            rows.append({'seed': seed, 'status': 'PIXEL_IDENTICAL', 'array_sha256': array_sha(generated),
                         'full_pair_seconds': perf_counter() - started})
            print(f'{family} historical seed {seed}: pixel-identical', flush=True)
        if not any(row['status'] == 'PIXEL_IDENTICAL' for row in rows):
            raise ValueError(f'{family} adapter lacks a successful historical replay')
        results[family] = rows
    write(TRANSFER / 'HISTORICAL_REPLAY.json', {'verified_utc': now(), 'adapter_lock_sha256': sha(LOCK),
                                                'replay': results})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'verify'))
    globals()[parser.parse_args().action]()
