"""Composition-conditioned stochastic reconstruction of F1_EXT_04."""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_04_R0"
SIZE = 256
PAD = 16
N = 288
PATCH = 10
MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PROPOSALS = 22000

PHASE_COUNTS = {"0": 34252, "1": 30692, "2": 592}

TARGETS = {
    "fiber.S2_x_minus_y_8": 0.022082913306451624,
    "fiber.centroid_nn_mean_px": 9.059487625284108,
    "fiber.complete": 372,
    "fiber.diameter_mean_px": 8.657335624168645,
    "fiber.diameter_sd_px": 3.2246955873593652,
    "void.count4": 1,
    "void.diameter_mean_px": 27.45465007031079,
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
    "parent": (0.38, (7, 19)),
    "dispersed": (0.14, (12, 12)),
    "clustered": (0.55, (8, 18)),
    "horizontal": (0.45, (6, 22)),
    "vertical": (0.45, (18, 8)),
}

# Candidate parameters:
# radius mean, radius SD, contact probability, aspect ratio,
# density-field strength multiplier.
INITIAL_CANDIDATES = (
    (3.85, 0.65, 0.30, 1.30, 1.00),
    (3.95, 0.75, 0.30, 1.40, 1.10),
    (4.05, 0.65, 0.24, 1.35, 0.90),
    (3.75, 0.75, 0.36, 1.45, 1.15),
    (3.95, 0.85, 0.34, 1.20, 1.25),
    (4.10, 0.60, 0.28, 1.55, 1.00),
)

CANDIDATE_BOUNDS = (
    (3.35, 4.65),
    (0.45, 1.15),
    (0.12, 0.46),
    (1.00, 1.85),
    (0.45, 1.80),
)


def _core(array):
    return array[PAD:PAD + SIZE, PAD:PAD + SIZE]


def _component_information(mask):
    labels, count = ndi.label(mask)
    areas = np.bincount(labels.ravel(), minlength=count + 1)
    areas[0] = 0

    edge_ids = np.unique(np.concatenate((
        labels[0, :],
        labels[-1, :],
        labels[:, 0],
        labels[:, -1],
    )))

    complete = np.ones(count + 1, dtype=bool)
    complete[0] = False
    complete[edge_ids] = False

    return labels, count, areas, complete


def _spans(labels):
    left_right = np.intersect1d(labels[:, 0], labels[:, -1])
    top_bottom = np.intersect1d(labels[0, :], labels[-1, :])

    return bool(
        np.any(left_right > 0) or np.any(top_bottom > 0)
    )


def _phase_is_admissible(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask)

    if count == 0:
        return not mask.any()

    areas = np.bincount(labels.ravel())[1:]
    total_area = int(areas.sum())

    if total_area == 0:
        return False

    # Conservatively treat regions smaller than four pixels as noise.
    if areas[areas < 4].sum() / total_area > max_noise_fraction:
        return False

    if _spans(labels):
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue

        height = extent[0].stop - extent[0].start
        width = extent[1].stop - extent[1].start

        if max(height, width) > max_extent:
            return False

    return True


def _solid_is_admissible(void):
    solid = ~void

    if ndi.label(solid)[1] != 1:
        return False

    return bool(
        solid[0, :].any()
        and solid[-1, :].any()
        and solid[:, 0].any()
        and solid[:, -1].any()
    )


def _void_is_admissible(void, target_void):
    if int(void.sum()) != target_void:
        return False

    if not _solid_is_admissible(void):
        return False

    if target_void == 0:
        return not void.any()

    labels, count, areas, complete = _component_information(void)

    if count != 1 or np.count_nonzero(complete) != 1:
        return False

    return _phase_is_admissible(void, 86, 0.03)


