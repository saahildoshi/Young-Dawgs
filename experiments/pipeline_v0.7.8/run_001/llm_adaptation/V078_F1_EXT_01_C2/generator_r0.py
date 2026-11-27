"""Composition-conditioned stochastic reconstruction of F1_EXT_01."""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_01_INITIAL_ADAPTATION"

SIZE = 256
PAD = 16
N = 288
HALF = 10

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
    "parent": (0.30, (6.0, 17.0)),
    "dispersed": (0.14, (12.0, 12.0)),
    "clustered": (0.52, (12.0, 12.0)),
    "horizontal": (0.45, (5.0, 20.0)),
    "vertical": (0.45, (20.0, 5.0)),
}

# Radius, contact probability, radius dispersion,
# horizontal aspect ratio, boundary concentration.
PACKING_CANDIDATES = (
    (3.80, 0.28, 0.80, 1.18, 1.00),
    (3.95, 0.28, 0.95, 1.20, 1.25),
    (3.70, 0.37, 0.85, 1.15, 1.40),
    (4.10, 0.24, 1.05, 1.28, 1.00),
    (3.85, 0.36, 0.95, 1.24, 1.25),
    (4.00, 0.33, 1.10, 1.13, 1.50),
    (3.65, 0.40, 1.00, 1.32, 1.20),
    (4.15, 0.20, 0.80, 1.18, 1.50),
)


def _cross():
    return ndi.generate_binary_structure(2, 1)


def _core(array):
    return array[PAD:PAD + SIZE, PAD:PAD + SIZE]


