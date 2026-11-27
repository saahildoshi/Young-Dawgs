"""Composition-conditioned stochastic reconstruction of F1_EXT_03.

Finite, nonperiodic transverse carbon-fiber microstructures generated
using stochastic disk packing, controlled coalescence, weak directional
organization, and independently generated irregular void regions.

Calibration uses only the supplied scalar structural descriptors.
No external evaluation or empirical runtime validation is performed.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_03_COMPOSITION_CONDITIONED_R0"

SIZE = 256
PAD = 12
N = 280
PATCH_RADIUS = 8

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PLACEMENT_PROPOSALS = 22000

DEFAULT_COUNTS = {"0": 35023, "1": 30344, "2": 169}

TARGETS = {
    "fiber.S2_x_minus_y_8": 0.01740486391129034,
    "fiber.centroid_nn_mean_px": 8.388865775098694,
    "fiber.complete": 500,
    "fiber.diameter_mean_px": 7.9736596688218855,
    "fiber.diameter_sd_px": 2.547483093500079,
    "void.count4": 2,
    "void.diameter_mean_px": 10.322461633068222,
}

SCALES = {
    "fiber.S2_x_minus_y_8": 0.025,
    "fiber.centroid_nn_mean_px": 3.0,
    "fiber.complete": 80.0,
    "fiber.diameter_mean_px": 2.0,
    "fiber.diameter_sd_px": 1.5,
    "void.count4": 3.0,
    "void.diameter_mean_px": 12.0,
}

DEFAULTS = {
    "fiber_size_spread": 1.0,
    "fiber_organization": "horizontal",
    "void_dispersion": 1.0,
    "fiber_void_association": 0.0,
}

NUMERIC_BOUNDS = {
    "fiber_size_spread": (0.75, 1.30),
    "void_dispersion": (0.68, 1.44),
    "fiber_void_association": (-0.75, 0.75),
}

ORGANIZATION = {
    "parent": (0.33, (12, 12)),
    "dispersed": (0.14, (12, 12)),
    "clustered": (0.52, (12, 12)),
    "horizontal": (0.45, (5, 18)),
    "vertical": (0.45, (18, 5)),
}

INITIAL_CANDIDATES = (
    # Mean radius, radius SD, contact probability, directional strength.
    (3.48, 0.57, 0.22, 0.85),
    (3.58, 0.55, 0.20, 1.15),
    (3.40, 0.66, 0.26, 0.65),
    (3.48, 0.48, 0.28, 1.35),
    (3.60, 0.65, 0.16, 0.95),
    (3.38, 0.54, 0.20, 1.50),
    (3.52, 0.60, 0.24, 0.40),
)


def _cross_structure():
    return np.array(
        [[False, True, False],
         [True, True, True],
         [False, True, False]],
        dtype=bool,
    )


def _normalized_field(rng, shape, sigma):
    field = ndi.gaussian_filter(
        rng.standard_normal(shape),
        sigma=sigma,
        mode="reflect",
    )
    return (field - field.mean()) / (field.std() + 1e-12)


def _component_data(mask):
    labels, count = ndi.label(mask, structure=_cross_structure())
    areas = np.bincount(labels.ravel(), minlength=count + 1)

    boundary = np.concatenate(
        (labels[0], labels[-1], labels[:, 0], labels[:, -1])
    )

    complete = np.ones(count + 1, dtype=bool)
    complete[np.unique(boundary)] = False
    complete[0] = False

    ids = np.flatnonzero(complete)
    return labels, count, areas, ids


def _component_rules(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask, structure=_cross_structure())

    if count == 0:
        return False

    areas = np.bincount(labels.ravel())[1:]
    small = areas < 3

    if areas[small].sum() > max_noise_fraction * mask.sum():
        return False

    if small.sum() > max_noise_fraction * count:
        return False

    for extent in ndi.find_objects(labels):
        height = extent[0].stop - extent[0].start
        width = extent[1].stop - extent[1].start

        if max(height, width) > max_extent:
            return False

        if height == SIZE or width == SIZE:
            return False

    return True


def _solid_is_admissible(void):
    solid = ~void

    if ndi.label(solid, structure=_cross_structure())[1] != 1:
        return False

    return bool(
        solid[0].any()
        and solid[-1].any()
        and solid[:, 0].any()
        and solid[:, -1].any()
    )


def _make_single_void(rng, area, dispersion):
    """Generate an exact-area irregular elliptical excursion set."""
    radius = np.sqrt(area / np.pi)
    half = max(7, int(np.ceil(2.5 * radius + 4)))

    if half >= SIZE // 2:
        return None

    cy, cx = rng.integers(half, SIZE - half, size=2)

    y, x = np.mgrid[-half:half + 1, -half:half + 1]
    ox, oy = rng.uniform(-0.5, 0.5, size=2)

    angle = rng.uniform(0.0, 2.0 * np.pi)
    aspect = rng.uniform(1.10, 1.75)

    a = radius * np.sqrt(aspect)
    b = radius / np.sqrt(aspect)

    u = (x - ox) * np.cos(angle) + (y - oy) * np.sin(angle)
    v = -(x - ox) * np.sin(angle) + (y - oy) * np.cos(angle)

    field = 1.0 - (u / a)**2 - (v / b)**2

    noise = _normalized_field(
        rng,
        field.shape,
        rng.uniform(0.85, 1.55),
    )

    field += 0.13 * dispersion * noise

    order = np.argsort(-field.ravel(), kind="stable")[:area]

    local = np.zeros(field.shape, dtype=bool)
    local.flat[order] = True

    if local.sum() != area:
        return None

    if ndi.label(local, structure=_cross_structure())[1] != 1:
        return None

    mask = np.zeros((SIZE, SIZE), dtype=bool)

    mask[
        cy - half:cy + half + 1,
        cx - half:cx + half + 1,
    ] = local

    return mask


def _make_voids(rng, dispersion, target_void):
    if target_void == 0:
        return np.zeros((SIZE, SIZE), dtype=bool)

    # Two interior pores of moderately unequal area reproduce the
    # supplied component count and equivalent-diameter mean.
    fraction = np.clip(
        rng.normal(0.398, 0.035 * dispersion),
        0.28,
        0.48,
    )

    first_area = int(np.clip(round(target_void * fraction), 1, target_void - 1))
    second_area = target_void - first_area

    first = _make_single_void(rng, first_area, dispersion)
    second = _make_single_void(rng, second_area, dispersion)

    if first is None or second is None:
        return None

    separation = ndi.binary_dilation(
        first,
        structure=_cross_structure(),
        iterations=3,
    )

    if np.any(separation & second):
        return None

    return first | second


def _measure_void(void):
    labels, count, areas, ids = _component_data(void)

    if ids.size:
        diameters = 2.0 * np.sqrt(areas[ids] / np.pi)
        diameter_mean = float(diameters.mean())
    else:
        diameter_mean = 0.0

    return {
        "void.count4": int(count),
        "void.diameter_mean_px": diameter_mean,
    }


def _void_score(metrics):
    keys = ("void.count4", "void.diameter_mean_px")

    return sum(
        abs(metrics[key] - TARGETS[key]) / SCALES[key]
        for key in keys
    )


def _select_void_field(rng, options, target_void):
    if target_void == 0:
        return np.zeros((SIZE, SIZE), dtype=bool)

    if target_void < 2:
        raise ValueError("F1_EXT_03 requires two nonempty void regions")

    best = None
    best_score = np.inf

    for _ in range(MAX_VOID_FIELDS):
        void = _make_voids(
            rng,
            options["void_dispersion"],
            target_void,
        )

        if void is None or int(void.sum()) != target_void:
            continue

        if not _solid_is_admissible(void):
            continue

        if not _component_rules(void, 80, 0.03):
            continue

        metrics = _measure_void(void)

        if metrics["void.count4"] != 2:
            continue

        score = _void_score(metrics)

        if score < best_score:
            best = void
            best_score = score

        if score < 0.001:
            break

    if best is None:
        raise RuntimeError("F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED")

    return best


def _placement_density(rng, void, options, directional_strength):
    organization = options["fiber_organization"]
    scale, sigma = ORGANIZATION[organization]

    background = _normalized_field(rng, (N, N), sigma)

    # Independently generated short-transverse, long-horizontal density
    # fluctuations promote directional pair occupancy without imposing
    # periodic rows or reconstructing individual target fiber positions.
    horizontal = _normalized_field(
        rng,
        (N, N),
        (3.0, 15.0),
    )

    log_density = (
        scale * background
        + 0.44 * directional_strength * horizontal
    )

    association = options["fiber_void_association"]

    if association != 0.0 and void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
        log_density += association * near_void

    return np.exp(np.clip(log_density, -3.0, 3.0))


def _terminal_pixels(fresh, existing, dist2, remaining):
    """Select a connected terminal addition with exact pixel area."""
    if remaining <= 0 or remaining > int(fresh.sum()):
        return None

    cross = _cross_structure()
    chosen = np.zeros_like(fresh)

    frontier = (
        ndi.binary_dilation(existing, structure=cross)
        & fresh
    )

    if not frontier.any():
        if remaining < 5:
            return None

        indices = np.flatnonzero(fresh)
        index = indices[np.argmin(dist2.ravel()[indices])]
        chosen.flat[index] = True

    while int(chosen.sum()) < remaining:
        frontier = (
            ndi.binary_dilation(existing | chosen, structure=cross)
            & fresh
            & ~chosen
        )

        if not frontier.any():
            return None

        indices = np.flatnonzero(frontier)
        index = indices[np.argmin(dist2.ravel()[indices])]
        chosen.flat[index] = True

    return chosen


def _update_halo(halo, disk):
    """Maintain the four-neighbor dilation of the occupied fiber phase."""
    halo |= disk
    halo[1:, :] |= disk[:-1, :]
    halo[:-1, :] |= disk[1:, :]
    halo[:, 1:] |= disk[:, :-1]
    halo[:, :-1] |= disk[:, 1:]


def _pack_fibers(rng, void_core, controls, options, target_area):
    radius_mean, radius_sd, contact_rate, directional_strength = controls

    fiber = np.zeros((N, N), dtype=bool)
    halo = np.zeros_like(fiber)
    inner = np.zeros_like(fiber)
    void = np.zeros_like(fiber)

    core = np.s_[PAD:PAD + SIZE, PAD:PAD + SIZE]

    inner[core] = True
    void[core] = void_core

    p = PATCH_RADIUS
    dy, dx = np.mgrid[-p:p + 1, -p:p + 1]

    density = _placement_density(
        rng,
        void,
        options,
        directional_strength,
    )

    # Permit centers outside the physical crop, but retain only native
    # crop pixels. There is no wrapping or periodic neighbor interaction.
    lower = PAD - 4
    upper = PAD + SIZE + 4
    width = upper - lower

    weights = density[lower:upper, lower:upper].ravel()

    proposals = rng.choice(
        weights.size,
        size=MAX_PLACEMENT_PROPOSALS,
        replace=True,
        p=weights / weights.sum(),
    )

    radii = np.clip(
        rng.normal(
            radius_mean,
            radius_sd * options["fiber_size_spread"],
            MAX_PLACEMENT_PROPOSALS,
        ),
        1.95,
        5.70,
    )

    offsets = rng.uniform(
        -0.5,
        0.5,
        size=(MAX_PLACEMENT_PROPOSALS, 2),
    )

    orientation = rng.vonmises(
        0.0,
        0.8 + 1.2 * directional_strength,
        size=MAX_PLACEMENT_PROPOSALS,
    ) / 2.0

    shape_variation = rng.uniform(
        0.65,
        1.35,
        size=MAX_PLACEMENT_PROPOSALS,
    )

    directional_uniforms = rng.random(MAX_PLACEMENT_PROPOSALS)

    area = 0
    misses = 0
    want_contact = False

    for k, index in enumerate(proposals):
        cy, cx = divmod(int(index), width)
        cy += lower
        cx += lower

        sl = np.s_[cy - p:cy + p + 1, cx - p:cx + p + 1]

        local = fiber[sl]
        local_halo = halo[sl]
        local_inner = inner[sl]

        ox, oy = offsets[k]
        xx = dx - ox
        yy = dy - oy

        angle = orientation[k]
        ca, sa = np.cos(angle), np.sin(angle)

        u = xx * ca + yy * sa
        v = -xx * sa + yy * ca

        # Preserve approximate circularity and disk area. Directional
        # coalescence supplies additional anisotropy at larger scales.
        stretch = 1.0 + (
            0.075 * directional_strength * shape_variation[k]
        )

        dist2 = (u / stretch)**2 + (v * stretch)**2
        disk = dist2 <= radii[k]**2

        disk &= local_inner
        disk_area = int(disk.sum())

        misses += 1

        if disk_area < 5:
            continue

        # Reject fiber/void intersections rather than cutting holes
        # through individual fiber sections.
        if np.any(disk & void[sl]):
            continue

        overlap = int(np.count_nonzero(disk & local))

        if overlap > 0.12 * disk_area:
            continue

        touch = disk & local_halo
        contact = bool(touch.any())

        # Gradually relax the contact request if random sequential
        # placement becomes locally inefficient.
        if contact != want_contact and misses < 65:
            continue

        if contact and misses < 100:
            horizontal_contact = np.mean(
                np.abs(xx[touch]) >= np.abs(yy[touch])
            )

            vertical_bias_penalty = (
                0.46
                * directional_strength
                * (1.0 - horizontal_contact)
            )

            if directional_uniforms[k] < vertical_bias_penalty:
                continue

        fresh = disk & ~local
        gain = int(fresh.sum())

        if gain == 0:
            continue

        remaining = target_area - area

        if gain >= remaining:
            fresh = _terminal_pixels(
                fresh,
                local,
                dist2,
                remaining,
            )

            if fresh is None:
                continue

            gain = remaining

        local |= fresh
        _update_halo(local_halo, fresh)

        area += gain
        misses = 0
        want_contact = rng.random() < contact_rate

        if area == target_area:
            break

    return fiber[core].copy()


def _measure_fiber(fiber):
    labels, count, areas, ids = _component_data(fiber)

    if ids.size == 0:
        return None

    diameters = 2.0 * np.sqrt(areas[ids] / np.pi)

    if ids.size >= 2:
        centroids = np.asarray(
            ndi.center_of_mass(fiber, labels, ids.tolist()),
            dtype=float,
        )

        distances, _ = cKDTree(centroids).query(
            centroids,
            k=2,
        )

        nn_mean = float(distances[:, 1].mean())
    else:
        return None

    lag = 8

    s2_x = np.mean(fiber[:, :-lag] & fiber[:, lag:])
    s2_y = np.mean(fiber[:-lag, :] & fiber[lag:, :])

    return {
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
        "fiber.centroid_nn_mean_px": nn_mean,
        "fiber.complete": int(ids.size),
        "fiber.diameter_mean_px": float(diameters.mean()),
        "fiber.diameter_sd_px": float(diameters.std(ddof=0)),
    }


def _score(metrics):
    """Registered mean absolute normalized descriptor error."""
    return float(np.mean([
        abs(metrics[key] - TARGETS[key]) / SCALES[key]
        for key in TARGETS
    ]))


def _adaptive_controls(rng, controls, metrics):
    radius, spread, contact, direction = controls

    count_error = (
        metrics["fiber.complete"]
        - TARGETS["fiber.complete"]
    )

    mean_error = (
        TARGETS["fiber.diameter_mean_px"]
        - metrics["fiber.diameter_mean_px"]
    )

    sd_error = (
        TARGETS["fiber.diameter_sd_px"]
        - metrics["fiber.diameter_sd_px"]
    )

    nn_error = (
        TARGETS["fiber.centroid_nn_mean_px"]
        - metrics["fiber.centroid_nn_mean_px"]
    )

    s2_error = (
        TARGETS["fiber.S2_x_minus_y_8"]
        - metrics["fiber.S2_x_minus_y_8"]
    )

    radius = np.clip(
        radius
        + 0.0014 * count_error
        + 0.13 * mean_error
        + 0.045 * nn_error
        + rng.normal(0.0, 0.045),
        3.15,
        3.85,
    )

    spread = np.clip(
        spread
        + 0.14 * sd_error
        + rng.normal(0.0, 0.055),
        0.32,
        0.95,
    )

    contact = np.clip(
        contact
        + 0.00065 * count_error
        + 0.045 * sd_error
        + 0.025 * mean_error
        + rng.normal(0.0, 0.025),
        0.08,
        0.38,
    )

    direction = np.clip(
        direction
        + 23.0 * s2_error
        + rng.normal(0.0, 0.16),
        0.0,
        1.85,
    )

    return (
        float(radius),
        float(spread),
        float(contact),
        float(direction),
    )


def _validate_parameters(parameters):
    parameters = {} if parameters is None else parameters.copy()

    counts = parameters.pop("phase_counts", DEFAULT_COUNTS.copy())

    if not isinstance(counts, dict):
        raise ValueError("phase_counts must be a dictionary")

    if set(counts) != {"0", "1", "2"}:
        raise ValueError("Expected native string phase IDs 0, 1, and 2")

    minimum = {"0": 1, "1": 1, "2": 0}

    for key, value in counts.items():
        if (
            not isinstance(value, (int, np.integer))
            or isinstance(value, (bool, np.bool_))
            or value < minimum[key]
        ):
            raise ValueError("Invalid native phase count")

    if sum(counts.values()) != SIZE**2:
        raise ValueError("Phase counts must sum to 65536")

    options = DEFAULTS | parameters

    if set(options) != set(DEFAULTS):
        raise ValueError("Unknown F1 parameter")

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown fiber organization")

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            not isinstance(value, (int, float, np.integer, np.floating))
            or isinstance(value, (bool, np.bool_))
            or not np.isfinite(value)
            or not lower <= value <= upper
        ):
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    return counts, options


def _validate_result(result, counts):
    if result.shape != (SIZE, SIZE) or result.dtype != np.uint8:
        return False

    if not np.isin(result, (0, 1, 2)).all():
        return False

    observed = np.bincount(result.ravel(), minlength=3)
    expected = np.array([counts["0"], counts["1"], counts["2"]])

    if not np.array_equal(observed, expected):
        return False

    fiber = result == 1
    void = result == 2

    if not _component_rules(fiber, 128, 0.03):
        return False

    if counts["2"] > 0:
        if not _component_rules(void, 80, 0.03):
            return False

    if not _solid_is_admissible(void):
        return False

    return True


def generate_microstructure(seed, parameters):
    counts, options = _validate_parameters(parameters)

    target_area = int(counts["1"])
    target_void = int(counts["2"])

    rng = np.random.default_rng(seed)

    void = _select_void_field(
        rng,
        options,
        target_void,
    )

    void_metrics = _measure_void(void)

    best = None
    best_score = np.inf
    best_metrics = None
    best_controls = None

    for k in range(MAX_CANDIDATES):
        if k < len(INITIAL_CANDIDATES):
            controls = INITIAL_CANDIDATES[k]

        elif best_metrics is not None:
            controls = _adaptive_controls(
                rng,
                best_controls,
                best_metrics,
            )

        else:
            controls = (
                float(rng.uniform(3.25, 3.55)),
                float(rng.uniform(0.45, 0.75)),
                float(rng.uniform(0.20, 0.35)),
                float(rng.uniform(0.50, 1.50)),
            )

        fiber = _pack_fibers(
            rng,
            void,
            controls,
            options,
            target_area,
        )

        if int(fiber.sum()) != target_area:
            continue

        if np.any(fiber & void):
            continue

        if not _component_rules(fiber, 128, 0.03):
            continue

        fiber_metrics = _measure_fiber(fiber)

        if fiber_metrics is None:
            continue

        metrics = fiber_metrics | void_metrics
        score = _score(metrics)

        if score < best_score:
            best = fiber.copy()
            best_score = score
            best_metrics = metrics
            best_controls = controls

        # Continue stochastic search unless all descriptors are already
        # sufficiently close under the supplied normalization.
        if best_score < 0.025:
            break

    if best is None:
        raise RuntimeError("F1_BOUNDED_PACKING_EXHAUSTED")

    result = best.astype(np.uint8)
    result[void] = 2

    if not _validate_result(result, counts):
        raise RuntimeError("F1_FINAL_VALIDATION_FAILED")

    return result
