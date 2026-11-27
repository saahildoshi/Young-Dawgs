"""Composition-conditioned stochastic reconstruction for F1_EXT_04.

Finite transverse C/PEEK sections with discrete fiber packing,
directional spatial organization, and one compact irregular void.

Calibration uses only the supplied structural descriptors.
The adaptation is heuristic and has not been externally benchmarked.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_04_COMPOSITION_CONDITIONED_R0"

SIZE = 256
PAD = 20
N = 296

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PROPOSALS = 22000
PATCH_RADIUS = 9

DEFAULT_COUNTS = {"0": 34252, "1": 30692, "2": 592}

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
    "parent": (1.00, (5.0, 19.0)),
    "dispersed": (0.45, (11.0, 11.0)),
    "clustered": (1.35, (9.0, 18.0)),
    "horizontal": (1.15, (4.0, 23.0)),
    "vertical": (1.15, (23.0, 4.0)),
}

# Radius, contact probability, radius dispersion, aspect ratio,
# spatial-density amplitude, directional-contact preference,
# and boundary-density enhancement.
PACKING_CANDIDATES = (
    (3.70, 0.36, 0.65, 1.20, 0.55, 0.72, 1.65),
    (3.85, 0.34, 0.70, 1.25, 0.60, 0.76, 1.75),
    (3.65, 0.43, 0.60, 1.15, 0.65, 0.82, 1.85),
    (3.90, 0.30, 0.78, 1.30, 0.45, 0.70, 1.65),
    (3.75, 0.39, 0.72, 1.35, 0.70, 0.85, 1.95),
    (3.80, 0.35, 0.80, 1.40, 0.55, 0.78, 1.80),
    (3.60, 0.45, 0.68, 1.25, 0.80, 0.85, 2.05),
    (4.00, 0.29, 0.85, 1.20, 0.65, 0.74, 1.90),
)


def _crop(array):
    return array[PAD:PAD + SIZE, PAD:PAD + SIZE]


def _boundary_labels(labels):
    return np.unique(np.concatenate((
        labels[0, :],
        labels[-1, :],
        labels[:, 0],
        labels[:, -1],
    )))


def _spans(labels):
    left = np.unique(labels[:, 0])
    right = np.unique(labels[:, -1])
    top = np.unique(labels[0, :])
    bottom = np.unique(labels[-1, :])

    spans_x = np.any(np.intersect1d(left, right) > 0)
    spans_y = np.any(np.intersect1d(top, bottom) > 0)

    return bool(spans_x), bool(spans_y)


def _component_admissible(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask)

    if count == 0:
        return not mask.any()

    areas = np.bincount(labels.ravel())[1:]
    total = int(areas.sum())

    if areas[areas < 4].sum() > max_noise_fraction * total:
        return False

    if any(_spans(labels)):
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue
        if max(s.stop - s.start for s in extent) > max_extent:
            return False

    return True


def _solid_admissible(void):
    labels, count = ndi.label(~void)

    if count != 1:
        return False

    return all(_spans(labels))


def _void_is_admissible(void, target_void):
    if int(void.sum()) != target_void:
        return False

    if not _solid_admissible(void):
        return False

    if target_void == 0:
        return True

    labels, count = ndi.label(void)

    if count != 1:
        return False

    if np.any(_boundary_labels(labels) > 0):
        return False

    return _component_admissible(void, 86, 0.03)


def _make_voids(rng, dispersion, target_void):
    if target_void == 0:
        return np.zeros((N, N), dtype=bool)

    radius = np.sqrt(target_void / np.pi)
    aspect = rng.uniform(1.10, 1.65)

    a = radius * np.sqrt(aspect)
    b = radius / np.sqrt(aspect)

    margin = max(22.0, 1.75 * a + 5.0)

    if 2.0 * margin >= SIZE:
        raise RuntimeError("F1_VOID_TOO_LARGE_FOR_INTERIOR_PLACEMENT")

    cx, cy = rng.uniform(
        PAD + margin,
        PAD + SIZE - margin,
        size=2,
    )

    angle = rng.uniform(0.0, np.pi)

    y, x = np.ogrid[:N, :N]
    xx = x - cx
    yy = y - cy

    u = (xx * np.cos(angle) + yy * np.sin(angle)) / a
    v = (-xx * np.sin(angle) + yy * np.cos(angle)) / b

    theta = np.arctan2(v, u)
    rho = np.sqrt(u * u + v * v)

    # Low-order angular perturbations produce a compact,
    # irregular thresholded pore rather than a perfect ellipse.
    boundary = np.ones((N, N), dtype=np.float64)

    for harmonic in range(2, 7):
        amplitude = rng.uniform(0.035, 0.11)
        amplitude *= dispersion * (2.0 / harmonic) ** 0.65
        phase = rng.uniform(0.0, 2.0 * np.pi)

        boundary += amplitude * np.cos(
            harmonic * theta + phase
        )

    boundary = np.clip(boundary, 0.65, 1.35)

    noise = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=rng.uniform(1.2, 2.1),
    )

    noise /= noise.std() + 1e-12

    field = 1.0 - (rho / boundary) ** 2
    field += 0.045 * dispersion * noise

    core = _crop(field)

    order = np.argsort(
        -core.ravel(),
        kind="stable",
    )[:target_void]

    ranked = np.zeros((SIZE, SIZE), dtype=bool)
    ranked.flat[order] = True

    void = np.zeros((N, N), dtype=bool)
    _crop(void)[:, :] = ranked

    return void


def _update_halo(halo, disk):
    halo |= disk

    halo[1:, :] |= disk[:-1, :]
    halo[:-1, :] |= disk[1:, :]

    halo[:, 1:] |= disk[:, :-1]
    halo[:, :-1] |= disk[:, 1:]


def _proposal_distribution(rng, void, options, amplitude, edge_boost):
    organization_scale, sigma = ORGANIZATION[
        options["fiber_organization"]
    ]

    field = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=sigma,
    )

    field /= field.std() + 1e-12

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros((N, N), dtype=np.float64)

    y, x = np.mgrid[:N, :N]

    edge_distance = np.minimum(
        np.minimum(x - PAD, PAD + SIZE - 1 - x),
        np.minimum(y - PAD, PAD + SIZE - 1 - y),
    )

    # A moderately enhanced edge population compensates for
    # complete-component descriptors excluding clipped fibers.
    edge_field = np.exp(
        -0.5 * ((edge_distance - 2.0) / 8.0) ** 2
    )

    log_density = (
        amplitude * organization_scale * field
        + options["fiber_void_association"] * near_void
        + np.log(edge_boost) * edge_field
    )

    density = np.exp(np.clip(log_density, -4.0, 4.0))

    density[edge_distance < -6] = 0.0
    density[void] = 0.0

    h = PATCH_RADIUS
    weights = density[h:-h, h:-h].ravel()

    weights /= weights.sum()

    return weights, edge_distance


def _pack_fibers(rng, void, config, options, target_area):
    (
        radius_mean,
        contact_rate,
        radius_sd,
        aspect_mean,
        amplitude,
        directional_preference,
        edge_boost,
    ) = config

    fiber = np.zeros((N, N), dtype=bool)
    halo = np.zeros((N, N), dtype=bool)

    inner = np.zeros((N, N), dtype=bool)
    _crop(inner)[:, :] = True

    h = PATCH_RADIUS

    dy, dx = np.mgrid[-h:h + 1, -h:h + 1]

    weights, edge_distance = _proposal_distribution(
        rng,
        void,
        options,
        amplitude,
        edge_boost,
    )

    proposals = rng.choice(
        weights.size,
        size=MAX_PROPOSALS,
        replace=True,
        p=weights,
    )

    radii = np.clip(
        rng.normal(
            radius_mean,
            radius_sd * options["fiber_size_spread"],
            size=MAX_PROPOSALS,
        ),
        2.35,
        5.85,
    )

    offsets = rng.uniform(
        -0.5,
        0.5,
        size=(MAX_PROPOSALS, 2),
    )

    aspects = np.clip(
        rng.normal(
            aspect_mean,
            0.10,
            size=MAX_PROPOSALS,
        ),
        1.0,
        1.55,
    )

    preferred_angle = (
        np.pi / 2.0
        if options["fiber_organization"] == "vertical"
        else 0.0
    )

    angles = rng.normal(
        preferred_angle,
        0.38,
        size=MAX_PROPOSALS,
    )

    direction_draws = rng.random(MAX_PROPOSALS)

    cosines = np.cos(angles)
    sines = np.sin(angles)

    area = 0
    misses = 0
    want_contact = False

    width = N - 2 * h

    for k, index in enumerate(proposals):
        misses += 1

        cy, cx = divmod(int(index), width)
        cy += h
        cx += h

        sl = np.s_[
            cy - h:cy + h + 1,
            cx - h:cx + h + 1,
        ]

        local = fiber[sl]
        local_halo = halo[sl]

        radius = radii[k]

        # Slightly larger edge sections increase the amount
        # of naturally boundary-censored reinforcement.
        edge_factor = np.exp(
            -0.5 * ((edge_distance[cy, cx] - 2.0) / 7.0) ** 2
        )

        radius = min(
            5.95,
            radius * (1.0 + 0.10 * edge_factor),
        )

        # Area-preserving mild ellipticity represents approximate
        # circular annotations and directional fiber associations.
        root_aspect = np.sqrt(aspects[k])
        a = radius * root_aspect
        b = radius / root_aspect

        ox, oy = offsets[k]

        xx = dx - ox
        yy = dy - oy

        u = xx * cosines[k] + yy * sines[k]
        v = -xx * sines[k] + yy * cosines[k]

        dist2 = (u / a) ** 2 + (v / b) ** 2
        disk = dist2 <= 1.0

        disk_area = int(disk.sum())

        if disk_area == 0:
            continue

        # Preserve the independently generated void geometry.
        if np.any(disk & void[sl]):
            continue

        overlap = np.count_nonzero(disk & local)

        if overlap > 0.12 * disk_area:
            continue

        contact_pixels = disk & local_halo
        contact = bool(contact_pixels.any())

        # Control component merging without requiring all
        # individual annotated sections to remain isolated.
        if contact != want_contact and misses < 90:
            continue

        if contact and misses < 65:
            contact_x = xx[contact_pixels]
            contact_y = yy[contact_pixels]

            horizontal = (
                np.sum(contact_x ** 2)
                >= np.sum(contact_y ** 2)
            )

            aligned = (
                not horizontal
                if options["fiber_organization"] == "vertical"
                else horizontal
            )

            if (
                not aligned
                and direction_draws[k] < directional_preference
            ):
                continue

        fresh = disk & ~local & inner[sl]
        gain = int(fresh.sum())

        if gain == 0:
            continue

        remaining = target_area - area

        # Avoid isolated near-zero-area terminal components.
        if remaining < 4 and not contact:
            continue

        # Enforce exact composition by reducing only the terminal
        # section, using nested radial ordering.
        if gain > remaining:
            indices = np.flatnonzero(fresh)

            order = np.argsort(
                dist2.ravel()[indices],
                kind="stable",
            )

            disk.ravel()[indices[order[remaining:]]] = False

            gain = remaining

        local |= disk
        _update_halo(local_halo, disk)

        area += gain
        misses = 0

        effective_contact = np.clip(
            contact_rate + 0.055 * edge_factor,
            0.05,
            0.65,
        )

        want_contact = rng.random() < effective_contact

        if area == target_area:
            break

    return _crop(fiber).copy()


def _complete_components(mask):
    labels, count = ndi.label(mask)

    if count == 0:
        return (
            labels,
            np.empty(0, dtype=np.float64),
            np.empty((0, 2), dtype=np.float64),
        )

    areas = np.bincount(
        labels.ravel(),
        minlength=count + 1,
    )

    areas[0] = 0
    areas[_boundary_labels(labels)] = 0

    complete_ids = np.flatnonzero(areas > 0)

    if complete_ids.size == 0:
        return (
            labels,
            np.empty(0, dtype=np.float64),
            np.empty((0, 2), dtype=np.float64),
        )

    diameters = 2.0 * np.sqrt(
        areas[complete_ids] / np.pi
    )

    centroids = np.asarray(
        ndi.center_of_mass(
            mask,
            labels,
            complete_ids,
        ),
        dtype=np.float64,
    ).reshape(-1, 2)

    return labels, diameters, centroids


def _measure(fiber, void):
    _, diameters, centroids = _complete_components(fiber)

    if diameters.size < 2:
        return None

    nearest = cKDTree(centroids).query(
        centroids,
        k=2,
    )[0][:, 1]

    lag = 8

    s2_x = np.mean(
        fiber[:, :-lag] & fiber[:, lag:]
    )

    s2_y = np.mean(
        fiber[:-lag, :] & fiber[lag:, :]
    )

    void_labels, void_count = ndi.label(void)

    void_areas = np.bincount(
        void_labels.ravel()
    )[1:]

    void_diameters = 2.0 * np.sqrt(
        void_areas / np.pi
    )

    return {
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
        "fiber.centroid_nn_mean_px": float(nearest.mean()),
        "fiber.complete": int(diameters.size),
        "fiber.diameter_mean_px": float(diameters.mean()),
        "fiber.diameter_sd_px": float(diameters.std()),
        "void.count4": int(void_count),
        "void.diameter_mean_px": (
            float(void_diameters.mean())
            if void_diameters.size
            else 0.0
        ),
    }


def _score(metrics):
    return float(np.mean([
        abs(metrics[name] - target) / SCALES[name]
        for name, target in TARGETS.items()
    ]))


def _fiber_admissible(fiber, void, target_area):
    if int(fiber.sum()) != target_area:
        return False

    if np.any(fiber & void):
        return False

    return _component_admissible(
        fiber,
        max_extent=128,
        max_noise_fraction=0.03,
    )


def _adapt_configuration(rng, config, metrics):
    (
        radius,
        contact,
        spread,
        aspect,
        amplitude,
        direction,
        edge_boost,
    ) = config

    count_error = (
        metrics["fiber.complete"]
        - TARGETS["fiber.complete"]
    ) / SCALES["fiber.complete"]

    mean_error = (
        TARGETS["fiber.diameter_mean_px"]
        - metrics["fiber.diameter_mean_px"]
    ) / SCALES["fiber.diameter_mean_px"]

    sd_error = (
        TARGETS["fiber.diameter_sd_px"]
        - metrics["fiber.diameter_sd_px"]
    ) / SCALES["fiber.diameter_sd_px"]

    anisotropy_error = (
        TARGETS["fiber.S2_x_minus_y_8"]
        - metrics["fiber.S2_x_minus_y_8"]
    ) / SCALES["fiber.S2_x_minus_y_8"]

    nn_error = (
        TARGETS["fiber.centroid_nn_mean_px"]
        - metrics["fiber.centroid_nn_mean_px"]
    ) / SCALES["fiber.centroid_nn_mean_px"]

    radius = np.clip(
        radius
        + 0.18 * count_error
        + 0.16 * mean_error
        + 0.10 * nn_error
        + rng.normal(0.0, 0.045),
        3.30,
        4.35,
    )

    contact = np.clip(
        contact
        + 0.065 * count_error
        + 0.055 * sd_error
        + 0.035 * mean_error
        + rng.normal(0.0, 0.018),
        0.18,
        0.52,
    )

    spread = np.clip(
        spread
        + 0.23 * sd_error
        + rng.normal(0.0, 0.045),
        0.40,
        1.05,
    )

    aspect = np.clip(
        aspect
        + 0.18 * anisotropy_error
        + rng.normal(0.0, 0.035),
        1.0,
        1.48,
    )

    amplitude = np.clip(
        amplitude
        + 0.20 * anisotropy_error
        - 0.10 * nn_error
        + rng.normal(0.0, 0.05),
        0.25,
        1.05,
    )

    direction = np.clip(
        direction
        + 0.16 * anisotropy_error
        + rng.normal(0.0, 0.035),
        0.30,
        0.95,
    )

    # Infer the complete-component area from the first two
    # diameter moments and adjust boundary censoring accordingly.
    measured_complete_area = (
        metrics["fiber.complete"]
        * np.pi / 4.0
        * (
            metrics["fiber.diameter_mean_px"] ** 2
            + metrics["fiber.diameter_sd_px"] ** 2
        )
    )

    target_complete_area = (
        TARGETS["fiber.complete"]
        * np.pi / 4.0
        * (
            TARGETS["fiber.diameter_mean_px"] ** 2
            + TARGETS["fiber.diameter_sd_px"] ** 2
        )
    )

    complete_area_error = (
        measured_complete_area - target_complete_area
    ) / 4000.0

    edge_boost = np.clip(
        edge_boost
        + 0.20 * complete_area_error
        + rng.normal(0.0, 0.06),
        1.15,
        2.60,
    )

    return (
        float(radius),
        float(contact),
        float(spread),
        float(aspect),
        float(amplitude),
        float(direction),
        float(edge_boost),
    )


def generate_microstructure(seed, parameters):
    parameters = parameters.copy()

    counts = parameters.pop(
        "phase_counts",
        DEFAULT_COUNTS.copy(),
    )

    if (
        not isinstance(counts, dict)
        or set(counts) != {"0", "1", "2"}
    ):
        raise ValueError(
            "Expected native phase counts with string phase IDs"
        )

    minimum = {"0": 1, "1": 1, "2": 0}

    if any(
        not isinstance(value, (int, np.integer))
        or isinstance(value, (bool, np.bool_))
        or value < minimum[key]
        for key, value in counts.items()
    ):
        raise ValueError("Invalid native pixel phase counts")

    if sum(counts.values()) != SIZE ** 2:
        raise ValueError("Phase counts must sum to 65536")

    target_area = int(counts["1"])
    target_void = int(counts["2"])

    options = DEFAULTS | parameters

    if (
        options.keys() != DEFAULTS.keys()
        or options["fiber_organization"] not in ORGANIZATION
    ):
        raise ValueError("Unknown F1 parameter or organization")

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            not isinstance(
                value,
                (int, float, np.integer, np.floating),
            )
            or isinstance(value, (bool, np.bool_))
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
            _crop(candidate_void),
            target_void,
        ):
            void = candidate_void
            break

    if void is None:
        raise RuntimeError(
            "F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED"
        )

    void_core = _crop(void)

    best = None
    best_score = np.inf
    best_metrics = None
    best_config = None

    # Each packing is independently sampled. Only the supplied
    # aggregate descriptors guide candidate selection.
    for k in range(MAX_CANDIDATES):
        if k < len(PACKING_CANDIDATES):
            config = PACKING_CANDIDATES[k]

        elif best_metrics is not None:
            config = _adapt_configuration(
                rng,
                best_config,
                best_metrics,
            )

        else:
            config = (
                rng.uniform(3.45, 3.95),
                rng.uniform(0.26, 0.40),
                rng.uniform(0.55, 0.85),
                rng.uniform(1.10, 1.35),
                rng.uniform(0.35, 0.70),
                rng.uniform(0.55, 0.85),
                rng.uniform(1.45, 1.95),
            )

        fiber = _pack_fibers(
            rng,
            void,
            config,
            options,
            target_area,
        )

        if not _fiber_admissible(
            fiber,
            void_core,
            target_area,
        ):
            continue

        metrics = _measure(fiber, void_core)

        if metrics is None:
            continue

        score = _score(metrics)

        if score < best_score:
            best = fiber.copy()
            best_score = score
            best_metrics = metrics
            best_config = config

        if best_score <= 0.035:
            break

    if best is None:
        raise RuntimeError(
            "F1_BOUNDED_PACKING_EXHAUSTED"
        )

    result = best.astype(np.uint8)
    result[void_core] = 2

    actual_counts = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected_counts = np.array(
        [counts["0"], counts["1"], counts["2"]],
        dtype=np.int64,
    )

    if not np.array_equal(actual_counts, expected_counts):
        raise RuntimeError(
            "F1_EXACT_COMPOSITION_VALIDATION_FAILED"
        )

    if not _solid_admissible(result == 2):
        raise RuntimeError(
            "F1_SOLID_CONNECTIVITY_VALIDATION_FAILED"
        )

    return result
