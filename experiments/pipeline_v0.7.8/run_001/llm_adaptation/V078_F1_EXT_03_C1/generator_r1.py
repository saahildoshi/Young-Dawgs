"""F1_EXT_03: registered structural-feedback revision.

The development cohort achieved exact composition and geometric eligibility
in all four realizations. Its principal descriptor discrepancies were
insufficient directional two-point correlation and excessive equivalent
fiber-diameter dispersion.

This revision introduces direct incremental control of directional pair
occupancy, narrower primary fiber radii, bounded component coalescence,
and slightly reduced exterior-center sampling. Candidate selection uses
the original mean absolute normalized descriptor loss.

Only the supplied structural development evidence is used. Revised
performance has not been independently evaluated.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_03_COMPOSITION_CONDITIONED_R1"

SIZE = 256
PAD = 24
N = 304
PATCH_RADIUS = 8
LAG = 8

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
    # Mean radius, radius SD, contact probability,
    # directional steering strength, maximum merged component area.
    (3.58, 0.43, 0.19, 8.0, 180),
    (3.65, 0.38, 0.16, 11.0, 160),
    (3.52, 0.48, 0.23, 6.0, 180),
    (3.62, 0.45, 0.14, 14.0, 160),
    (3.48, 0.40, 0.25, 10.0, 190),
    (3.72, 0.37, 0.13, 9.0, 150),
    (3.55, 0.50, 0.18, 16.0, 200),
    (3.60, 0.35, 0.21, 12.0, 155),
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
    labels, count = ndi.label(
        mask,
        structure=_cross_structure(),
    )

    areas = np.bincount(
        labels.ravel(),
        minlength=count + 1,
    )

    boundary = np.concatenate(
        (labels[0], labels[-1], labels[:, 0], labels[:, -1])
    )

    complete = np.ones(count + 1, dtype=bool)
    complete[np.unique(boundary)] = False
    complete[0] = False

    return labels, count, areas, np.flatnonzero(complete)


def _component_rules(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(
        mask,
        structure=_cross_structure(),
    )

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

    order = np.argsort(
        -field.ravel(),
        kind="stable",
    )[:area]

    local = np.zeros(field.shape, dtype=bool)
    local.flat[order] = True

    if int(local.sum()) != area:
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

    # Preserve the previously successful two-pore representation.
    fraction = np.clip(
        rng.normal(0.398, 0.035 * dispersion),
        0.28,
        0.48,
    )

    first_area = int(
        np.clip(
            round(target_void * fraction),
            1,
            target_void - 1,
        )
    )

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
    _, count, areas, ids = _component_data(void)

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

        if best_score < 0.001:
            break

    if best is None:
        raise RuntimeError("F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED")

    return best


def _placement_density(rng, void, options):
    organization = options["fiber_organization"]
    scale, sigma = ORGANIZATION[organization]

    background = _normalized_field(
        rng,
        (N, N),
        sigma,
    )

    directional = _normalized_field(
        rng,
        (N, N),
        (2.5, 19.0),
    )

    log_density = (
        scale * background
        + rng.uniform(0.40, 0.75) * directional
    )

    association = options["fiber_void_association"]

    if association != 0.0 and void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )

        log_density += association * near_void

    return np.exp(np.clip(log_density, -3.0, 3.0))


def _terminal_pixels(fresh, existing, dist2, remaining):
    """Construct a connected exact-area terminal addition."""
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
            ndi.binary_dilation(
                existing | chosen,
                structure=cross,
            )
            & fresh
            & ~chosen
        )

        if not frontier.any():
            return None

        indices = np.flatnonzero(frontier)
        index = indices[np.argmin(dist2.ravel()[indices])]
        chosen.flat[index] = True

    return chosen


def _update_halo(halo, fresh):
    halo |= fresh
    halo[1:, :] |= fresh[:-1, :]
    halo[:-1, :] |= fresh[1:, :]
    halo[:, 1:] |= fresh[:, :-1]
    halo[:, :-1] |= fresh[:, 1:]


def _find_root(parent, index):
    index = int(index)

    while parent[index] != index:
        parent[index] = parent[parent[index]]
        index = int(parent[index])

    return index


def _contact_roots(fresh, local_ids, parent):
    """Identify existing four-connected components touched by fresh pixels."""
    if not np.any(local_ids):
        return ()

    neighbors = ndi.binary_dilation(
        fresh,
        structure=_cross_structure(),
    )

    touched = np.unique(local_ids[neighbors])
    roots = {
        _find_root(parent, index)
        for index in touched
        if index != 0
    }

    return tuple(sorted(roots))


def _commit_component(
    fresh,
    local_ids,
    roots,
    parent,
    component_area,
    next_id,
):
    gain = int(fresh.sum())

    if not roots:
        root = next_id
        parent[root] = root
        component_area[root] = gain
        next_id += 1
    else:
        root = max(
            roots,
            key=lambda index: component_area[index],
        )

        combined = gain

        for index in roots:
            combined += int(component_area[index])

            if index != root:
                parent[index] = root
                component_area[index] = 0

        component_area[root] = combined

    local_ids[fresh] = root

    return next_id


def _incremental_pair_difference(fiber, fresh, cy, cx):
    """Exact change in horizontal-minus-vertical lag-8 pair counts.

    Existing-to-new pairs and new-to-new pairs are counted separately.
    Fiber occupancy is restricted to the native crop, so padding does
    not introduce periodic or exterior contributions.
    """
    p = PATCH_RADIUS
    lag = LAG

    y0 = cy - p
    y1 = cy + p + 1
    x0 = cx - p
    x1 = cx + p + 1

    horizontal = (
        np.count_nonzero(
            fresh & fiber[y0:y1, x0 - lag:x1 - lag]
        )
        + np.count_nonzero(
            fresh & fiber[y0:y1, x0 + lag:x1 + lag]
        )
        + np.count_nonzero(
            fresh[:, :-lag] & fresh[:, lag:]
        )
    )

    vertical = (
        np.count_nonzero(
            fresh & fiber[y0 - lag:y1 - lag, x0:x1]
        )
        + np.count_nonzero(
            fresh & fiber[y0 + lag:y1 + lag, x0:x1]
        )
        + np.count_nonzero(
            fresh[:-lag, :] & fresh[lag:, :]
        )
    )

    return int(horizontal - vertical)


def _directional_acceptance(
    pair_difference,
    delta,
    area,
    gain,
    target_area,
    strength,
    misses,
):
    """Soft feedback on the actual finite-lag directional pair statistic."""
    final_target = (
        TARGETS["fiber.S2_x_minus_y_8"]
        * SIZE
        * (SIZE - LAG)
    )

    progress = area / target_area
    next_progress = (area + gain) / target_area

    # Pair availability grows with occupancy. A nonlinear trajectory
    # avoids imposing the final pair imbalance during sparse packing.
    goal_now = final_target * progress**1.65
    goal_next = final_target * next_progress**1.65

    error_before = goal_now - pair_difference
    error_after = goal_next - (pair_difference + delta)

    desired_increment = (goal_next - goal_now) / max(gain, 1)
    actual_increment = delta / max(gain, 1)

    tracking_error = np.clip(
        (goal_next - pair_difference) / 65.0,
        -1.0,
        1.0,
    )

    directional_penalty = max(
        0.0,
        tracking_error
        * (desired_increment - actual_increment),
    )

    # Close to the target, avoid unnecessary overshoot as well as
    # persistent underestimation of directional organization.
    overshoot_penalty = max(
        0.0,
        abs(error_after)
        - abs(error_before)
        - 8.0,
    ) / max(gain, 12)

    penalty = (
        directional_penalty
        + 0.20 * overshoot_penalty
    )

    # Bounded relaxation prevents the structural controller from
    # blocking exact composition near the end of sequential packing.
    relaxation = 1.0

    if misses > 60:
        relaxation = max(
            0.12,
            1.0 - (misses - 60) / 180.0,
        )

    return float(
        np.exp(
            -strength
            * relaxation
            * min(penalty, 3.0)
        )
    )


def _pack_fibers(rng, void_core, controls, options, target_area):
    radius_mean, radius_sd, contact_rate, steering, max_merge = controls

    fiber = np.zeros((N, N), dtype=bool)
    halo = np.zeros_like(fiber)
    inner = np.zeros_like(fiber)
    void = np.zeros_like(fiber)

    component_ids = np.zeros((N, N), dtype=np.int32)

    parent = np.zeros(
        MAX_PLACEMENT_PROPOSALS + 1,
        dtype=np.int32,
    )

    component_area = np.zeros_like(parent)
    next_id = 1

    core = np.s_[PAD:PAD + SIZE, PAD:PAD + SIZE]

    inner[core] = True
    void[core] = void_core

    p = PATCH_RADIUS
    dy, dx = np.mgrid[-p:p + 1, -p:p + 1]

    density = _placement_density(
        rng,
        void,
        options,
    )

    # Exterior centers remain possible, allowing boundary-censored
    # sections. The narrower exterior margin reduces excessive area
    # assigned to incomplete components.
    lower = PAD - 2
    upper = PAD + SIZE + 2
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
        2.10,
        5.35,
    )

    offsets = rng.uniform(
        -0.5,
        0.5,
        size=(MAX_PLACEMENT_PROPOSALS, 2),
    )

    # Mild elongation complements the direct pair-occupancy control.
    # It is deliberately limited to retain approximate circularity.
    angles = rng.vonmises(
        0.0,
        3.0,
        size=MAX_PLACEMENT_PROPOSALS,
    ) / 2.0

    stretches = rng.uniform(
        1.05,
        1.21,
        size=MAX_PLACEMENT_PROPOSALS,
    )

    acceptance_uniforms = rng.random(MAX_PLACEMENT_PROPOSALS)

    cosines = np.cos(angles)
    sines = np.sin(angles)

    area = 0
    pair_difference = 0
    misses = 0
    want_contact = False

    for k, index in enumerate(proposals):
        cy, cx = divmod(int(index), width)
        cy += lower
        cx += lower

        sl = np.s_[
            cy - p:cy + p + 1,
            cx - p:cx + p + 1,
        ]

        local = fiber[sl]
        local_halo = halo[sl]
        local_ids = component_ids[sl]

        ox, oy = offsets[k]

        xx = dx - ox
        yy = dy - oy

        ca = cosines[k]
        sa = sines[k]

        u = xx * ca + yy * sa
        v = -xx * sa + yy * ca

        stretch = stretches[k]

        dist2 = (
            (u / stretch)**2
            + (v * stretch)**2
        )

        disk = dist2 <= radii[k]**2
        disk &= inner[sl]

        disk_area = int(disk.sum())

        misses += 1

        if disk_area < 5:
            continue

        if np.any(disk & void[sl]):
            continue

        overlap = int(np.count_nonzero(disk & local))

        if overlap > 0.10 * disk_area:
            continue

        contact = bool(np.any(disk & local_halo))

        if contact != want_contact and misses < 55:
            continue

        fresh = disk & ~local
        gain = int(fresh.sum())

        if gain == 0:
            continue

        remaining = target_area - area

        if gain > remaining:
            fresh = _terminal_pixels(
                fresh,
                local,
                dist2,
                remaining,
            )

            if fresh is None:
                continue

            gain = remaining

        actual_contact = bool(
            np.any(fresh & local_halo)
        )

        if actual_contact:
            roots = _contact_roots(
                fresh,
                local_ids,
                parent,
            )

            if not roots:
                continue

            # Suppress the high-diameter tail generated by accidental
            # chains of merged sections while permitting modest merging.
            merged_area = gain + sum(
                int(component_area[root])
                for root in roots
            )

            if merged_area > max_merge:
                continue

            if len(roots) > 2:
                continue

            if ndi.label(
                fresh | local,
                structure=_cross_structure(),
            )[1] > ndi.label(
                local,
                structure=_cross_structure(),
            )[1]:
                continue

        else:
            roots = ()

            if gain < 5:
                continue

            if ndi.label(
                fresh,
                structure=_cross_structure(),
            )[1] != 1:
                continue

        delta = _incremental_pair_difference(
            fiber,
            fresh,
            cy,
            cx,
        )

        probability = _directional_acceptance(
            pair_difference,
            delta,
            area,
            gain,
            target_area,
            steering,
            misses,
        )

        if acceptance_uniforms[k] > probability:
            continue

        next_id = _commit_component(
            fresh,
            local_ids,
            roots,
            parent,
            component_area,
            next_id,
        )

        local |= fresh
        _update_halo(local_halo, fresh)

        area += gain
        pair_difference += delta
        misses = 0

        want_contact = rng.random() < contact_rate

        if area == target_area:
            break

    result = fiber[core].copy()

    # Verify consistency between the incremental directional statistic
    # and the actual finite, unwrapped raster statistic.
    measured_difference = (
        np.count_nonzero(
            result[:, :-LAG] & result[:, LAG:]
        )
        - np.count_nonzero(
            result[:-LAG, :] & result[LAG:, :]
        )
    )

    if measured_difference != pair_difference:
        raise RuntimeError("F1_INCREMENTAL_PAIR_COUNT_MISMATCH")

    return result


def _measure_fiber(fiber):
    labels, _, areas, ids = _component_data(fiber)

    if ids.size < 2:
        return None

    diameters = 2.0 * np.sqrt(
        areas[ids] / np.pi
    )

    centroids = np.asarray(
        ndi.center_of_mass(
            fiber,
            labels,
            ids.tolist(),
        ),
        dtype=float,
    )

    distances, _ = cKDTree(centroids).query(
        centroids,
        k=2,
    )

    nn_mean = float(distances[:, 1].mean())

    s2_x = np.mean(
        fiber[:, :-LAG] & fiber[:, LAG:]
    )

    s2_y = np.mean(
        fiber[:-LAG, :] & fiber[LAG:, :]
    )

    return {
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
        "fiber.centroid_nn_mean_px": nn_mean,
        "fiber.complete": int(ids.size),
        "fiber.diameter_mean_px": float(diameters.mean()),
        "fiber.diameter_sd_px": float(diameters.std(ddof=0)),
    }


def _score(metrics):
    """Original registered mean absolute normalized descriptor error."""
    return float(np.mean([
        abs(metrics[key] - TARGETS[key]) / SCALES[key]
        for key in TARGETS
    ]))


def _adaptive_controls(rng, controls, metrics):
    radius, spread, contact, steering, max_merge = controls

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
        + 0.0017 * count_error
        + 0.16 * mean_error
        + 0.035 * nn_error
        + rng.normal(0.0, 0.035),
        3.30,
        3.90,
    )

    spread = np.clip(
        spread
        + 0.17 * sd_error
        + rng.normal(0.0, 0.035),
        0.24,
        0.70,
    )

    contact = np.clip(
        contact
        + 0.0008 * count_error
        + 0.045 * sd_error
        + 0.015 * mean_error
        + rng.normal(0.0, 0.018),
        0.07,
        0.32,
    )

    # Stronger steering reduces residual directional tracking error.
    # The controller itself handles both under- and overshooting.
    steering = np.clip(
        steering
        + 230.0 * abs(s2_error)
        - 0.4
        + rng.normal(0.0, 0.85),
        4.0,
        22.0,
    )

    max_merge = int(np.clip(
        round(
            max_merge
            + 35.0 * sd_error
            + rng.normal(0.0, 8.0)
        ),
        125,
        230,
    ))

    return (
        float(radius),
        float(spread),
        float(contact),
        float(steering),
        max_merge,
    )


def _validate_parameters(parameters):
    parameters = (
        {}
        if parameters is None
        else parameters.copy()
    )

    counts = parameters.pop(
        "phase_counts",
        DEFAULT_COUNTS.copy(),
    )

    if not isinstance(counts, dict):
        raise ValueError("phase_counts must be a dictionary")

    if set(counts) != {"0", "1", "2"}:
        raise ValueError(
            "Expected native string phase IDs 0, 1, and 2"
        )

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
            not isinstance(
                value,
                (int, float, np.integer, np.floating),
            )
            or isinstance(value, (bool, np.bool_))
            or not np.isfinite(value)
            or not lower <= value <= upper
        ):
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    return counts, options


def _validate_result(result, counts):
    if result.shape != (SIZE, SIZE):
        return False

    if result.dtype != np.uint8:
        return False

    if not np.isin(result, (0, 1, 2)).all():
        return False

    observed = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected = np.array([
        counts["0"],
        counts["1"],
        counts["2"],
    ])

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
                float(rng.uniform(3.40, 3.75)),
                float(rng.uniform(0.30, 0.55)),
                float(rng.uniform(0.12, 0.26)),
                float(rng.uniform(5.0, 15.0)),
                int(rng.integers(150, 211)),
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

        # Stop only when aggregate loss and the principal development
        # discrepancy are both sufficiently small.
        if (
            best_score < 0.025
            and abs(
                best_metrics["fiber.S2_x_minus_y_8"]
                - TARGETS["fiber.S2_x_minus_y_8"]
            ) < 0.0015
            and abs(
                best_metrics["fiber.diameter_sd_px"]
                - TARGETS["fiber.diameter_sd_px"]
            ) < 0.15
        ):
            break

    if best is None:
        raise RuntimeError("F1_BOUNDED_PACKING_EXHAUSTED")

    result = best.astype(np.uint8)
    result[void] = 2

    if not _validate_result(result, counts):
        raise RuntimeError("F1_FINAL_VALIDATION_FAILED")

    return result
