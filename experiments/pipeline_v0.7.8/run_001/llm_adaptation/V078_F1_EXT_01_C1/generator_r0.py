"""Composition-conditioned stochastic reconstruction for F1_EXT_01.

Uses polydisperse, approximately circular fiber cross-sections, anisotropic
spatial organization, controlled fiber contacts, and a boundary-censored
void. Candidate selection uses only the supplied structural descriptors.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_01_COMPOSITION_CONDITIONED_R0"

SIZE = 256
PAD = 16
N = 288
PATCH = 9

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PROPOSALS = 22000
TERMINAL_BUDGET = 32

DEFAULT_COUNTS = {"0": 34888, "1": 30555, "2": 93}

TARGET_COUNT = 388
TARGET_MEAN = 8.577050985371647
TARGET_STD = 3.3690862278372733
TARGET_NN = 8.89663889502442
TARGET_S2 = 0.012774067540322592
TARGET_VOID_COUNT = 1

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

# Density amplitude multiplier, Gaussian correlation lengths (y, x),
# and directional contact preference.
ORGANIZATION = {
    "parent": (1.00, (4.5, 18.0), 1.00),
    "dispersed": (0.55, (7.0, 16.0), 0.80),
    "clustered": (1.35, (4.5, 18.0), 1.00),
    "horizontal": (1.15, (3.0, 22.0), 1.15),
    "vertical": (1.15, (22.0, 3.0), -1.00),
}

# Radius mean, radius SD, contact rate, directional contact bias,
# density-field amplitude, and horizontal stretch.
CANDIDATES = (
    (3.70, 0.72, 0.30, 0.76, 0.70, 1.035),
    (3.80, 0.66, 0.29, 0.82, 0.85, 1.055),
    (3.65, 0.76, 0.36, 0.88, 0.80, 1.035),
    (3.90, 0.64, 0.24, 0.70, 0.95, 1.070),
    (3.75, 0.85, 0.28, 0.62, 0.55, 1.020),
    (3.55, 0.76, 0.40, 0.92, 0.95, 1.060),
    (3.85, 0.78, 0.32, 0.88, 0.65, 1.085),
    (3.65, 0.60, 0.33, 0.50, 1.10, 1.050),
)


def _spans(labels):
    left_right = np.intersect1d(labels[:, 0], labels[:, -1])
    top_bottom = np.intersect1d(labels[0, :], labels[-1, :])
    return bool(np.any(left_right > 0)), bool(np.any(top_bottom > 0))


def _component_admissible(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask)

    if count == 0:
        return not mask.any()

    areas = np.bincount(labels.ravel())[1:]

    # Conservatively treat regions smaller than five pixels as noise.
    noise_fraction = areas[areas < 5].sum() / areas.sum()

    if noise_fraction > max_noise_fraction:
        return False

    if any(_spans(labels)):
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue
        if max(s.stop - s.start for s in extent) > max_extent:
            return False

    return True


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

    if ndi.label(void)[1] != TARGET_VOID_COUNT:
        return False

    if not _component_admissible(void, 80, 0.03):
        return False

    # A nonempty void phase with one region and an undefined complete-region
    # diameter suggests that the observed void is boundary-censored.
    return bool(
        void[0, :].any()
        or void[-1, :].any()
        or void[:, 0].any()
        or void[:, -1].any()
    )


def _make_voids(rng, dispersion, target_void):
    result = np.zeros((N, N), dtype=bool)

    if target_void == 0:
        return result

    y, x = np.ogrid[:SIZE, :SIZE]

    side = int(rng.integers(0, 4))
    tangential_center = rng.uniform(12.0, SIZE - 13.0)

    equivalent_radius = np.sqrt(target_void / np.pi)
    normal_center = rng.uniform(
        -0.55 * equivalent_radius,
        0.45 * equivalent_radius,
    )

    if side == 0:
        normal = y - normal_center
        tangent = x - tangential_center
    elif side == 1:
        normal = SIZE - 1 - y - normal_center
        tangent = x - tangential_center
    elif side == 2:
        normal = x - normal_center
        tangent = y - tangential_center
    else:
        normal = SIZE - 1 - x - normal_center
        tangent = y - tangential_center

    a = equivalent_radius * rng.uniform(1.0, 1.6)
    a *= np.sqrt(dispersion)

    b = equivalent_radius * rng.uniform(0.8, 1.3)
    b /= np.sqrt(dispersion)

    angle = rng.uniform(-0.30, 0.30)
    u = tangent * np.cos(angle) + normal * np.sin(angle)
    v = -tangent * np.sin(angle) + normal * np.cos(angle)

    field = 1.0 - (u / a)**2 - (v / b)**2

    # Smooth perturbation produces an irregular thresholded pore rather
    # than a perfectly analytic ellipse.
    noise = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=rng.uniform(1.2, 2.0),
        mode="reflect",
    )

    field += 0.085 * noise / (noise.std() + 1e-12)

    order = np.argsort(
        -field.ravel(),
        kind="stable",
    )[:target_void]

    core = np.zeros((SIZE, SIZE), dtype=bool)
    core.flat[order] = True

    result[PAD:PAD + SIZE, PAD:PAD + SIZE] = core
    return result


def _density_field(rng, void, strength, parameters):
    multiplier, sigma, _ = ORGANIZATION[
        parameters["fiber_organization"]
    ]

    field = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=sigma,
        mode="reflect",
    )

    field /= field.std() + 1e-12

    exponent = strength * multiplier * field

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 5.0
        )
        exponent += parameters["fiber_void_association"] * near_void

    density = np.exp(np.clip(exponent, -3.0, 3.0))
    density /= density.mean()

    # Uniform contribution prevents strongly depleted regions from
    # becoming inaccessible during late-stage packing.
    density = 0.30 + 0.70 * density

    return density


def _terminal_fill(rng, fiber, void, target_area):
    """Complete a small area deficit without merging existing components."""
    remaining = target_area - int(fiber.sum())

    if remaining < 0 or remaining > TERMINAL_BUDGET:
        return None

    if remaining == 0:
        return fiber.copy()

    labels, count = ndi.label(fiber)

    if count == 0:
        return None

    padded = np.pad(labels, 1, mode="constant")
    core = padded[1:-1, 1:-1]
    sentinel = count + 1

    for _ in range(remaining):
        neighbors = np.stack(
            (
                padded[:-2, 1:-1],
                padded[2:, 1:-1],
                padded[1:-1, :-2],
                padded[1:-1, 2:],
            ),
            axis=0,
        )

        maximum = neighbors.max(axis=0)
        minimum = np.where(
            neighbors > 0,
            neighbors,
            sentinel,
        ).min(axis=0)

        neighbor_count = np.count_nonzero(neighbors, axis=0)

        safe = (
            (core == 0)
            & ~void
            & (maximum > 0)
            & (minimum == maximum)
        )

        # Prefer compact boundary growth over isolated protrusions.
        compact = safe & (neighbor_count >= 2)

        choices = np.flatnonzero(compact)

        if choices.size == 0:
            choices = np.flatnonzero(safe)

        if choices.size == 0:
            return None

        index = int(choices[rng.integers(choices.size)])
        y, x = divmod(index, SIZE)

        core[y, x] = maximum[y, x]

    result = core > 0

    if int(result.sum()) != target_area:
        return None

    return result


def _pack_fibers(rng, void, specification, parameters, target_area):
    radius_mean, radius_sd, contact_rate, bias, strength, stretch = (
        specification
    )

    fiber = np.zeros((N, N), dtype=bool)
    inner = np.zeros((N, N), dtype=bool)
    inner[PAD:PAD + SIZE, PAD:PAD + SIZE] = True

    dy, dx = np.mgrid[
        -PATCH:PATCH + 1,
        -PATCH:PATCH + 1,
    ]

    density = _density_field(
        rng,
        void,
        strength,
        parameters,
    )

    _, _, directional_multiplier = ORGANIZATION[
        parameters["fiber_organization"]
    ]

    direction = np.sign(directional_multiplier)
    directional_bias = min(
        0.97,
        bias * abs(directional_multiplier),
    )

    if direction < 0:
        stretch = 1.0 / stretch

    width = N - 2 * PATCH
    weights = density[
        PATCH:N - PATCH,
        PATCH:N - PATCH,
    ].ravel()

    proposal_budget = MAX_PROPOSALS - TERMINAL_BUDGET

    proposals = rng.choice(
        weights.size,
        size=proposal_budget,
        p=weights / weights.sum(),
    )

    radii = np.clip(
        rng.normal(
            radius_mean,
            radius_sd * parameters["fiber_size_spread"],
            size=proposal_budget,
        ),
        2.05,
        6.25,
    )

    offsets = rng.uniform(
        -0.5,
        0.5,
        size=(proposal_budget, 2),
    )

    local_stretches = stretch * np.exp(
        rng.normal(0.0, 0.025, size=proposal_budget)
    )

    local_stretches = np.clip(local_stretches, 0.88, 1.14)

    area = 0
    misses = 0
    want_contact = False

    for k, index in enumerate(proposals):
        remaining = target_area - area

        if remaining <= TERMINAL_BUDGET:
            break

        cy, cx = divmod(int(index), width)
        cy += PATCH
        cx += PATCH

        sl = np.s_[
            cy - PATCH:cy + PATCH + 1,
            cx - PATCH:cx + PATCH + 1,
        ]

        ox, oy = offsets[k]
        sx = dx - ox
        sy = dy - oy
        local_stretch = local_stretches[k]

        # Area-preserving, weakly anisotropic cross-sections.
        # Shapes remain close to circles.
        dist2 = (
            (sx / local_stretch)**2
            + (sy * local_stretch)**2
        )

        disk = dist2 <= radii[k]**2

        local = fiber[sl]
        disk_area = int(np.count_nonzero(disk))
        misses += 1

        if disk_area == 0:
            continue

        if np.any(disk & void[sl]):
            continue

        overlap = int(np.count_nonzero(disk & local))

        if overlap > 0.12 * disk_area:
            continue

        fresh = disk & ~local & inner[sl]
        gain = int(np.count_nonzero(fresh))

        if gain == 0 or gain > remaining:
            continue

        # Four-neighbor contact halo, including direct overlap.
        halo = disk.copy()
        halo[1:, :] |= disk[:-1, :]
        halo[:-1, :] |= disk[1:, :]
        halo[:, 1:] |= disk[:, :-1]
        halo[:, :-1] |= disk[:, 1:]

        touching = local & halo
        contact = bool(touching.any())

        # Prefer the intended contact regime, with bounded relaxation
        # when the available free space becomes restrictive.
        if contact != want_contact and misses < 55:
            continue

        if contact and misses < 80:
            horizontal_moment = np.sum(sx[touching]**2)
            vertical_moment = np.sum(sy[touching]**2)

            total_moment = horizontal_moment + vertical_moment

            if total_moment > 0:
                if direction >= 0:
                    unfavorable = vertical_moment / total_moment
                else:
                    unfavorable = horizontal_moment / total_moment

                acceptance = 1.0 - directional_bias * unfavorable

                if rng.random() > acceptance:
                    continue

        local |= disk
        area += gain
        misses = 0

        want_contact = bool(rng.random() < contact_rate)

    core = fiber[
        PAD:PAD + SIZE,
        PAD:PAD + SIZE,
    ].copy()

    core_void = void[
        PAD:PAD + SIZE,
        PAD:PAD + SIZE,
    ]

    actual_area = int(core.sum())

    if actual_area != area:
        return None

    if target_area - actual_area > TERMINAL_BUDGET:
        return None

    return _terminal_fill(
        rng,
        core,
        core_void,
        target_area,
    )


def _measure(fiber, void):
    labels, count = ndi.label(fiber)
    areas = np.bincount(labels.ravel())

    boundary_ids = np.unique(
        np.concatenate(
            (
                labels[0, :],
                labels[-1, :],
                labels[:, 0],
                labels[:, -1],
            )
        )
    )

    complete = np.ones(count + 1, dtype=bool)
    complete[boundary_ids] = False
    complete[0] = False

    complete_ids = np.flatnonzero(complete)
    complete_areas = areas[complete_ids]

    if complete_ids.size < 2:
        return None

    diameters = 2.0 * np.sqrt(complete_areas / np.pi)

    centroids = np.asarray(
        ndi.center_of_mass(
            fiber,
            labels,
            complete_ids.tolist(),
        ),
        dtype=float,
    )

    distances, _ = cKDTree(centroids).query(
        centroids,
        k=2,
    )

    s2_x = np.mean(fiber[:, :-8] & fiber[:, 8:])
    s2_y = np.mean(fiber[:-8, :] & fiber[8:, :])

    return {
        "fiber.complete": int(complete_ids.size),
        "fiber.diameter_mean_px": float(diameters.mean()),
        "fiber.diameter_sd_px": float(diameters.std(ddof=0)),
        "fiber.centroid_nn_mean_px": float(distances[:, 1].mean()),
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
        "void.count4": int(ndi.label(void)[1]),
    }


def _score(metrics):
    # Equally weighted absolute normalized errors over all six defined
    # target descriptors. The undefined void diameter is omitted.
    errors = (
        abs(metrics["fiber.complete"] - TARGET_COUNT) / 80.0,
        abs(metrics["fiber.diameter_mean_px"] - TARGET_MEAN) / 2.0,
        abs(metrics["fiber.diameter_sd_px"] - TARGET_STD) / 1.5,
        abs(metrics["fiber.centroid_nn_mean_px"] - TARGET_NN) / 3.0,
        abs(metrics["fiber.S2_x_minus_y_8"] - TARGET_S2) / 0.025,
        abs(metrics["void.count4"] - TARGET_VOID_COUNT) / 3.0,
    )

    return float(np.mean(errors))


def _adapt_specification(rng, specification, metrics):
    radius, spread, contact, bias, strength, stretch = specification

    count_error = metrics["fiber.complete"] - TARGET_COUNT
    mean_error = TARGET_MEAN - metrics["fiber.diameter_mean_px"]
    std_error = TARGET_STD - metrics["fiber.diameter_sd_px"]
    nn_error = TARGET_NN - metrics["fiber.centroid_nn_mean_px"]
    s2_error = TARGET_S2 - metrics["fiber.S2_x_minus_y_8"]

    radius = np.clip(
        radius
        + 0.0015 * count_error
        + 0.12 * mean_error
        + 0.035 * nn_error
        + rng.normal(0.0, 0.045),
        3.35,
        4.15,
    )

    spread = np.clip(
        spread
        + 0.11 * std_error
        + rng.normal(0.0, 0.055),
        0.48,
        1.05,
    )

    contact = np.clip(
        contact
        + 0.0007 * count_error
        + 0.035 * std_error
        + rng.normal(0.0, 0.025),
        0.16,
        0.46,
    )

    bias = np.clip(
        bias
        + 9.0 * s2_error
        + rng.normal(0.0, 0.065),
        0.20,
        0.96,
    )

    strength = np.clip(
        strength
        + 12.0 * s2_error
        - 0.12 * nn_error
        + rng.normal(0.0, 0.085),
        0.30,
        1.35,
    )

    stretch = np.clip(
        stretch
        + 1.8 * s2_error
        + rng.normal(0.0, 0.012),
        0.99,
        1.11,
    )

    return (
        float(radius),
        float(spread),
        float(contact),
        float(bias),
        float(strength),
        float(stretch),
    )


def generate_microstructure(seed, parameters):
    parameters = parameters.copy()
    counts = parameters.pop("phase_counts", DEFAULT_COUNTS)

    if not isinstance(counts, dict):
        raise ValueError("Expected a native phase-count dictionary")

    if set(counts) != {"0", "1", "2"}:
        raise ValueError("Expected string phase IDs 0, 1, and 2")

    minimum = {"0": 1, "1": 1, "2": 0}

    for key, value in counts.items():
        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, (int, np.integer))
            or value < minimum[key]
        ):
            raise ValueError("Invalid native phase counts")

    if sum(counts.values()) != SIZE**2:
        raise ValueError("Phase counts must sum to 65536")

    target_area = int(counts["1"])
    target_void = int(counts["2"])

    options = DEFAULTS | parameters

    if options.keys() != DEFAULTS.keys():
        raise ValueError("Unknown F1 parameter")

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown fiber organization")

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(
                value,
                (int, float, np.integer, np.floating),
            )
            or not lower <= value <= upper
        ):
            raise ValueError(f"F1 parameter outside bounds: {name}")

    rng = np.random.default_rng(seed)

    for _ in range(MAX_VOID_FIELDS):
        void = _make_voids(
            rng,
            options["void_dispersion"],
            target_void,
        )

        core_void = void[
            PAD:PAD + SIZE,
            PAD:PAD + SIZE,
        ].copy()

        if _void_is_admissible(core_void, target_void):
            break
    else:
        raise RuntimeError("F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED")

    best = None
    best_score = np.inf
    best_metrics = None
    best_specification = None

    for k in range(MAX_CANDIDATES):
        if k < len(CANDIDATES):
            specification = CANDIDATES[k]

        elif best_specification is not None:
            specification = _adapt_specification(
                rng,
                best_specification,
                best_metrics,
            )

        else:
            specification = (
                float(rng.uniform(3.45, 3.95)),
                float(rng.uniform(0.58, 0.88)),
                float(rng.uniform(0.22, 0.39)),
                float(rng.uniform(0.55, 0.94)),
                float(rng.uniform(0.55, 1.05)),
                float(rng.uniform(1.01, 1.08)),
            )

        fiber = _pack_fibers(
            rng,
            void,
            specification,
            options,
            target_area,
        )

        if fiber is None:
            continue

        if int(fiber.sum()) != target_area:
            continue

        if np.any(fiber & core_void):
            continue

        if not _component_admissible(fiber, 128, 0.03):
            continue

        metrics = _measure(fiber, core_void)

        if metrics is None:
            continue

        score = _score(metrics)

        if score < best_score:
            best = fiber.copy()
            best_score = score
            best_metrics = metrics
            best_specification = specification

        if best_score < 0.025:
            break

    if best is None:
        raise RuntimeError("F1_BOUNDED_PACKING_EXHAUSTED")

    result = np.zeros((SIZE, SIZE), dtype=np.uint8)
    result[best] = 1
    result[core_void] = 2

    observed = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected = np.asarray(
        [counts["0"], counts["1"], counts["2"]],
        dtype=np.int64,
    )

    if not np.array_equal(observed, expected):
        raise RuntimeError("F1_EXACT_COMPOSITION_FAILURE")

    if not _solid_is_admissible(result == 2):
        raise RuntimeError("F1_SOLID_TOPOLOGY_FAILURE")

    if not _component_admissible(result == 1, 128, 0.03):
        raise RuntimeError("F1_FIBER_TOPOLOGY_FAILURE")

    if not _void_is_admissible(result == 2, target_void):
        raise RuntimeError("F1_VOID_TOPOLOGY_FAILURE")

    return result