def _make_voids(rng, dispersion, target_void):
    """
    Generate a single compact, irregular void from a perturbed
    elliptical level set. Rank selection imposes exact composition.
    """
    result = np.zeros((N, N), dtype=bool)

    if target_void == 0:
        return result

    equivalent_radius = np.sqrt(target_void / np.pi)

    aspect = rng.uniform(1.05, 1.65)
    a = equivalent_radius * np.sqrt(aspect)
    b = equivalent_radius / np.sqrt(aspect)

    margin = int(np.ceil(1.6 * max(a, b))) + 5

    if 2 * margin >= SIZE:
        return result

    cx, cy = rng.uniform(margin, SIZE - 1 - margin, 2)
    angle = rng.uniform(0.0, 2.0 * np.pi)

    y, x = np.ogrid[:SIZE, :SIZE]

    xx = x - cx
    yy = y - cy

    u = xx * np.cos(angle) + yy * np.sin(angle)
    v = -xx * np.sin(angle) + yy * np.cos(angle)

    rho = np.sqrt((u / a)**2 + (v / b)**2)
    theta = np.arctan2(v / b, u / a)

    boundary = np.ones((SIZE, SIZE), dtype=float)

    for harmonic, amplitude in (
        (2, 0.035),
        (3, 0.100),
        (4, 0.065),
        (5, 0.035),
        (7, 0.020),
    ):
        boundary += (
            dispersion
            * amplitude
            * rng.uniform(0.6, 1.3)
            * np.cos(
                harmonic * theta
                + rng.uniform(0.0, 2.0 * np.pi)
            )
        )

    noise = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=rng.uniform(1.3, 2.3),
        mode="reflect",
    )

    noise /= noise.std() + 1e-12

    field = (
        1.0
        - rho / np.maximum(boundary, 0.50)
        + 0.018 * dispersion * noise
    )

    selected = np.argsort(
        -field.ravel(), kind="stable"
    )[:target_void]

    core = np.zeros((SIZE, SIZE), dtype=bool)
    core.flat[selected] = True

    _core(result)[:] = core

    return result


def _density_field(rng, void, options, strength):
    amplitude, sigma = ORGANIZATION[options["fiber_organization"]]

    broad = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=sigma,
        mode="reflect",
    )

    fine = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=(3.0, 5.0),
        mode="reflect",
    )

    broad /= broad.std() + 1e-12
    fine /= fine.std() + 1e-12

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros((N, N), dtype=float)

    log_density = (
        strength * amplitude * broad
        + 0.10 * fine
        + options["fiber_void_association"] * near_void
    )

    return np.exp(np.clip(log_density, -4.0, 4.0))


def _pack_fibers(rng, void, settings, options, target_area):
    """
    Sequential stochastic packing of approximately circular fibers.

    Moderate radius polydispersity and controlled contacts generate
    connected-region diameter variability. Weak preferential horizontal
    organization introduces directional two-point correlation.
    """
    radius_mean, radius_sd, contact_rate, aspect_mean, strength = settings

    fiber = np.zeros((N, N), dtype=bool)
    inner = np.zeros((N, N), dtype=bool)
    _core(inner)[:] = True

    dy, dx = np.mgrid[
        -PATCH:PATCH + 1,
        -PATCH:PATCH + 1,
    ]

    density = _density_field(rng, void, options, strength)

    width = N - 2 * PATCH

    weights = density[
        PATCH:N - PATCH,
        PATCH:N - PATCH,
    ].ravel()

    proposals = rng.choice(
        weights.size,
        size=MAX_PROPOSALS,
        replace=True,
        p=weights / weights.sum(),
    )

    radii = np.clip(
        rng.normal(
            radius_mean,
            radius_sd * options["fiber_size_spread"],
            MAX_PROPOSALS,
        ),
        2.15,
        6.15,
    )

    aspects = np.clip(
        np.exp(
            rng.normal(
                np.log(aspect_mean),
                0.10,
                MAX_PROPOSALS,
            )
        ),
        1.0,
        1.90,
    )

    preferred_angle = (
        np.pi / 2.0
        if options["fiber_organization"] == "vertical"
        else 0.0
    )

    angles = preferred_angle + rng.normal(
        0.0, 0.42, MAX_PROPOSALS
    )

    random_orientation = rng.random(MAX_PROPOSALS) < 0.18

    angles[random_orientation] = rng.uniform(
        0.0, np.pi, np.count_nonzero(random_orientation)
    )

    cosines = np.cos(angles)
    sines = np.sin(angles)

    offsets = rng.uniform(
        -0.5, 0.5, size=(MAX_PROPOSALS, 2)
    )

    area = 0
    misses = 0
    want_contact = False

    for k, index in enumerate(proposals):
        cy, cx = divmod(int(index), width)
        cy += PATCH
        cx += PATCH

        sl = np.s_[
            cy - PATCH:cy + PATCH + 1,
            cx - PATCH:cx + PATCH + 1,
        ]

        ox, oy = offsets[k]
        xx = dx - ox
        yy = dy - oy

        u = xx * cosines[k] + yy * sines[k]
        v = -xx * sines[k] + yy * cosines[k]

        a = radii[k] * np.sqrt(aspects[k])
        b = radii[k] / np.sqrt(aspects[k])

        distance = (u / a)**2 + (v / b)**2
        disk = distance <= 1.0

        local = fiber[sl]
        local_void = void[sl]

        disk_area = np.count_nonzero(disk)
        misses += 1

        if disk_area == 0:
            continue

        overlap = np.count_nonzero(disk & local)

        # Restrict substantial interpenetration of neighboring sections.
        if overlap > 0.10 * disk_area:
            continue

        if np.count_nonzero(disk & local_void) > 0.08 * disk_area:
            continue

        disk &= ~local_void

        fresh = disk & ~local & inner[sl]
        gain = np.count_nonzero(fresh)

        if gain == 0:
            continue

        contact = bool(
            np.any(disk & local)
            or np.any(disk[1:, :] & local[:-1, :])
            or np.any(disk[:-1, :] & local[1:, :])
            or np.any(disk[:, 1:] & local[:, :-1])
            or np.any(disk[:, :-1] & local[:, 1:])
        )

        remaining = target_area - area

        # Avoid isolated raster fragments except where the physical
        # crop clips an otherwise complete section.
        if gain < 4 and remaining >= 4 and not contact:
            continue

        if contact != want_contact and misses < 100:
            continue

        # Modify only the terminal proposed section when necessary.
        # No independent phase-count correction pixels are introduced.
        if gain > remaining:
            indices = np.flatnonzero(fresh)

            order = np.argsort(
                distance.ravel()[indices], kind="stable"
            )

            disk.ravel()[indices[order[remaining:]]] = False
            gain = remaining

        local |= disk
        area += gain
        misses = 0

        want_contact = rng.random() < contact_rate

        if area == target_area:
            break

    return _core(fiber).copy()


