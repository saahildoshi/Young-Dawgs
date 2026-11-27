"""Registered structural-feedback revision of F1_EXT_03.

Development evidence:
    Eligible realizations: 4/4
    Exact composition: 4/4
    Mean visible loss: 0.29008626344888955

Revision:
    1. Correct directional correlation through measured orientation selection.
    2. Reduce equivalent-diameter dispersion through narrower radius
       distributions and weaker component merging.
    3. Increase complete-component count by reducing excessive edge clipping.
    4. Preserve nearest-neighbor spacing and exact two-void composition.

Revised performance has not been empirically validated.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_03_COMPOSITION_CONDITIONED_R1"

SIZE = 256
PAD = 12
N = 280
HALF = 8

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_DISK_PROPOSALS = 21500
MAX_REPAIR_PROPOSALS = 500

PHASE_COUNTS = {
    "0": 35023,
    "1": 30344,
    "2": 169,
}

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

DEVELOPMENT_MEANS = {
    "fiber.S2_x_minus_y_8": -0.016719695060483868,
    "fiber.centroid_nn_mean_px": 8.42211971597033,
    "fiber.complete": 483,
    "fiber.diameter_mean_px": 7.83380333252089,
    "fiber.diameter_sd_px": 3.043757753112587,
    "void.count4": 2,
    "void.diameter_mean_px": 10.368266195899075,
}

DEFAULTS = {
    "fiber_size_spread": 1.0,
    "fiber_organization": "parent",
    "void_dispersion": 1.0,
    "fiber_void_association": 0.0,
}

NUMERIC_BOUNDS = {
    "fiber_size_spread": (0.75, 1.30),
    "void_dispersion": (0.68, 1.44),
    "fiber_void_association": (-0.75, 0.75),
}

ORGANIZATION = {
    "parent": (0.60, (4.5, 15.0)),
    "dispersed": (0.18, (10.0, 10.0)),
    "clustered": (0.75, (8.0, 8.0)),
    "horizontal": (0.80, (4.0, 18.0)),
    "vertical": (0.65, (18.0, 4.0)),
}

# Each setting specifies:
# radius mean, radius SD, contact probability, axis stretch,
# organization strength, and boundary attenuation.
#
# The original radius dispersion and merging propensity produced
# excessive component-diameter variation. Smaller radius SDs and
# weaker merging are combined with slightly larger nominal radii.
#
# Boundary attenuation is deliberately moderate: fibers may still
# intersect the physical crop boundary.
PACKING_SETTINGS = (
    (3.50, 0.52, 0.10, 1.10, 1.00, 0.24),
    (3.55, 0.48, 0.09, 1.14, 1.05, 0.30),
    (3.45, 0.55, 0.11, 1.12, 0.95, 0.22),
    (3.60, 0.45, 0.07, 1.16, 1.15, 0.32),
    (3.50, 0.60, 0.08, 1.08, 0.90, 0.28),
    (3.45, 0.46, 0.13, 1.15, 1.10, 0.20),
    (3.55, 0.55, 0.08, 1.18, 1.20, 0.35),
    (3.50, 0.42, 0.12, 1.06, 0.85, 0.26),
    (3.40, 0.50, 0.15, 1.13, 1.00, 0.18),
)


def _component_data(mask):
    labels, count = ndi.label(mask)

    areas = np.bincount(
        labels.ravel(),
        minlength=count + 1,
    )
    areas[0] = 0

    boundary = np.unique(np.concatenate((
        labels[0, :],
        labels[-1, :],
        labels[:, 0],
        labels[:, -1],
    )))

    complete = np.ones(count + 1, dtype=bool)
    complete[0] = False
    complete[boundary] = False

    return labels, count, areas, complete


def _spans(labels):
    left = np.unique(labels[:, 0])
    right = np.unique(labels[:, -1])
    top = np.unique(labels[0, :])
    bottom = np.unique(labels[-1, :])

    spans_x = np.any(np.intersect1d(left, right) > 0)
    spans_y = np.any(np.intersect1d(top, bottom) > 0)

    return bool(spans_x), bool(spans_y)


def _component_rules(mask, max_extent, max_noise_fraction):
    if not mask.any():
        return True

    labels, count, areas, _ = _component_data(mask)

    noise_area = areas[(areas > 0) & (areas < 5)].sum()

    if noise_area > max_noise_fraction * mask.sum():
        return False

    if any(_spans(labels)):
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue

        height = extent[0].stop - extent[0].start
        width = extent[1].stop - extent[1].start

        if np.hypot(height, width) > max_extent:
            return False

    return count > 0


def _solid_is_admissible(void):
    labels, count = ndi.label(~void)

    return count == 1 and all(_spans(labels))


def _void_is_admissible(void, target_void):
    if int(void.sum()) != target_void:
        return False

    if not _solid_is_admissible(void):
        return False

    if target_void == 0:
        return True

    if not _component_rules(void, 80, 0.03):
        return False

    _, count, areas, complete = _component_data(void)

    if count != min(2, target_void):
        return False

    if not np.all(complete[1:]):
        return False

    if target_void >= 10 and areas[1:].min() < 5:
        return False

    return True


def _ranked_void(rng, area, cx, cy, dispersion):
    """Generate a connected irregular void by radial-field ranking."""
    result = np.zeros((SIZE, SIZE), dtype=bool)

    if area == 0:
        return result

    radius = np.sqrt(area / np.pi)
    aspect = rng.uniform(1.05, 1.65) * np.sqrt(dispersion)

    a = radius * np.sqrt(aspect)
    b = radius / np.sqrt(aspect)

    angle = rng.uniform(0.0, 2.0 * np.pi)
    phase3, phase5 = rng.uniform(0.0, 2.0 * np.pi, 2)

    y, x = np.ogrid[:SIZE, :SIZE]

    xx = x - cx
    yy = y - cy

    u = xx * np.cos(angle) + yy * np.sin(angle)
    v = -xx * np.sin(angle) + yy * np.cos(angle)

    uu = u / max(a, 0.5)
    vv = v / max(b, 0.5)

    theta = np.arctan2(vv, uu)
    radial = np.sqrt(uu**2 + vv**2)

    perturbation = (
        1.0
        + rng.uniform(0.06, 0.15)
        * np.cos(3.0 * theta + phase3)
        + rng.uniform(0.03, 0.09)
        * np.cos(5.0 * theta + phase5)
    )

    score = radial / perturbation

    selected = np.argsort(
        score.ravel(),
        kind="stable",
    )[:area]

    result.flat[selected] = True

    return result


def _void_split(rng, target_void):
    if target_void == 0:
        return ()

    if target_void == 1:
        return (1,)

    # For two complete voids with fixed total area A and target
    # mean equivalent diameter D:
    #
    # sqrt(A1) + sqrt(A2) = D * sqrt(pi).
    #
    # Solve the area split analytically, then introduce modest
    # stochastic variation rather than enforcing identical sizes.
    diameter = TARGETS["void.diameter_mean_px"]

    q = (np.pi * diameter**2 - target_void) / target_void

    if 0.0 <= q <= 1.0:
        fraction = 0.5 * (1.0 - np.sqrt(1.0 - q**2))
    else:
        fraction = 0.5

    fraction += rng.uniform(-0.025, 0.025)
    fraction = float(np.clip(fraction, 0.20, 0.50))

    first = int(np.clip(
        round(fraction * target_void),
        1,
        target_void - 1,
    ))

    areas = [first, target_void - first]

    if rng.random() < 0.5:
        areas.reverse()

    return tuple(areas)


def _make_voids(rng, dispersion, target_void):
    padded = np.zeros((N, N), dtype=bool)

    if target_void == 0:
        return padded

    areas = _void_split(rng, target_void)

    core = np.zeros((SIZE, SIZE), dtype=bool)

    margin = int(
        np.ceil(2.2 * np.sqrt(max(areas) / np.pi))
    ) + 3

    if 2 * margin >= SIZE:
        return padded

    centers = rng.uniform(
        margin,
        SIZE - 1 - margin,
        size=(len(areas), 2),
    )

    for area, (cx, cy) in zip(areas, centers):
        local = _ranked_void(
            rng,
            area,
            cx,
            cy,
            dispersion,
        )

        if np.any(
            local & ndi.binary_dilation(core, iterations=2)
        ):
            return padded

        core |= local

    padded[PAD:PAD + SIZE, PAD:PAD + SIZE] = core

    return padded


def _measure_void(void):
    _, count, areas, complete = _component_data(void)

    diameters = 2.0 * np.sqrt(areas[complete] / np.pi)

    return {
        "void.count4": float(count),
        "void.diameter_mean_px": (
            float(diameters.mean()) if diameters.size else 0.0
        ),
    }


def _repair_count(rng, fiber, void, target_area):
    """Complete the composition without creating or merging components."""
    deficit = target_area - int(fiber.sum())

    if deficit == 0:
        return True

    if deficit < 0 or deficit > 128:
        return False

    labels, count = ndi.label(fiber)

    if count == 0:
        return False

    areas = np.bincount(
        labels.ravel(),
        minlength=count + 1,
    )

    padded = np.pad(labels, 1, mode="constant")

    neighbors = np.stack((
        padded[:-2, 1:-1],
        padded[2:, 1:-1],
        padded[1:-1, :-2],
        padded[1:-1, 2:],
    ))

    largest = neighbors.max(axis=0)

    same_component = np.all(
        (neighbors == 0) | (neighbors == largest),
        axis=0,
    )

    candidates = (
        ~fiber
        & ~void
        & (largest > 0)
        & same_component
    )

    positions = np.argwhere(candidates)

    if not len(positions):
        return False

    adjacency_count = np.count_nonzero(neighbors, axis=0)
    component_area = areas[largest[candidates]]

    # Favor compact growth of smaller components, limiting the
    # contribution of terminal count correction to diameter SD.
    priority = (
        adjacency_count[candidates]
        + 0.65 * np.exp(-component_area / 65.0)
        + rng.uniform(0.0, 1.4, len(positions))
    )

    order = np.argsort(-priority, kind="stable")
    order = order[:MAX_REPAIR_PROPOSALS]

    for index in order:
        y, x = positions[index]

        values = []

        if y > 0:
            values.append(labels[y - 1, x])
        if y + 1 < SIZE:
            values.append(labels[y + 1, x])
        if x > 0:
            values.append(labels[y, x - 1])
        if x + 1 < SIZE:
            values.append(labels[y, x + 1])

        adjacent = {
            int(value) for value in values if value > 0
        }

        if len(adjacent) != 1:
            continue

        component = next(iter(adjacent))

        fiber[y, x] = True
        labels[y, x] = component

        deficit -= 1

        if deficit == 0:
            return True

    return False


def _boundary_weight(attenuation):
    """Reduce edge clipping without imposing an empty perimeter."""
    y, x = np.ogrid[:N, :N]

    distance_x = np.minimum(
        x - PAD,
        PAD + SIZE - 1 - x,
    )

    distance_y = np.minimum(
        y - PAD,
        PAD + SIZE - 1 - y,
    )

    distance = np.minimum(distance_x, distance_y)

    influence = np.exp(
        -np.maximum(distance, 0.0) / 4.0
    )

    weight = 1.0 - attenuation * influence

    # Retain a nonzero proposal probability outside the crop so
    # genuinely boundary-censored fiber sections remain possible.
    outside = np.maximum(-distance, 0.0)

    weight *= np.exp(-0.09 * outside)

    return weight


def _pack_fibers(rng, void, setting, parameters, target_area):
    (
        radius_mean,
        radius_sd,
        contact_rate,
        stretch,
        strength,
        attenuation,
    ) = setting

    fiber = np.zeros((N, N), dtype=bool)

    inner = np.zeros_like(fiber)
    inner[PAD:PAD + SIZE, PAD:PAD + SIZE] = True

    dy, dx = np.mgrid[-HALF:HALF + 1, -HALF:HALF + 1]

    organization = parameters["fiber_organization"]
    amplitude, sigma = ORGANIZATION[organization]

    if organization == "vertical":
        stretch = 1.0 / stretch

    elif organization == "dispersed":
        stretch = 1.0 + 0.35 * (stretch - 1.0)

    field = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=sigma,
        mode="reflect",
    )

    field /= field.std() + 1e-12

    secondary = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=6.0,
        mode="reflect",
    )

    secondary /= secondary.std() + 1e-12

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros_like(field)

    density = np.exp(np.clip(
        amplitude * strength * field
        + 0.15 * secondary
        + parameters["fiber_void_association"] * near_void,
        -4.0,
        4.0,
    ))

    density *= _boundary_weight(attenuation)

    weights = density[HALF:-HALF, HALF:-HALF].ravel()
    width = N - 2 * HALF

    proposals = rng.choice(
        weights.size,
        size=MAX_DISK_PROPOSALS,
        p=weights / weights.sum(),
    )

    radii = np.clip(
        rng.normal(
            radius_mean,
            radius_sd * parameters["fiber_size_spread"],
            size=MAX_DISK_PROPOSALS,
        ),
        2.30,
        5.35,
    )

    offsets = rng.uniform(
        -0.5,
        0.5,
        size=(MAX_DISK_PROPOSALS, 2),
    )

    stretches = np.clip(
        stretch * np.exp(
            rng.normal(0.0, 0.055, MAX_DISK_PROPOSALS)
        ),
        0.80,
        1.27,
    )

    angles = rng.normal(
        0.0,
        0.38,
        MAX_DISK_PROPOSALS,
    )

    cosines = np.cos(angles)
    sines = np.sin(angles)

    area = 0
    misses = 0
    want_contact = False

    for k, index in enumerate(proposals):
        remaining = target_area - area

        if remaining <= 45:
            break

        cy, cx = divmod(int(index), width)

        cy += HALF
        cx += HALF

        sl = np.s_[
            cy - HALF:cy + HALF + 1,
            cx - HALF:cx + HALF + 1,
        ]

        ox, oy = offsets[k]

        xx = dx - ox
        yy = dy - oy

        u = xx * cosines[k] + yy * sines[k]
        v = -xx * sines[k] + yy * cosines[k]

        dist2 = (
            (u / stretches[k])**2
            + (v * stretches[k])**2
        )

        disk = dist2 <= radii[k]**2

        local = fiber[sl]
        local_void = void[sl]
        local_inner = inner[sl]

        disk_area = int(np.count_nonzero(disk))

        misses += 1

        if disk_area == 0:
            continue

        overlap = int(np.count_nonzero(disk & local))

        # Reduce overlap and coalescence, but retain sufficient
        # flexibility for exact high-density packing.
        overlap_limit = 0.085 if misses < 150 else 0.11

        if overlap > overlap_limit * disk_area:
            continue

        if np.count_nonzero(disk & local_void) > 0.10 * disk_area:
            continue

        disk &= ~local_void

        fresh = disk & ~local & local_inner
        gain = int(np.count_nonzero(fresh))

        if gain < 5 or gain > remaining:
            continue

        expanded = disk.copy()

        expanded[1:, :] |= disk[:-1, :]
        expanded[:-1, :] |= disk[1:, :]
        expanded[:, 1:] |= disk[:, :-1]
        expanded[:, :-1] |= disk[:, 1:]

        touching = expanded & local
        contact = bool(touching.any())

        if contact:
            if not want_contact and misses < 165:
                continue

            if organization in (
                "parent",
                "horizontal",
                "vertical",
            ):
                tx = float(dx[touching].mean() - ox)
                ty = float(dy[touching].mean() - oy)

                if organization == "vertical":
                    unfavorable = abs(tx) > abs(ty)
                else:
                    unfavorable = abs(ty) > abs(tx)

                if unfavorable and misses < 80:
                    if rng.random() < 0.55:
                        continue

            # Suppress placements joining fibers on opposing sides
            # of a proposed disk. Such bridges disproportionately
            # increase the large-component tail of the distribution.
            if misses < 120:
                tx = dx[touching] - ox
                ty = dy[touching] - oy

                norm = np.sqrt(tx**2 + ty**2)
                valid = norm > 0.5

                if np.count_nonzero(valid) >= 2:
                    directional_resultant = np.hypot(
                        np.mean(tx[valid] / norm[valid]),
                        np.mean(ty[valid] / norm[valid]),
                    )

                    if directional_resultant < 0.35:
                        if rng.random() < 0.80:
                            continue

        elif want_contact and misses < 35:
            continue

        local |= disk

        area += gain
        misses = 0

        want_contact = bool(
            rng.random() < contact_rate
        )

    core = fiber[
        PAD:PAD + SIZE,
        PAD:PAD + SIZE,
    ].copy()

    core_void = void[
        PAD:PAD + SIZE,
        PAD:PAD + SIZE,
    ]

    if not _repair_count(
        rng,
        core,
        core_void,
        target_area,
    ):
        return None

    if int(core.sum()) != target_area:
        return None

    if np.any(core & core_void):
        return None

    if not _component_rules(core, 128, 0.03):
        return None

    return core


def _s2_difference(fiber):
    """Horizontal minus vertical finite, unwrapped S2 at lag eight."""
    lag = 8

    horizontal = np.mean(
        fiber[:, :-lag] & fiber[:, lag:]
    )

    vertical = np.mean(
        fiber[:-lag, :] & fiber[lag:, :]
    )

    return float(horizontal - vertical)


def _measure_fiber(fiber):
    labels, count, areas, complete = _component_data(fiber)

    component_ids = np.flatnonzero(complete)
    component_areas = areas[component_ids]

    diameters = 2.0 * np.sqrt(
        component_areas / np.pi
    )

    if len(component_ids) >= 2:
        yy, xx = np.nonzero(fiber)
        pixel_labels = labels[yy, xx]

        sum_y = np.bincount(
            pixel_labels,
            weights=yy,
            minlength=count + 1,
        )

        sum_x = np.bincount(
            pixel_labels,
            weights=xx,
            minlength=count + 1,
        )

        centroids = np.column_stack((
            sum_x[component_ids] / component_areas,
            sum_y[component_ids] / component_areas,
        ))

        distances, _ = cKDTree(
            centroids
        ).query(centroids, k=2)

        nn_mean = float(distances[:, 1].mean())

    else:
        nn_mean = float(SIZE)

    return {
        "fiber.S2_x_minus_y_8": _s2_difference(fiber),
        "fiber.centroid_nn_mean_px": nn_mean,
        "fiber.complete": float(len(component_ids)),
        "fiber.diameter_mean_px": (
            float(diameters.mean()) if diameters.size else 0.0
        ),
        "fiber.diameter_sd_px": (
            float(diameters.std()) if diameters.size else 0.0
        ),
    }


def _orient_candidate(rng, fiber, void, metrics, organization):
    """Select the physical orientation using actual pair occupancy.

    Dense packing can produce an S2 sign opposite to that suggested
    by individual ellipse orientation. Transposition reverses the
    measured S2 difference exactly, while preserving composition,
    component diameters, centroid distances, and connectivity.

    This operation selects the orientation of a single newly
    generated packing; it does not create another packing candidate.
    Fiber and void phases are transformed together.
    """
    if organization == "parent":
        target = TARGETS["fiber.S2_x_minus_y_8"]
        observed = metrics["fiber.S2_x_minus_y_8"]

        transpose = (
            abs(-observed - target)
            < abs(observed - target)
        )

        if transpose:
            fiber = fiber.T
            void = void.T

    # Independent reflections preserve S2 and every other visible
    # descriptor while avoiding a preferred reflection direction.
    if rng.random() < 0.5:
        fiber = fiber[::-1, :]
        void = void[::-1, :]

    if rng.random() < 0.5:
        fiber = fiber[:, ::-1]
        void = void[:, ::-1]

    fiber = fiber.copy()
    void = void.copy()

    # Recompute the directional descriptor from the actual oriented
    # raster rather than relying on the nominal packing orientation.
    metrics = metrics.copy()
    metrics["fiber.S2_x_minus_y_8"] = _s2_difference(fiber)

    return fiber, void, metrics


def _score(metrics):
    """Registered mean absolute normalized structural error."""
    errors = [
        abs(metrics[name] - target) / SCALES[name]
        for name, target in TARGETS.items()
        if target is not None
    ]

    return float(np.mean(errors))


def _adaptive_setting(rng, previous_setting, metrics):
    (
        radius,
        spread,
        contact,
        stretch,
        strength,
        attenuation,
    ) = previous_setting

    count_error = (
        TARGETS["fiber.complete"]
        - metrics["fiber.complete"]
    )

    mean_error = (
        TARGETS["fiber.diameter_mean_px"]
        - metrics["fiber.diameter_mean_px"]
    )

    spread_error = (
        TARGETS["fiber.diameter_sd_px"]
        - metrics["fiber.diameter_sd_px"]
    )

    nn_error = (
        TARGETS["fiber.centroid_nn_mean_px"]
        - metrics["fiber.centroid_nn_mean_px"]
    )

    anisotropy_error = (
        abs(TARGETS["fiber.S2_x_minus_y_8"])
        - abs(metrics["fiber.S2_x_minus_y_8"])
    )

    # Reduce radius dispersion directly when the component-size
    # distribution is too broad. Contact probability is adjusted
    # independently to control merging.
    spread = np.clip(
        spread
        + 0.17 * spread_error
        + rng.normal(0.0, 0.025),
        0.30,
        0.80,
    )

    contact = np.clip(
        contact
        - 0.00065 * count_error
        + 0.055 * spread_error
        + rng.normal(0.0, 0.012),
        0.035,
        0.23,
    )

    radius = np.clip(
        radius
        - 0.0014 * count_error
        + 0.11 * mean_error
        + 0.035 * nn_error
        + rng.normal(0.0, 0.030),
        3.20,
        3.80,
    )

    # Increasing complete-component count through less edge
    # clipping is preferable to generating excessive small fibers.
    attenuation = np.clip(
        attenuation
        + 0.0020 * count_error
        + 0.035 * mean_error
        + rng.normal(0.0, 0.025),
        0.08,
        0.52,
    )

    # Orientation selection controls the sign; these parameters
    # regulate the magnitude of the directional correlation.
    stretch = np.clip(
        stretch
        + 2.2 * anisotropy_error
        + rng.normal(0.0, 0.012),
        1.00,
        1.24,
    )

    strength = np.clip(
        strength
        + 8.0 * anisotropy_error
        - 0.12 * nn_error
        + rng.normal(0.0, 0.065),
        0.60,
        1.55,
    )

    return (
        float(radius),
        float(spread),
        float(contact),
        float(stretch),
        float(strength),
        float(attenuation),
    )


def _jitter_setting(rng, base):
    return (
        float(np.clip(
            base[0] + rng.normal(0.0, 0.025),
            3.20,
            3.80,
        )),
        float(np.clip(
            base[1] + rng.normal(0.0, 0.025),
            0.30,
            0.80,
        )),
        float(np.clip(
            base[2] + rng.normal(0.0, 0.010),
            0.035,
            0.23,
        )),
        float(np.clip(
            base[3] + rng.normal(0.0, 0.008),
            1.00,
            1.24,
        )),
        float(np.clip(
            base[4] + rng.normal(0.0, 0.040),
            0.60,
            1.55,
        )),
        float(np.clip(
            base[5] + rng.normal(0.0, 0.025),
            0.08,
            0.52,
        )),
    )


def _validate_parameters(parameters):
    parameters = parameters.copy()

    counts = parameters.pop(
        "phase_counts",
        PHASE_COUNTS.copy(),
    )

    if (
        not isinstance(counts, dict)
        or counts.keys() != PHASE_COUNTS.keys()
    ):
        raise ValueError(
            "Expected native phase counts with string phase IDs"
        )

    minimum = {"0": 1, "1": 1, "2": 0}

    if any(
        type(value) is not int or value < minimum[key]
        for key, value in counts.items()
    ):
        raise ValueError("Invalid native pixel phase counts")

    if sum(counts.values()) != SIZE**2:
        raise ValueError("Phase counts must sum to 65536")

    options = DEFAULTS | parameters

    if options.keys() != DEFAULTS.keys():
        raise ValueError("Unknown F1 parameter")

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown F1 fiber organization")

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            type(value) not in (int, float)
            or not lower <= value <= upper
        ):
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    return counts, options


def generate_microstructure(seed, parameters):
    """Return a finite 256 x 256 uint8 categorical microstructure."""
    counts, options = _validate_parameters(parameters)

    target_area = counts["1"]
    target_void = counts["2"]

    rng = np.random.default_rng(seed)

    void = None
    void_metrics = None

    for _ in range(MAX_VOID_FIELDS):
        candidate = _make_voids(
            rng,
            options["void_dispersion"],
            target_void,
        )

        core = candidate[
            PAD:PAD + SIZE,
            PAD:PAD + SIZE,
        ]

        if _void_is_admissible(core, target_void):
            void = candidate
            void_metrics = _measure_void(core)
            break

    if void is None:
        raise RuntimeError(
            "F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED"
        )

    core_void = void[
        PAD:PAD + SIZE,
        PAD:PAD + SIZE,
    ]

    best_fiber = None
    best_void = None
    best_score = np.inf

    best_metrics = None
    best_setting = None

    candidate_order = rng.permutation(
        len(PACKING_SETTINGS)
    )

    for k in range(MAX_CANDIDATES):
        if k < len(PACKING_SETTINGS):
            base = PACKING_SETTINGS[
                int(candidate_order[k])
            ]

            setting = _jitter_setting(rng, base)

        elif best_metrics is not None:
            setting = _adaptive_setting(
                rng,
                best_setting,
                best_metrics,
            )

        else:
            # Conservative fallback within the original successful
            # packing regime, with reduced nominal radius dispersion.
            setting = _jitter_setting(
                rng,
                (3.40, 0.60, 0.16, 1.10, 0.80, 0.12),
            )

        fiber = _pack_fibers(
            rng,
            void,
            setting,
            options,
            target_area,
        )

        if fiber is None:
            continue

        metrics = _measure_fiber(fiber)

        fiber, oriented_void, metrics = _orient_candidate(
            rng,
            fiber,
            core_void,
            metrics,
            options["fiber_organization"],
        )

        metrics.update(void_metrics)

        score = _score(metrics)

        if score < best_score:
            best_fiber = fiber
            best_void = oriented_void

            best_score = score
            best_metrics = metrics
            best_setting = setting

        # Accept early only for close agreement across the
        # registered descriptors, including directional correlation.
        if (
            best_score < 0.040
            and abs(
                best_metrics["fiber.S2_x_minus_y_8"]
                - TARGETS["fiber.S2_x_minus_y_8"]
            ) < 0.003
            and abs(
                best_metrics["fiber.diameter_sd_px"]
                - TARGETS["fiber.diameter_sd_px"]
            ) < 0.15
        ):
            break

    if best_fiber is None:
        raise RuntimeError(
            "F1_BOUNDED_PACKING_EXHAUSTED"
        )

    if np.any(best_fiber & best_void):
        raise RuntimeError("F1_PHASE_OVERLAP_FAILURE")

    result = np.zeros(
        (SIZE, SIZE),
        dtype=np.uint8,
    )

    result[best_fiber] = 1
    result[best_void] = 2

    actual_counts = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected_counts = np.array(
        [
            counts["0"],
            counts["1"],
            counts["2"],
        ],
        dtype=np.int64,
    )

    if not np.array_equal(
        actual_counts,
        expected_counts,
    ):
        raise RuntimeError(
            "F1_EXACT_COMPOSITION_FAILURE"
        )

    if not _component_rules(
        result == 1,
        128,
        0.03,
    ):
        raise RuntimeError(
            "F1_FIBER_COMPONENT_FAILURE"
        )

    if not _void_is_admissible(
        result == 2,
        target_void,
    ):
        raise RuntimeError(
            "F1_VOID_COMPONENT_FAILURE"
        )

    if not _solid_is_admissible(result == 2):
        raise RuntimeError(
            "F1_SOLID_CONNECTIVITY_FAILURE"
        )

    return result