def _border_labels(labels):
    return np.unique(
        np.concatenate(
            (labels[0], labels[-1], labels[:, 0], labels[:, -1])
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

    areas = np.bincount(labels.ravel())[1:]
    total = int(areas.sum())

    # Conservative rejection of small disconnected fragments.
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

    # The undefined complete-region diameter and single void
    # component motivate a boundary-censored pore representation.
    if not np.any(_border_labels(labels) > 0):
        return False

    return _component_admissible(void, 80, 0.03)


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
    cosine, sine = np.cos(angle), np.sin(angle)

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

    # Ranking the geometric field enforces exact composition
    # without adding independently scattered void pixels.
    order = np.argsort(field.ravel(), kind="stable")[:target_void]

    mask = np.zeros((SIZE, SIZE), dtype=bool)
    mask.flat[order] = True

    _core(result)[:] = mask
    return result


def _proposal_distribution(rng, void, options, edge_strength):
    scale, sigma = ORGANIZATION[options["fiber_organization"]]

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

    # Edge enhancement accounts for the substantial fraction
    # of fiber area omitted from complete-region statistics.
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

    # Include exterior centers so sections may be naturally
    # clipped by the physical crop rather than reflected.
    valid = log_density[HALF:N - HALF, HALF:N - HALF].copy()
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

    return horizontal, vertical


def _pack_fibers(rng, void, settings, options, target_area):
    radius_mean, contact_rate, spread, aspect_mean, edge_strength = settings

    fiber = np.zeros((N, N), dtype=bool)
    inner = np.zeros_like(fiber)
    _core(inner)[:] = True

    dy, dx = np.mgrid[
        -HALF:HALF + 1,
        -HALF:HALF + 1
    ]

    weights, edge_distance = _proposal_distribution(
        rng, void, options, edge_strength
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
            0.10,
            MAX_PROPOSALS,
        ),
        0.80,
        1.65,
    )

    offsets = rng.uniform(
        -0.5, 0.5, size=(MAX_PROPOSALS, 2)
    )

    angles = rng.normal(0.0, 0.32, MAX_PROPOSALS)
    angle_cos = np.cos(angles)
    angle_sin = np.sin(angles)

    decisions = rng.random((MAX_PROPOSALS, 2))

    area = 0
    misses = 0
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

        radius = np.clip(
            radii[k] + 0.50 * edge_factor,
            2.05,
            6.65,
        )

        aspect = aspects[k]
        a = radius * np.sqrt(aspect)
        b = radius / np.sqrt(aspect)

        ox, oy = offsets[k]

        xx = dx - ox
        yy = dy - oy

        u = angle_cos[k] * xx + angle_sin[k] * yy
        v = -angle_sin[k] * xx + angle_cos[k] * yy

        dist2 = (u / a)**2 + (v / b)**2

        sl = np.s_[
            cy - HALF:cy + HALF + 1,
            cx - HALF:cx + HALF + 1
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

        overlap = int(np.count_nonzero(disk & local))
        overlap_limit = 0.12 if misses < 130 else 0.20

        if overlap > overlap_limit * disk_area:
            continue

        # Preserve the pore geometry without clipping fibers
        # against the void or altering its pixel count.
        if np.any(disk & void[sl]):
            continue

        fresh = disk & ~local
        gain = int(np.count_nonzero(fresh))

        if gain == 0:
            continue

        if gain < 5 and remaining >= 5:
            continue

        horizontal, vertical = _directional_contact(fresh, local)
        contact = bool(overlap or horizontal or vertical)

        local_contact_rate = np.clip(
            contact_rate + 0.18 * edge_factor,
            0.0,
            0.75,
        )

        want_contact = contact_draw < local_contact_rate

        if remaining <= 10:
            want_contact = True

        # Relax the contact preference after repeated misses,
        # rather than terminate a feasible high-density packing.
        if contact != want_contact and misses < 85:
            continue

        # Favor horizontal chains of near-circular sections.
        # This provides a directional S2 adjustment without
        # requiring long aligned individual inclusions.
        if (
            contact
            and vertical > horizontal
            and misses < 65
            and remaining > 10
        ):
            rejection = min(
                0.55,
                0.10 + 0.90 * max(aspect_mean - 1.0, 0.0),
            )

            if decisions[k, 0] < rejection:
                continue

        if gain > remaining:
            indices = np.flatnonzero(fresh)

            order = np.argsort(
                dist2.ravel()[indices],
                kind="stable",
            )

            terminal = np.zeros_like(fresh)
            terminal.flat[indices[order[:remaining]]] = True

            if remaining <= 10 and misses < 130:
                h, v_contact = _directional_contact(terminal, local)
                if not (h or v_contact):
                    continue

            fresh = terminal
            gain = remaining

        local |= fresh
        area += gain

        misses = 0
        contact_draw = decisions[k, 1]

    return _core(fiber).copy()


def _complete_region_statistics(mask):
    labels, count = ndi.label(mask, structure=_cross())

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

    complete = np.ones(count + 1, dtype=bool)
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

    diameters = 2.0 * np.sqrt(complete_areas / np.pi)

    if ids.size >= 2:
        centroids = np.asarray(
            ndi.center_of_mass(mask, labels, ids),
            dtype=float,
        )

        distances, _ = cKDTree(centroids).query(
            centroids,
            k=2,
        )

        nn_mean = float(distances[:, 1].mean())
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

    lag = 8

    s2_x = np.mean(
        fiber[:, :-lag] & fiber[:, lag:]
    )

    s2_y = np.mean(
        fiber[:-lag, :] & fiber[lag:, :]
    )

    _, void_count = ndi.label(void, structure=_cross())

    return {
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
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


def _adaptive_settings(rng, best_settings, metrics, target_area):
    radius, contact, spread, aspect, edge_strength = best_settings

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

    target_complete_area = (
        np.pi / 4.0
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
        + 0.0018 * count_error
        + 0.12 * mean_error
        + 0.045 * nn_error
        + rng.normal(0.0, 0.055),
        3.20,
        4.65,
    )

    contact = np.clip(
        contact
        + 0.00065 * count_error
        + 0.045 * spread_error
        + rng.normal(0.0, 0.025),
        0.12,
        0.52,
    )

    spread = np.clip(
        spread
        + 0.16 * spread_error
        + rng.normal(0.0, 0.055),
        0.50,
        1.45,
    )

    aspect = np.clip(
        aspect
        + 7.0 * anisotropy_error
        + rng.normal(0.0, 0.025),
        0.95,
        1.48,
    )

    edge_strength = np.clip(
        edge_strength
        + 0.00030 * boundary_error
        + rng.normal(0.0, 0.08),
        0.35,
        2.20,
    )

    return (
        float(radius),
        float(contact),
        float(spread),
        float(aspect),
        float(edge_strength),
    )


def _validate_parameters(parameters):
    options = dict(parameters)
    counts = options.pop("phase_counts", TARGET_COUNTS)

    if not isinstance(counts, dict):
        raise ValueError("Expected a dictionary of native phase counts")

    if set(counts) != {"0", "1", "2"}:
        raise ValueError("Expected string phase IDs 0, 1, and 2")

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

    options = DEFAULTS | options

    if options.keys() != DEFAULTS.keys():
        raise ValueError("Unknown F1 generation parameter")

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
            or not lower <= value <= upper
        ):
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    return counts, options


def generate_microstructure(seed, parameters):
    """
    Generate one finite stochastic transverse C/PEEK section.

    Labels
    ------
    0 : matrix
    1 : carbon fiber cross-section
    2 : void

    Generation is bounded by 24 void fields, 12 fiber packings,
    and 22,000 placement proposals per packing. Candidate
    selection uses only the supplied structural descriptors.

    The initial parameter schedule is heuristic and has not
    been externally evaluated.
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
            "F1_EXT_01_BOUNDED_VOID_GENERATION_EXHAUSTED"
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
                float(rng.uniform(3.65, 4.05)),
                float(rng.uniform(0.25, 0.38)),
                float(rng.uniform(0.75, 1.10)),
                float(rng.uniform(1.10, 1.30)),
                float(rng.uniform(0.85, 1.55)),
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

        metrics = _measure(fiber, void_core)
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
            "F1_EXT_01_BOUNDED_PACKING_EXHAUSTED"
        )

    result = np.zeros((SIZE, SIZE), dtype=np.uint8)
    result[best] = 1
    result[void_core] = 2

    actual = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected = np.asarray(
        [counts["0"], counts["1"], counts["2"]],
        dtype=np.int64,
    )

    if not np.array_equal(actual, expected):
        raise RuntimeError("F1_EXT_01_EXACT_COMPOSITION_FAILURE")

    if not _solid_is_admissible(result == 2):
        raise RuntimeError("F1_EXT_01_SOLID_TOPOLOGY_FAILURE")

    if not _component_admissible(result == 1, 128, 0.03):
        raise RuntimeError("F1_EXT_01_FIBER_TOPOLOGY_FAILURE")

    if not _void_is_admissible(result == 2, target_void):
        raise RuntimeError("F1_EXT_01_VOID_TOPOLOGY_FAILURE")

    return result
