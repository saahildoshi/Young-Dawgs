"""Interpretable F1 mechanism experiments with an exact neutral baseline."""
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

from scripts.v077_geometry import load_generator

IDENTITY = 'F1_HYBRID_PARAMETRIC_V079'
BASELINE = Path(__file__).resolve().parents[1] / (
    'experiments/pipeline_v0.7.8/run_001/composition_conditioning/F1_composition_conditioned.py')
SIZE, PAD, N = 256, 12, 280
CORE = np.s_[PAD:PAD + SIZE, PAD:PAD + SIZE]


@contextmanager
def replace_attributes(module, attributes):
    prior = {key: getattr(module, key) for key in attributes}
    try:
        for key, value in attributes.items():
            setattr(module, key, value)
        yield
    finally:
        for key, value in prior.items():
            setattr(module, key, value)


@lru_cache(maxsize=960)
def disk_template(area, oy, ox):
    y, x = np.mgrid[-6:7, -6:7]
    distance = (y - oy)**2 + (x - ox)**2
    order = np.argsort(distance.ravel(), kind='stable')
    disk = np.zeros((13, 13), dtype=bool)
    disk.flat[order[:area]] = True
    return disk, order


def pack_ranked(rng, void, options, target, mean_d, spread, effort):
    """Rank subpixel radial distances to place an explicit integer-area disk."""
    original = load_generator(BASELINE)
    modulation, sigma = original.ORGANIZATION[options['fiber_organization']]
    smooth = ndi.gaussian_filter(rng.normal(size=(N, N)), sigma)
    near_void = np.exp(-ndi.distance_transform_edt(~void) / 4)
    weights = np.exp(modulation * smooth / (smooth.std() + 1e-12)
                     + options['fiber_void_association'] * near_void)[6:-6, 6:-6].ravel()
    proposals = rng.choice(weights.size, 22000, p=weights / weights.sum())
    diameters = rng.normal(mean_d, max(.15, spread) * options['fiber_size_spread'], proposals.size)
    areas = np.rint(np.pi * (np.clip(diameters, 3.8, 10.4) / 2)**2).astype(int)
    jitter = rng.integers(-2, 3, (proposals.size, 2)) / 5
    fiber = np.zeros((N, N), dtype=bool)
    blocked = void.copy()
    physical = np.zeros_like(fiber)
    physical[CORE] = True
    placed = 0
    cross = ndi.generate_binary_structure(2, 1)
    for index, area, (oy, ox) in zip(proposals, areas, jitter):
        effort['fiber_proposals'] += 1
        cy, cx = divmod(int(index), N - 12)
        ys, xs = slice(cy, cy + 13), slice(cx, cx + 13)
        window = fiber[ys, xs]
        disk, order = disk_template(int(area), oy, ox)
        if (disk & blocked[ys, xs]).any():
            continue
        inside = disk & physical[ys, xs]
        gain = np.count_nonzero(inside)
        if not gain:
            continue
        remaining = target - placed
        if gain > remaining:
            # Censor only a terminal grain by shortening its radial prefix.
            prefix = np.flatnonzero(inside.ravel()[order])[remaining - 1]
            disk = np.zeros_like(disk)
            disk.flat[order[:prefix + 1]] = True
            gain = remaining
            effort['terminal_area_corrections'] += 1
        window |= disk
        blocked[ys, xs] |= ndi.binary_dilation(disk, structure=cross)
        placed += gain
        if placed == target:
            break
    return fiber[CORE].copy()