def _fiber_descriptors(fiber):
    labels, count, areas, complete = _component_information(fiber)

    ids = np.flatnonzero(complete)
    complete_areas = areas[ids].astype(float)

    if ids.size == 0:
        return None

    diameters = 2.0 * np.sqrt(complete_areas / np.pi)

    if ids.size >= 2:
        yy, xx = np.nonzero(fiber)
        region_ids = labels[yy, xx]

        sum_x = np.bincount(
            region_ids,
            weights=xx.astype(float),
            minlength=count + 1,
        )

        sum_y = np.bincount(
            region_ids,
            weights=yy.astype(float),
            minlength=count + 1,
        )

        centroids = np.column_stack((
            sum_x[ids] / complete_areas,
            sum_y[ids] / complete_areas,
        ))

        distances, _ = cKDTree(centroids).query(
            centroids, k=2
        )

        nn_mean = float(distances[:, 1].mean())

    else:
        nn_mean = np.inf

    lag = 8

    s2_x = np.mean(
        fiber[:, :-lag] & fiber[:, lag:]
    )

    s2_y = np.mean(
        fiber[:-lag, :] & fiber[lag:, :]
    )

    return {
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
        "fiber.centroid_nn_mean_px": nn_mean,
        "fiber.complete": int(ids.size),
        "fiber.diameter_mean_px": float(diameters.mean()),
        "fiber.diameter_sd_px": float(diameters.std()),
    }


def _void_descriptors(void):
    labels, count, areas, complete = _component_information(void)

    ids = np.flatnonzero(complete)

    if ids.size:
        diameter_mean = float(
            np.mean(2.0 * np.sqrt(areas[ids] / np.pi))
        )
    else:
        diameter_mean = None

    return {
        "void.count4": int(count),
        "void.diameter_mean_px": diameter_mean,
    }


def _score(metrics):
    """Mean absolute error normalized by the supplied visible scales."""
    errors = []

    for name, target in TARGETS.items():
        if target is None:
            continue

        observed = metrics.get(name)

        if observed is None or not np.isfinite(observed):
            return np.inf

        errors.append(
            abs(observed - target) / SCALES[name]
        )

    return float(np.mean(errors))


def _adapt_candidate(rng, settings, metrics):
    """
    Geometry-only feedback between independent packing candidates.

    Radius primarily controls component count and mean diameter.
    Polydispersity and contact probability control diameter spread.
    Aspect ratio controls directional pair occupancy, while spatial
    density modulation influences centroid nearest-neighbor spacing.
    """
    radius, spread, contact, aspect, strength = settings

    count_error = (
        metrics["fiber.complete"]
        - TARGETS["fiber.complete"]
    )

    mean_error = (
        TARGETS["fiber.diameter_mean_px"]
        - metrics["fiber.diameter_mean_px"]
    )

    spread_error = (
        TARGETS["fiber.diameter_sd_px"]
        - metrics["fiber.diameter_sd_px"]
    )

    anisotropy_error = (
        TARGETS["fiber.S2_x_minus_y_8"]
        - metrics["fiber.S2_x_minus_y_8"]
    )

    nn_error = (
        metrics["fiber.centroid_nn_mean_px"]
        - TARGETS["fiber.centroid_nn_mean_px"]
    )

    proposed = (
        radius
        + 0.0018 * count_error
        + 0.13 * mean_error
        + rng.normal(0.0, 0.065),

        spread
        + 0.13 * spread_error
        + rng.normal(0.0, 0.045),

        contact
        + 0.00065 * count_error
        + 0.045 * spread_error
        + rng.normal(0.0, 0.025),

        aspect
        + 7.0 * anisotropy_error
        + rng.normal(0.0, 0.055),

        strength
        + 0.20 * nn_error
        + rng.normal(0.0, 0.075),
    )

    return tuple(
        float(np.clip(value, lower, upper))
        for value, (lower, upper)
        in zip(proposed, CANDIDATE_BOUNDS)
    )


