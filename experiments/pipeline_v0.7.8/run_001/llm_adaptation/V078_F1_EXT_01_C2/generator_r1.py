"""F1_EXT_01: registered structural-feedback revision.

The registered development results establish exact composition and
geometry eligibility in all four realizations. The dominant remaining
descriptor error is insufficient positive horizontal-minus-vertical
fiber correlation at lag 8.

This revision introduces directional pair-correlation guidance during
stochastic packing, moderately reduces boundary concentration, and
adjusts the radius/contact schedule to improve complete-region
statistics. The revised generator has not been externally evaluated.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_01_REGISTERED_REVISION_R1"

SIZE = 256
PAD = 16
N = 288
HALF = 10
LAG = 8

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PROPOSALS = 22000

TARGET_COUNTS = {"0": 34888, "1": 30555, "2": 93}

TARGETS = {
    "fiber.S2_x_minus_y_8": 0.012774067540322592,
    "fiber.centroid_nn_mean_px": 8.89663889502442,
    "fiber.complete": 388,
    "fiber.diameter_mean_px": 8.577050985371647,
    "fiber.diameter_sd_px": 3.3690862278372733,
    "void.count4": 1,
    "void.diameter_mean_px": None,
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
    "fiber.S2_x_minus_y_8": 0.0031226373487903206,
    "fiber.centroid_nn_mean_px": 9.063400997883354,
    "fiber.complete": 380.75,
    "fiber.diameter_mean_px": 8.331876585127059,
    "fiber.diameter_sd_px": 3.4952518489020203,
    "void.count4": 1,
    "void.diameter_mean_px": None,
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
    "parent": (0.32, (5.0, 19.0)),
    "dispersed": (0.14, (12.0, 12.0)),
    "clustered": (0.52, (12.0, 12.0)),
    "horizontal": (0.45, (5.0, 20.0)),
    "vertical": (0.45, (20.0, 5.0)),
}

# Each candidate specifies:
# radius mean, contact probability, radius standard deviation,
# horizontal aspect ratio, boundary concentration,
# directional pair-correlation guidance strength.
PACKING_CANDIDATES = (
    (3.90, 0.25, 0.85, 1.24, 0.75, 5.0),
    (4.00, 0.23, 0.90, 1.30, 0.65, 6.5),
    (3.85, 0.28, 0.85, 1.18, 0.85, 8.0),
    (4.05, 0.22, 0.95, 1.35, 0.60, 4.0),
    (3.95, 0.27, 0.95, 1.22, 0.70, 7.0),
    (3.80, 0.30, 0.80, 1.28, 0.90, 5.5),
    (4.10, 0.20, 0.90, 1.38, 0.55, 3.5),
    (3.90, 0.24, 1.00, 1.16, 0.80, 9.0),
)


def _cross():
    return ndi.generate_binary_structure(2, 1)


def _core(array):
    return array[PAD:PAD + SIZE, PAD:PAD + SIZE]


def _border_labels(labels):
    return np.unique(
        np.concatenate(
            (
                labels[0],
                labels[-1],
                labels[:, 0],
                labels[:, -1],
            )
        )
    )


def _spans(labels):
    left = np.unique(labels[:, 0])
    right = np.unique(labels[:, -1])
    top = np.unique(labels[0])
    bottom = np.unique(labels[-1])

    spans_x = np.any(np.intersect1d(left, right) > 0)
    spans_y = np.any(np.intersect1d(top, bottom) > 0)

    return bool(spans_x), bool(spans_y)


def _component_admissible(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask, structure=_cross())

    if count == 0:
        return not mask.any()

    areas = np.bincount(
        labels.ravel(),
        minlength=count + 1,
    )[1:]

    total = int(areas.sum())

    # Retain the conservative small-component criterion used
    # in the eligible preceding generator.
    if areas[areas < 5].sum() > max_noise_fraction * total:
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue

        if max(s.stop - s.start for s in extent) > max_extent:
            return False

    if any(_spans(labels)):
        return False

    return True


def _solid_is_admissible(void):
    labels, count = ndi.label(~void, structure=_cross())

    return count == 1 and all(_spans(labels))


def _void_is_admissible(void, target_void):
    if int(void.sum()) != target_void:
        return False

    if not _solid_is_admissible(void):
        return False

    if target_void == 0:
        return True

    labels, count = ndi.label(void, structure=_cross())

    if count != 1:
        return False

    # The target has one void and no defined complete-void
    # diameter, consistent with a boundary-censored void.
    if not np.any(_border_labels(labels) > 0):
        return False

    return _component_admissible(
        void,
        max_extent=80,
        max_noise_fraction=0.03,
    )


def _make_voids(rng, dispersion, target_void):
    result = np.zeros((N, N), dtype=bool)

    if target_void == 0:
        return result

    y, x = np.ogrid[:SIZE, :SIZE]

    edge = int(rng.integers(0, 4))

    tangent_center = rng.uniform(12.0, SIZE - 13.0)
    normal_center = rng.uniform(-3.5, 1.5)

    if edge == 0:
        tangent = x - tangent_center
        normal = y - normal_center

    elif edge == 1:
        tangent = x - tangent_center
        normal = SIZE - 1 - y - normal_center

    elif edge == 2:
        tangent = y - tangent_center
        normal = x - normal_center

    else:
        tangent = y - tangent_center
        normal = SIZE - 1 - x - normal_center

    aspect = np.clip(
        rng.lognormal(np.log(1.45), 0.28) * dispersion,
        0.65,
        2.80,
    )

    scale = np.sqrt(2.0 * target_void / np.pi)

    a = max(1.0, scale * np.sqrt(aspect))
    b = max(1.0, scale / np.sqrt(aspect))

    angle = rng.uniform(-0.40, 0.40)

    cosine = np.cos(angle)
    sine = np.sin(angle)

    u = cosine * tangent + sine * normal
    v = -sine * tangent + cosine * normal

    radial = (u / a)**2 + (v / b)**2

    theta = np.arctan2(v / b, u / a)

    phase = rng.uniform(0.0, 2.0 * np.pi, 2)

    modulation = (
        1.0
        + rng.uniform(0.025, 0.090)
        * np.cos(3.0 * theta + phase[0])
        + rng.uniform(0.015, 0.055)
        * np.cos(5.0 * theta + phase[1])
    )

    field = radial / modulation**2

    # Retain the previously successful ranked geometric
    # representation for exact void composition.
    order = np.argsort(
        field.ravel(),
        kind="stable",
    )[:target_void]

    mask = np.zeros((SIZE, SIZE), dtype=bool)
    mask.flat[order] = True

    _core(result)[:] = mask

    return result


def _proposal_distribution(rng, void, options, edge_strength):
    scale, sigma = ORGANIZATION[options["fiber_organization"]]

    # Small realization-specific variation in the correlation
    # lengths preserves stochastic spatial heterogeneity.
    sigma = (
        sigma[0] * rng.uniform(0.85, 1.15),
        sigma[1] * rng.uniform(0.85, 1.15),
    )

    field = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=sigma,
        mode="reflect",
    )

    field -= field.mean()
    field /= field.std() + 1e-12

    y, x = np.indices((N, N), dtype=float)

    edge_distance = np.minimum.reduce(
        (
            x - PAD,
            y - PAD,
            PAD + SIZE - 1 - x,
            PAD + SIZE - 1 - y,
        )
    )

    boundary_weight = np.exp(
        -0.5 * ((edge_distance - 1.0) / 5.0)**2
    )

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros_like(field)

    log_density = (
        scale * field
        + edge_strength * boundary_weight
        + options["fiber_void_association"] * near_void
    )

    valid = log_density[
        HALF:N - HALF,
        HALF:N - HALF,
    ].copy()

    valid -= valid.max()

    weights = np.exp(valid.ravel())
    weights /= weights.sum()

    return weights, edge_distance


def _directional_contact(fresh, local):
    horizontal = (
        np.count_nonzero(fresh[:, 1:] & local[:, :-1])
        + np.count_nonzero(fresh[:, :-1] & local[:, 1:])
    )

    vertical = (
        np.count_nonzero(fresh[1:, :] & local[:-1, :])
        + np.count_nonzero(fresh[:-1, :] & local[1:, :])
    )

    return int(horizontal), int(vertical)


def _pair_balance(mask):
    horizontal = np.count_nonzero(
        mask[:, :-LAG] & mask[:, LAG:]
    )

    vertical = np.count_nonzero(
        mask[:-LAG, :] & mask[LAG:, :]
    )

    return int(horizontal) - int(vertical)


def _pair_balance_delta(fiber, fresh, cy, cx):
    """Exact change in finite lag-8 horizontal-minus-vertical pairs."""

    iy, ix = np.nonzero(fresh)

    yy = iy + cy - HALF
    xx = ix + cx - HALF

    # Every fresh pixel lies inside the physical crop.
    # The padded domain accommodates all lagged accesses.
    # Fiber occupancy outside the crop remains identically zero.
    horizontal_existing = (
        np.count_nonzero(fiber[yy, xx - LAG])
        + np.count_nonzero(fiber[yy, xx + LAG])
    )

    vertical_existing = (
        np.count_nonzero(fiber[yy - LAG, xx])
        + np.count_nonzero(fiber[yy + LAG, xx])
    )

    # Existing/new pairs above are counted once because fresh
    # pixels are not yet occupied. Add new/new pairs separately.
    horizontal_internal = np.count_nonzero(
        fresh[:, :-LAG] & fresh[:, LAG:]
    )

    vertical_internal = np.count_nonzero(
        fresh[:-LAG, :] & fresh[LAG:, :]
    )

    return (
        int(horizontal_existing)
        + int(horizontal_internal)
        - int(vertical_existing)
        - int(vertical_internal)
    )


def _directional_acceptance(
    pair_balance,
    delta,
    area,
    gain,
    target_area,
    target_balance,
    strength,
    misses,
):
    """Soft feedback control of the directional packing statistic."""

    if gain <= 0:
        return 0.0

    remaining = max(target_area - area, 1)

    progress = area / max(target_area, 1)

    nominal_rate = target_balance / max(target_area, 1)

    current_rate = delta / gain

    # Account for accumulated pair imbalance without requiring
    # deterministic acceptance or exact descriptor matching.
    remaining_rate = (
        target_balance - pair_balance
    ) / remaining

    desired_rate = np.clip(
        0.45 * nominal_rate + 0.55 * remaining_rate,
        -0.18,
        0.18,
    )

    expected_after = (
        target_balance
        * (area + gain)
        / max(target_area, 1)
    )

    error_before = pair_balance - expected_after
    error_after = pair_balance + delta - expected_after

    # Favor positive incremental imbalance when below the
    # target trajectory, and negative increments when above it.
    # The neutral band avoids unnecessary directional ordering.
    neutral_band = 25.0 + 25.0 * (1.0 - progress)

    if error_before < -neutral_band:
        penalty = max(
            0.0,
            desired_rate - current_rate,
        )

    elif error_before > neutral_band:
        penalty = max(
            0.0,
            current_rate - desired_rate,
        )

    else:
        worsening = max(
            0.0,
            abs(error_after) - abs(error_before),
        )

        penalty = 0.35 * worsening / gain

    # Relax descriptor guidance if local packing becomes
    # difficult. Exact composition and topology take priority.
    relaxation = max(
        0.0,
        1.0 - misses / 120.0,
    )

    probability = np.exp(
        -strength * relaxation * penalty
    )

    return float(np.clip(probability, 0.0, 1.0))


def _pack_fibers(
    rng,
    void,
    settings,
    options,
    target_area,
):
    (
        radius_mean,
        contact_rate,
        spread,
        aspect_mean,
        edge_strength,
        direction_strength,
    ) = settings

    fiber = np.zeros((N, N), dtype=bool)

    inner = np.zeros_like(fiber)
    _core(inner)[:] = True

    dy, dx = np.mgrid[
        -HALF:HALF + 1,
        -HALF:HALF + 1,
    ]

    weights, edge_distance = _proposal_distribution(
        rng,
        void,
        options,
        edge_strength,
    )

    width = N - 2 * HALF

    proposals = rng.choice(
        weights.size,
        size=MAX_PROPOSALS,
        replace=True,
        p=weights,
    )

    radii = rng.normal(
        radius_mean,
        spread * options["fiber_size_spread"],
        MAX_PROPOSALS,
    )

    aspects = np.clip(
        rng.lognormal(
            np.log(aspect_mean),
            0.12,
            MAX_PROPOSALS,
        ),
        0.80,
        1.70,
    )

    offsets = rng.uniform(
        -0.5,
        0.5,
        size=(MAX_PROPOSALS, 2),
    )

    angles = rng.normal(
        0.0,
        0.36,
        MAX_PROPOSALS,
    )

    # Retain a minority of approximately isotropically
    # oriented sections rather than imposing uniform alignment.
    random_orientation = (
        rng.random(MAX_PROPOSALS) < 0.15
    )

    angles[random_orientation] = rng.uniform(
        -np.pi / 2.0,
        np.pi / 2.0,
        int(random_orientation.sum()),
    )

    angle_cos = np.cos(angles)
    angle_sin = np.sin(angles)

    decisions = rng.random((MAX_PROPOSALS, 3))

    # Horizontal and vertical lag-8 statistics have the same
    # finite denominator for this square field.
    pair_denominator = SIZE * (SIZE - LAG)

    nominal_target_balance = (
        TARGETS["fiber.S2_x_minus_y_8"]
        * pair_denominator
    )

    # The feedback is deliberately soft, with a small
    # realization-dependent target perturbation.
    target_balance = nominal_target_balance + rng.normal(
        0.0,
        32.0,
    )

    area = 0
    misses = 0
    pair_balance = 0

    contact_draw = 1.0

    for k, index in enumerate(proposals):
        if area >= target_area:
            break

        cy, cx = divmod(int(index), width)

        cy += HALF
        cx += HALF

        edge_d = edge_distance[cy, cx]

        edge_factor = np.exp(
            -0.5 * ((edge_d - 1.0) / 4.5)**2
        )

        # Reduce the preceding generator's edge radius
        # enhancement to recover complete-component area.
        radius = np.clip(
            radii[k] + 0.30 * edge_factor,
            2.05,
            6.65,
        )

        aspect = aspects[k]

        a = radius * np.sqrt(aspect)
        b = radius / np.sqrt(aspect)

        ox, oy = offsets[k]

        xx = dx - ox
        yy = dy - oy

        u = (
            angle_cos[k] * xx
            + angle_sin[k] * yy
        )

        v = (
            -angle_sin[k] * xx
            + angle_cos[k] * yy
        )

        dist2 = (u / a)**2 + (v / b)**2

        sl = np.s_[
            cy - HALF:cy + HALF + 1,
            cx - HALF:cx + HALF + 1,
        ]

        disk = (dist2 <= 1.0) & inner[sl]

        disk_area = int(np.count_nonzero(disk))

        remaining = target_area - area

        misses += 1

        if disk_area == 0:
            continue

        if disk_area < 6 and remaining >= 6:
            continue

        local = fiber[sl]

        overlap = int(
            np.count_nonzero(disk & local)
        )

        overlap_limit = (
            0.12 if misses < 130 else 0.20
        )

        if overlap > overlap_limit * disk_area:
            continue

        # Preserve the separately generated void geometry.
        if np.any(disk & void[sl]):
            continue

        fresh = disk & ~local

        gain = int(np.count_nonzero(fresh))

        if gain == 0:
            continue

        if gain < 5 and remaining >= 5:
            continue

        horizontal, vertical = _directional_contact(
            fresh,
            local,
        )

        contact = bool(
            overlap or horizontal or vertical
        )

        # Reduce boundary merging relative to the initial
        # generator so less area is boundary-censored.
        local_contact_rate = np.clip(
            contact_rate + 0.10 * edge_factor,
            0.0,
            0.70,
        )

        want_contact = contact_draw < local_contact_rate

        if remaining <= 10:
            want_contact = True

        if contact != want_contact and misses < 85:
            continue

        # Mild directional contact preference supplements the
        # explicit lag statistic without dominating geometry.
        if (
            contact
            and vertical > horizontal
            and misses < 55
            and remaining > 10
        ):
            rejection = min(
                0.40,
                0.08
                + 0.65 * max(aspect_mean - 1.0, 0.0),
            )

            if decisions[k, 0] < rejection:
                continue

        # Enforce exact area using only the terminal section.
        if gain > remaining:
            indices = np.flatnonzero(fresh)

            order = np.argsort(
                dist2.ravel()[indices],
                kind="stable",
            )

            terminal = np.zeros_like(fresh)

            terminal.flat[
                indices[order[:remaining]]
            ] = True

            if remaining <= 10 and misses < 130:
                h, v_contact = _directional_contact(
                    terminal,
                    local,
                )

                if not (h or v_contact):
                    continue

            fresh = terminal
            gain = remaining

        delta = _pair_balance_delta(
            fiber,
            fresh,
            cy,
            cx,
        )

        if remaining > 10 and misses < 120:
            acceptance = _directional_acceptance(
                pair_balance,
                delta,
                area,
                gain,
                target_area,
                target_balance,
                direction_strength,
                misses,
            )

            if decisions[k, 1] >= acceptance:
                continue

        local |= fresh

        area += gain
        pair_balance += delta

        misses = 0
        contact_draw = decisions[k, 2]

    return _core(fiber).copy()


def _complete_region_statistics(mask):
    labels, count = ndi.label(
        mask,
        structure=_cross(),
    )

    if count == 0:
        return {
            "count": 0,
            "diameter_mean": None,
            "diameter_sd": None,
            "nn_mean": None,
            "boundary_area": 0,
        }

    areas = np.bincount(
        labels.ravel(),
        minlength=count + 1,
    )

    complete = np.ones(
        count + 1,
        dtype=bool,
    )

    complete[0] = False

    complete[_border_labels(labels)] = False

    ids = np.flatnonzero(complete)

    complete_areas = areas[ids]

    boundary_area = int(
        mask.sum() - complete_areas.sum()
    )

    if ids.size == 0:
        return {
            "count": 0,
            "diameter_mean": None,
            "diameter_sd": None,
            "nn_mean": None,
            "boundary_area": boundary_area,
        }

    diameters = 2.0 * np.sqrt(
        complete_areas / np.pi
    )

    if ids.size >= 2:
        centroids = np.asarray(
            ndi.center_of_mass(
                mask,
                labels,
                ids,
            ),
            dtype=float,
        )

        distances, _ = cKDTree(
            centroids
        ).query(
            centroids,
            k=2,
        )

        nn_mean = float(
            distances[:, 1].mean()
        )

    else:
        nn_mean = None

    return {
        "count": int(ids.size),
        "diameter_mean": float(diameters.mean()),
        "diameter_sd": float(diameters.std()),
        "nn_mean": nn_mean,
        "boundary_area": boundary_area,
    }


def _measure(fiber, void):
    fiber_stats = _complete_region_statistics(fiber)

    void_stats = _complete_region_statistics(void)

    denominator = SIZE * (SIZE - LAG)

    anisotropy = (
        _pair_balance(fiber) / denominator
    )

    _, void_count = ndi.label(
        void,
        structure=_cross(),
    )

    return {
        "fiber.S2_x_minus_y_8": float(anisotropy),
        "fiber.centroid_nn_mean_px": fiber_stats["nn_mean"],
        "fiber.complete": fiber_stats["count"],
        "fiber.diameter_mean_px": fiber_stats["diameter_mean"],
        "fiber.diameter_sd_px": fiber_stats["diameter_sd"],
        "void.count4": int(void_count),
        "void.diameter_mean_px": void_stats["diameter_mean"],
        "fiber.boundary_area": fiber_stats["boundary_area"],
    }


def _score(metrics):
    errors = []

    for name, target in TARGETS.items():
        if target is None:
            continue

        value = metrics[name]

        if value is None or not np.isfinite(value):
            return np.inf

        errors.append(
            abs(value - target) / SCALES[name]
        )

    return float(np.mean(errors))


def _adaptive_settings(
    rng,
    best_settings,
    metrics,
    target_area,
):
    (
        radius,
        contact,
        spread,
        aspect,
        edge_strength,
        direction_strength,
    ) = best_settings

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
        TARGETS["fiber.centroid_nn_mean_px"]
        - metrics["fiber.centroid_nn_mean_px"]
    )

    # The equivalent-diameter second moment determines the
    # aggregate area represented by complete components.
    target_complete_area = (
        np.pi
        / 4.0
        * TARGETS["fiber.complete"]
        * (
            TARGETS["fiber.diameter_mean_px"]**2
            + TARGETS["fiber.diameter_sd_px"]**2
        )
    )

    target_boundary_area = max(
        0.0,
        target_area - target_complete_area,
    )

    boundary_error = (
        target_boundary_area
        - metrics["fiber.boundary_area"]
    )

    radius = np.clip(
        radius
        + 0.0015 * count_error
        + 0.15 * mean_error
        + 0.035 * nn_error
        + rng.normal(0.0, 0.045),
        3.30,
        4.55,
    )

    contact = np.clip(
        contact
        + 0.0010 * count_error
        + 0.035 * spread_error
        + rng.normal(0.0, 0.018),
        0.10,
        0.48,
    )

    spread = np.clip(
        spread
        + 0.19 * spread_error
        + rng.normal(0.0, 0.045),
        0.50,
        1.40,
    )

    aspect = np.clip(
        aspect
        + 4.0 * anisotropy_error
        + rng.normal(0.0, 0.025),
        1.02,
        1.45,
    )

    edge_strength = np.clip(
        edge_strength
        + 0.00030 * boundary_error
        + rng.normal(0.0, 0.055),
        0.05,
        1.90,
    )

    # Adjust guidance according to residual directional
    # mismatch while allowing stochastic variation.
    direction_strength = np.clip(
        direction_strength
        + 100.0 * abs(anisotropy_error)
        - 0.25
        + rng.normal(0.0, 0.45),
        2.0,
        12.0,
    )

    return (
        float(radius),
        float(contact),
        float(spread),
        float(aspect),
        float(edge_strength),
        float(direction_strength),
    )


def _validate_parameters(parameters):
    options = dict(parameters)

    counts = options.pop(
        "phase_counts",
        TARGET_COUNTS,
    )

    if not isinstance(counts, dict):
        raise ValueError(
            "Expected a dictionary of native phase counts"
        )

    if set(counts) != {"0", "1", "2"}:
        raise ValueError(
            "Expected string phase IDs 0, 1, and 2"
        )

    minimum = {
        "0": 1,
        "1": 1,
        "2": 0,
    }

    for key, value in counts.items():
        if (
            not isinstance(value, (int, np.integer))
            or isinstance(value, (bool, np.bool_))
            or value < minimum[key]
        ):
            raise ValueError(
                "Invalid native phase count"
            )

    if sum(counts.values()) != SIZE**2:
        raise ValueError(
            "Phase counts must sum to 65536"
        )

    options = DEFAULTS | options

    if options.keys() != DEFAULTS.keys():
        raise ValueError(
            "Unknown F1 generation parameter"
        )

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError(
            "Unknown fiber organization"
        )

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            not isinstance(
                value,
                (
                    int,
                    float,
                    np.integer,
                    np.floating,
                ),
            )
            or isinstance(value, (bool, np.bool_))
            or not lower <= value <= upper
        ):
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    return counts, options


def generate_microstructure(seed, parameters):
    """Generate one finite stochastic transverse C/PEEK section.

    Returns
    -------
    numpy.ndarray
        Shape (256, 256), dtype uint8.

        Native labels:
            0: matrix
            1: carbon fiber cross-section
            2: void

    Generation uses at most 24 void candidates, 12 packing
    candidates, and 22000 placement proposals per packing.
    Candidate selection uses the equally weighted mean absolute
    normalized error over the defined visible descriptors.
    """

    counts, options = _validate_parameters(parameters)

    target_area = int(counts["1"])
    target_void = int(counts["2"])

    rng = np.random.default_rng(seed)

    void = None

    for _ in range(MAX_VOID_FIELDS):
        candidate_void = _make_voids(
            rng,
            options["void_dispersion"],
            target_void,
        )

        if _void_is_admissible(
            _core(candidate_void),
            target_void,
        ):
            void = candidate_void
            break

    if void is None:
        raise RuntimeError(
            "F1_EXT_01_R1_BOUNDED_VOID_GENERATION_EXHAUSTED"
        )

    void_core = _core(void)

    best = None
    best_score = np.inf

    best_settings = None
    best_metrics = None

    for k in range(MAX_CANDIDATES):
        if k < len(PACKING_CANDIDATES):
            settings = PACKING_CANDIDATES[k]

        elif best_settings is not None:
            settings = _adaptive_settings(
                rng,
                best_settings,
                best_metrics,
                target_area,
            )

        else:
            settings = (
                float(rng.uniform(3.75, 4.05)),
                float(rng.uniform(0.18, 0.32)),
                float(rng.uniform(0.75, 1.05)),
                float(rng.uniform(1.15, 1.38)),
                float(rng.uniform(0.45, 1.10)),
                float(rng.uniform(3.0, 9.0)),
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

        if not _component_admissible(
            fiber,
            max_extent=128,
            max_noise_fraction=0.03,
        ):
            continue

        metrics = _measure(
            fiber,
            void_core,
        )

        score = _score(metrics)

        if not np.isfinite(score):
            continue

        if score < best_score:
            best = fiber
            best_score = score
            best_settings = settings
            best_metrics = metrics

    if best is None:
        raise RuntimeError(
            "F1_EXT_01_R1_BOUNDED_PACKING_EXHAUSTED"
        )

    result = np.zeros(
        (SIZE, SIZE),
        dtype=np.uint8,
    )

    result[best] = 1
    result[void_core] = 2

    actual = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected = np.asarray(
        [
            counts["0"],
            counts["1"],
            counts["2"],
        ],
        dtype=np.int64,
    )

    if not np.array_equal(actual, expected):
        raise RuntimeError(
            "F1_EXT_01_R1_EXACT_COMPOSITION_FAILURE"
        )

    if not _solid_is_admissible(result == 2):
        raise RuntimeError(
            "F1_EXT_01_R1_SOLID_TOPOLOGY_FAILURE"
        )

    if not _component_admissible(
        result == 1,
        max_extent=128,
        max_noise_fraction=0.03,
    ):
        raise RuntimeError(
            "F1_EXT_01_R1_FIBER_TOPOLOGY_FAILURE"
        )

    if not _void_is_admissible(
        result == 2,
        target_void,
    ):
        raise RuntimeError(
            "F1_EXT_01_R1_VOID_TOPOLOGY_FAILURE"
        )

    return result