def ranked_void(rng, target, n_complete, diameter, dispersion):
    """Allocate the void budget among disjoint finite elliptical components."""
    if not target:
        return np.zeros((N, N), dtype=bool)
    n_complete = min(max(1, n_complete), max(1, target // 3), 18)
    expected = max(1, round(np.pi * (diameter / 2)**2))
    interior_budget = min(target, max(n_complete, expected * n_complete))
    amounts = rng.multinomial(interior_budget - n_complete, np.full(n_complete, 1 / n_complete)) + 1
    shapes = [(int(v), False) for v in amounts]
    if interior_budget < target:
        shapes.append((target - interior_budget, True))
    core = np.zeros((SIZE, SIZE), dtype=bool)
    yy, xx = np.ogrid[:SIZE, :SIZE]
    for area, edge in sorted(shapes, reverse=True):
        for _ in range(24):
            margin = min(52, int(np.ceil(2.4 * np.sqrt(area / np.pi))) + 1)
            cy, cx = rng.integers(margin, SIZE - margin, 2)
            if edge:
                edge_id = int(rng.integers(4))
                if edge_id < 2:
                    cx = (SIZE - 1) * edge_id
                else:
                    cy = (SIZE - 1) * (edge_id - 2)
            angle = rng.uniform(0, np.pi)
            dx, dy = xx - cx, yy - cy
            u, v = dx * np.cos(angle) + dy * np.sin(angle), dy * np.cos(angle) - dx * np.sin(angle)
            aspect = np.clip(rng.uniform(1.05, 1.7) * dispersion, 1.0, 2.4)
            metric = u**2 / aspect + v**2 * aspect
            blob = np.zeros_like(core)
            blob.flat[np.argsort(metric.ravel(), kind='stable')[:area]] = True
            if ndi.label(blob)[1] == 1 and not (blob & ndi.binary_dilation(core)).any():
                core |= blob
                break
        else:
            return None
    if ndi.label(~core)[1] != 1:
        return None
    result = np.zeros((N, N), dtype=bool)
    result[CORE] = core
    return result


def configured_original(module, seed, options, targets, wider, effort_budget):
    edits = {}
    if effort_budget is not None:
        edits['MAX_CANDIDATES'] = effort_budget
    if targets:
        edits.update(TARGET_COUNT=targets['fiber.complete'], TARGET_MEAN=targets['fiber.diameter_mean_px'],
                     TARGET_STD=targets['fiber.diameter_sd_px'])
    if wider:
        original_pack = module._pack_fibers
        radius_scale = wider['radius_scale']
        contact_scale = wider['contact_scale']

        def pack(rng, void, radius, contact, parameters, target):
            return original_pack(rng, void, radius * radius_scale, contact * contact_scale, parameters, target)

        edits['_pack_fibers'] = pack
        edits['NUMERIC_BOUNDS'] = module.NUMERIC_BOUNDS | {
            'fiber_size_spread': (.22, 1.55), 'fiber_void_association': (-1.2, 1.2)}
    with replace_attributes(module, edits):
        return module.generate_microstructure(seed, options)


def generate(seed, parameters, effort=None):
    """Switch morphology mechanisms independently; all switches off delegate exactly."""
    options = parameters.copy()
    controls = options.pop('mechanisms', {})
    module = load_generator(BASELINE)
    effort = {} if effort is None else effort
    effort.update(fiber_proposals=0, terminal_area_corrections=0, fiber_candidates=0, void_candidates=0)
    for name, counter in (('_pack_fibers', 'fiber_candidates'), ('_make_voids', 'void_candidates')):
        function = getattr(module, name)

        def count(*args, function=function, counter=counter):
            effort[counter] += 1
            return function(*args)

        setattr(module, name, count)
    if not controls.get('ranked_fiber') and not controls.get('ranked_void'):
        return configured_original(module, seed, options, controls.get('retarget'), controls.get('wider'),
                                   controls.get('fiber_budget'))
    if controls.get('ranked_void') and not controls.get('ranked_fiber'):
        target = controls['target']

        def make_void(rng, dispersion, total):
            effort['void_candidates'] += 1
            return ranked_void(rng, total, target['void.count4'],
                               target['void.diameter_mean_px'] or 0, dispersion)

        def void_admissible(void, total):
            return int(void.sum()) == total and ndi.label(~void)[1] == 1

        def make_counted(rng, dispersion, total):
            void = make_void(rng, dispersion, total)
            return np.zeros((N, N), dtype=bool) if void is None else void

        with replace_attributes(module, {'_make_voids': make_counted, '_void_is_admissible': void_admissible}):
            return configured_original(module, seed, options, controls.get('retarget'), controls.get('wider'),
                                       controls.get('fiber_budget'))
    rng = np.random.default_rng(seed)
    counts = options.pop('phase_counts')
    if set(counts) != {'0', '1', '2'} or sum(counts.values()) != SIZE**2 or min(counts.values()) < 0:
        raise ValueError('Invalid native counts')
    target = controls['target']
    options = module.DEFAULTS | options
    for _ in range(controls.get('void_budget', 24)):
        if controls.get('ranked_void'):
            effort['void_candidates'] += 1
            void = ranked_void(rng, counts['2'], target['void.count4'], target['void.diameter_mean_px'] or 0,
                               options['void_dispersion'])
            if void is not None:
                break
        else:
            void = module._make_voids(rng, options['void_dispersion'], counts['2'])
            if module._void_is_admissible(void[CORE], counts['2']):
                break
    else:
        raise RuntimeError('F1_VOID_BUDGET_EXHAUSTED')
    best = None
    best_score = np.inf
    fd = target['fiber.diameter_mean_px']
    sd = target['fiber.diameter_sd_px']
    n = target['fiber.complete']
    for index in range(controls.get('fiber_budget', 12)):
        if controls.get('ranked_fiber'):
            effort['fiber_candidates'] += 1
            diameter = fd * (1 + (index % 3 - 1) * .024)
            fiber = pack_ranked(rng, void, options, counts['1'], diameter, sd, effort)
        else:
            radius = 3.35 + .075 * (index % 4)
            contact = .16 + .05 * (index % 3)
            fiber = module._pack_fibers(rng, void, radius, contact, options, counts['1'])
        metrics = module._measure(fiber)
        count, diameter, dev, area = metrics
        if area != counts['1']:
            continue
        if controls.get('ranked_fiber'):
            current = ((count - n) / 80)**2 + ((diameter - fd) / 2)**2 + ((dev - sd) / 1.5)**2
        else:
            current = module._score(metrics, counts['1'])
        if current < best_score:
            best, best_score = fiber, current
    if best is None:
        raise RuntimeError('F1_FIBER_BUDGET_EXHAUSTED')
    result = best.astype(np.uint8)
    result[void[CORE]] = 2
    return result


def generate_microstructure(seed, parameters):
    return generate(seed, parameters)