def generate_microstructure(seed, parameters):
    parameters = parameters.copy()

    counts = parameters.pop(
        "phase_counts", PHASE_COUNTS.copy()
    )

    if not isinstance(counts, dict):
        raise ValueError(
            "Expected native phase counts as a dictionary"
        )

    if set(counts) != {"0", "1", "2"}:
        raise ValueError(
            "Expected string phase IDs '0', '1', and '2'"
        )

    if any(
        type(value) is not int or value <= 0
        for value in counts.values()
    ):
        raise ValueError(
            "Expected positive integer native phase counts"
        )

    if sum(counts.values()) != SIZE**2:
        raise ValueError(
            "Native phase counts must sum to 65536"
        )

    target_area = counts["1"]
    target_void = counts["2"]

    options = DEFAULTS | parameters

    if options.keys() != DEFAULTS.keys():
        raise ValueError("Unknown F1 parameter")

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown fiber organization")

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            type(value) not in (int, float)
            or not lower <= value <= upper
        ):
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    rng = np.random.default_rng(seed)

    void = None

    for _ in range(MAX_VOID_FIELDS):
        candidate_void = _make_voids(
            rng,
            options["void_dispersion"],
            target_void,
        )

        if _void_is_admissible(
            _core(candidate_void), target_void
        ):
            void = candidate_void
            break

    if void is None:
        raise RuntimeError(
            "F1_EXT_04_BOUNDED_VOID_TOPOLOGY_EXHAUSTED"
        )

    void_core = _core(void)
    void_metrics = _void_descriptors(void_core)

    best = None
    best_score = np.inf
    best_settings = None
    best_metrics = None

    for k in range(MAX_CANDIDATES):
        if k < len(INITIAL_CANDIDATES):
            settings = INITIAL_CANDIDATES[k]

        elif best_settings is None:
            settings = (
                rng.uniform(3.60, 4.25),
                rng.uniform(0.55, 0.95),
                rng.uniform(0.20, 0.40),
                rng.uniform(1.15, 1.65),
                rng.uniform(0.75, 1.40),
            )

        else:
            settings = _adapt_candidate(
                rng, best_settings, best_metrics
            )

        fiber = _pack_fibers(
            rng,
            void,
            settings,
            options,
            target_area,
        )

        if int(fiber.sum()) != target_area:
            continue

        if np.any(fiber & void_core):
            continue

        if not _phase_is_admissible(fiber, 128, 0.03):
            continue

        fiber_metrics = _fiber_descriptors(fiber)

        if fiber_metrics is None:
            continue

        metrics = fiber_metrics | void_metrics
        score = _score(metrics)

        if score < best_score:
            best = fiber.copy()
            best_score = score
            best_settings = settings
            best_metrics = metrics

    if best is None:
        raise RuntimeError(
            "F1_EXT_04_BOUNDED_PACKING_EXHAUSTED"
        )

    result = np.zeros((SIZE, SIZE), dtype=np.uint8)
    result[best] = 1
    result[void_core] = 2

    observed = np.bincount(
        result.ravel(), minlength=3
    )

    expected = np.array(
        [counts["0"], counts["1"], counts["2"]],
        dtype=np.int64,
    )

    if not np.array_equal(observed, expected):
        raise RuntimeError(
            "F1_EXT_04_EXACT_COMPOSITION_FAILURE"
        )

    if not _solid_is_admissible(result == 2):
        raise RuntimeError(
            "F1_EXT_04_SOLID_CONNECTIVITY_FAILURE"
        )

    if not _phase_is_admissible(result == 1, 128, 0.03):
        raise RuntimeError(
            "F1_EXT_04_FIBER_TOPOLOGY_FAILURE"
        )

    if not _void_is_admissible(result == 2, target_void):
        raise RuntimeError(
            "F1_EXT_04_VOID_TOPOLOGY_FAILURE"
        )

    return result
