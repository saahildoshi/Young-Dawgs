"""Stochastic composition-conditioned reconstruction of F1_EXT_02.

Uses independently generated, nearly monodisperse circular fibers with
controlled exclusion distances and finite-boundary clipping. Void geometry
is generated from independently randomized perturbed elliptical fields.

Calibration uses only the supplied numerical descriptors. Runtime and
cohort performance have not been externally tested.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_02_MONODISPERSE_FINITE_PACKING"
SIZE = 256
PAD = 10
MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PLACEMENT_PROPOSALS = 22000
MAX_EDGE_PROPOSALS = 3000

DEFAULT_COUNTS = {"0": 46511, "1": 18483, "2": 542}

TARGET_COUNT = 587
TARGET_MEAN = 6.097947063683779
TARGET_STD = 0.23130592959221657
TARGET_NN = 8.238843568433733
TARGET_S2 = 0.0013545866935483902
TARGET_VOID_COUNT = 2
TARGET_VOID_DIAMETER = 19.182445840623714

TARGETS = (
    0.0013545866935483902,
    8.238843568433733,
    587.0,
    6.097947063683779,
    0.23130592959221657,
    2.0,
    19.182445840623714,
)

SCALES = (0.025, 3.0, 80.0, 2.0, 1.5, 3.0, 12.0)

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
    "parent": (1.00, (12.0, 12.0)),
    "dispersed": (0.35, (12.0, 12.0)),
    "clustered": (1.70, (12.0, 12.0)),
    "horizontal": (1.20, (7.0, 20.0)),
    "vertical": (1.20, (20.0, 7.0)),
}

# Minimum center separation and spatial density modulation.
PACKING_CANDIDATES = (
    (7.00, 0.12),
    (7.30, 0.12),
    (6.70, 0.12),
    (7.50, 0.10),
    (7.00, 0.28),
    (7.30, 0.24),
    (6.70, 0.28),
    (7.50, 0.20),
    (6.50, 0.15),
    (7.10, 0.04),
    (7.40, 0.04),
    (6.90, 0.40),
)


def _border_ids(labels):
    return np.unique(
        np.concatenate(
            (labels[0], labels[-1], labels[:, 0], labels[:, -1])
        )
    )


def _touches_border(mask):
    return bool(
        mask[0].any()
        or mask[-1].any()
        or mask[:, 0].any()
        or mask[:, -1].any()
    )


def _spans(mask):
    labels, count = ndi.label(mask)
    if count == 0:
        return False, False

    left = np.unique(labels[:, 0])
    right = np.unique(labels[:, -1])
    top = np.unique(labels[0])
    bottom = np.unique(labels[-1])

    spans_x = np.intersect1d(left[left > 0], right[right > 0]).size > 0
    spans_y = np.intersect1d(top[top > 0], bottom[bottom > 0]).size > 0
    return bool(spans_x), bool(spans_y)


def _component_rules(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask)

    if count == 0:
        return not mask.any()

    areas = np.bincount(labels.ravel())[1:]
    total = int(areas.sum())

    if total == 0:
        return False

    if areas[areas <= 3].sum() / total > max_noise_fraction:
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue
        if max(s.stop - s.start for s in extent) > max_extent:
            return False

    spans_x, spans_y = _spans(mask)
    return not spans_x and not spans_y


def _solid_is_admissible(void):
    solid = ~void

    if ndi.label(solid)[1] != 1:
        return False

    return bool(
        solid[0].any()
        and solid[-1].any()
        and solid[:, 0].any()
        and solid[:, -1].any()
    )


def _ranked_void(rng, cy, cx, area, dispersion):
    """Generate an exact-area perturbed elliptical level-set region."""
    if area == 0:
        return np.zeros((SIZE, SIZE), dtype=bool)

    y, x = np.ogrid[:SIZE, :SIZE]
    dy = y - cy
    dx = x - cx

    angle = rng.uniform(0.0, 2.0 * np.pi)
    aspect = np.clip(
        rng.uniform(1.15, 2.15) * dispersion**0.4,
        1.0,
        2.8,
    )

    u = dx * np.cos(angle) + dy * np.sin(angle)
    v = -dx * np.sin(angle) + dy * np.cos(angle)

    a = np.sqrt(aspect)
    b = 1.0 / a
    u = u / a
    v = v / b

    theta = np.arctan2(v, u)
    radius = np.hypot(u, v)

    modulation = np.ones((SIZE, SIZE), dtype=float)

    for harmonic, amplitude in (
        (2, 0.045),
        (3, 0.085),
        (4, 0.065),
        (5, 0.045),
        (7, 0.025),
    ):
        phase = rng.uniform(0.0, 2.0 * np.pi)
        modulation += (
            amplitude
            * rng.uniform(0.65, 1.30)
            * np.cos(harmonic * theta + phase)
        )

    field = radius / np.maximum(modulation, 0.65)
    indices = np.argsort(field.ravel(), kind="stable")[:area]

    mask = np.zeros((SIZE, SIZE), dtype=bool)
    mask.flat[indices] = True
    return mask


def _make_voids(rng, target_void, dispersion):
    """Construct an interior void and a boundary-censored void."""
    if target_void == 0:
        return np.zeros((SIZE, SIZE), dtype=bool)

    if target_void < 2:
        return None

    # The stated complete equivalent diameter corresponds to 289 pixels.
    # The remaining 253 pixels are assigned to an edge-censored region.
    interior_area = int(
        round(target_void * 289.0 / 542.0)
    )
    interior_area = int(np.clip(interior_area, 1, target_void - 1))
    edge_area = target_void - interior_area

    cy, cx = rng.uniform(34.0, SIZE - 35.0, size=2)
    interior = _ranked_void(
        rng, cy, cx, interior_area, dispersion
    )

    if _touches_border(interior) or ndi.label(interior)[1] != 1:
        return None

    side = int(rng.integers(0, 4))
    tangent = rng.uniform(25.0, SIZE - 26.0)
    inset = rng.uniform(-3.0, 2.5)

    if side == 0:
        cy, cx = inset, tangent
    elif side == 1:
        cy, cx = SIZE - 1 - inset, tangent
    elif side == 2:
        cy, cx = tangent, inset
    else:
        cy, cx = tangent, SIZE - 1 - inset

    edge = _ranked_void(rng, cy, cx, edge_area, dispersion)

    if not _touches_border(edge) or ndi.label(edge)[1] != 1:
        return None

    if np.any(edge & ndi.binary_dilation(interior, iterations=2)):
        return None

    void = interior | edge

    if int(void.sum()) != target_void:
        return None

    if ndi.label(void)[1] != 2:
        return None

    if not _component_rules(void, 80, 0.03):
        return None

    if not _solid_is_admissible(void):
        return None

    return void


def _make_disk_templates(rng, number=256):
    """Rank local pixels by distance from randomized subpixel centers.

    A prefix of each ranking is an approximately circular, connected
    cross-section of the requested integer area.
    """
    dy, dx = np.mgrid[-4:5, -4:5]
    dy = dy.ravel()
    dx = dx.ravel()

    offsets = rng.uniform(-0.5, 0.5, size=(number, 2))
    distance = (
        (dy[None, :] - offsets[:, 0, None])**2
        + (dx[None, :] - offsets[:, 1, None])**2
    )

    order = np.argsort(distance, axis=1, kind="stable")

    return dy[order], dx[order]


def _sample_complete_areas(rng, count, total_area, spread):
    """Sample narrow fiber-size dispersion with an exact aggregate area."""
    if count <= 0:
        return None

    mean_area = total_area / count

    if not 20.0 <= mean_area <= 39.0:
        return None

    # First-order conversion from diameter dispersion to area dispersion.
    area_sd = TARGET_STD * np.sqrt(np.pi * mean_area) * spread
    area_sd = np.sqrt(max(area_sd**2 - 1.0 / 12.0, 0.25))

    fluctuations = np.clip(rng.normal(size=count), -3.5, 3.5)
    fluctuations -= fluctuations.mean()

    raw = mean_area + area_sd * fluctuations
    areas = np.clip(np.rint(raw), 18, 44).astype(np.int32)

    for _ in range(8):
        difference = int(total_area - areas.sum())

        if difference == 0:
            rng.shuffle(areas)
            return areas

        if difference > 0:
            available = np.flatnonzero(areas < 44)

            if available.size == 0:
                return None

            residual = raw[available] - areas[available]
            order = np.argsort(-residual, kind="stable")
            chosen = available[order[:difference]]
            areas[chosen] += 1

        else:
            available = np.flatnonzero(areas > 18)

            if available.size == 0:
                return None

            residual = areas[available] - raw[available]
            order = np.argsort(-residual, kind="stable")
            chosen = available[order[: -difference]]
            areas[chosen] -= 1

    if int(areas.sum()) != total_area:
        return None

    rng.shuffle(areas)
    return areas


def _exclusion_offsets(separation):
    extent = int(np.ceil(separation))
    dy, dx = np.mgrid[-extent:extent + 1, -extent:extent + 1]
    keep = dy**2 + dx**2 < separation**2
    return dy[keep], dx[keep]


def _try_place(
    fiber,
    blocked,
    center_blocked,
    cy,
    cx,
    area,
    template_y,
    template_x,
    exclusion_y,
    exclusion_x,
    require_edge,
):
    """Place an isolated disk, permitting clipping only at the crop edge."""
    py = cy + PAD
    px = cx + PAD

    if center_blocked[py, px]:
        return 0

    yy = cy + template_y[:area]
    xx = cx + template_x[:area]

    inside = (
        (yy >= 0)
        & (yy < SIZE)
        & (xx >= 0)
        & (xx < SIZE)
    )

    if require_edge:
        yy = yy[inside]
        xx = xx[inside]

        if yy.size < 12:
            return 0

        touches_edge = np.any(
            (yy == 0)
            | (yy == SIZE - 1)
            | (xx == 0)
            | (xx == SIZE - 1)
        )

        if not touches_edge:
            return 0

    else:
        if not inside.all():
            return 0

        if np.any(
            (yy == 0)
            | (yy == SIZE - 1)
            | (xx == 0)
            | (xx == SIZE - 1)
        ):
            return 0

    by = yy + PAD
    bx = xx + PAD

    if np.any(blocked[by, bx]):
        return 0

    fiber[yy, xx] = True

    # Exclude overlaps and four-neighbor contacts with existing fibers.
    blocked[by, bx] = True
    blocked[by - 1, bx] = True
    blocked[by + 1, bx] = True
    blocked[by, bx - 1] = True
    blocked[by, bx + 1] = True

    center_blocked[
        py + exclusion_y,
        px + exclusion_x,
    ] = True

    return int(yy.size)


def _edge_center(rng):
    side = int(rng.integers(0, 4))
    tangent = int(rng.integers(4, SIZE - 4))

    inset = int(
        rng.choice(
            (-1, 0, 1, 2),
            p=(0.08, 0.24, 0.40, 0.28),
        )
    )

    if side == 0:
        return inset, tangent
    if side == 1:
        return SIZE - 1 - inset, tangent
    if side == 2:
        return tangent, inset

    return tangent, SIZE - 1 - inset


def _proposal_weights(rng, void, modulation, options):
    organization_scale, sigma = ORGANIZATION[
        options["fiber_organization"]
    ]

    field = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=sigma,
        mode="reflect",
    )

    field -= field.mean()
    field /= max(field.std(), 1e-12)

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros((SIZE, SIZE), dtype=float)

    density = np.exp(
        np.clip(
            modulation * organization_scale * field
            + options["fiber_void_association"] * near_void,
            -3.0,
            3.0,
        )
    )

    weights = density[4:-4, 4:-4].ravel()
    return weights / weights.sum()


def _pack_fibers(
    rng,
    void,
    target_area,
    complete_count,
    edge_goal,
    separation,
    modulation,
    options,
    templates,
):
    fiber = np.zeros((SIZE, SIZE), dtype=bool)

    blocked = np.pad(
        void,
        PAD,
        mode="constant",
        constant_values=False,
    )

    center_blocked = np.zeros_like(blocked)

    template_y, template_x = templates
    template_count = template_y.shape[0]

    exclusion_y, exclusion_x = _exclusion_offsets(separation)

    mean_area = np.pi * (
        TARGET_MEAN**2 + TARGET_STD**2
    ) / 4.0

    area_sd = (
        TARGET_STD
        * np.sqrt(np.pi * mean_area)
        * options["fiber_size_spread"]
    )

    edge_area = 0
    proposals_used = 0

    # Establish the finite-boundary population before interior packing.
    for _ in range(MAX_EDGE_PROPOSALS):
        if edge_area >= edge_goal - 8:
            break

        proposals_used += 1

        cy, cx = _edge_center(rng)
        disk_area = int(
            np.clip(
                np.rint(rng.normal(mean_area, area_sd)),
                20,
                40,
            )
        )

        index = int(rng.integers(template_count))

        gain = _try_place(
            fiber,
            blocked,
            center_blocked,
            cy,
            cx,
            disk_area,
            template_y[index],
            template_x[index],
            exclusion_y,
            exclusion_x,
            True,
        )

        edge_area += gain

    if edge_area < edge_goal - 8:
        return None

    interior_area = target_area - edge_area

    complete_areas = _sample_complete_areas(
        rng,
        complete_count,
        interior_area,
        options["fiber_size_spread"],
    )

    if complete_areas is None:
        return None

    remaining_proposals = MAX_PLACEMENT_PROPOSALS - proposals_used
    weights = _proposal_weights(
        rng, void, modulation, options
    )

    proposals = rng.choice(
        weights.size,
        size=remaining_proposals,
        replace=True,
        p=weights,
    )

    template_indices = rng.integers(
        template_count,
        size=remaining_proposals,
    )

    width = SIZE - 8
    placed = 0
    accumulated_area = edge_area

    for proposal, index in zip(proposals, template_indices):
        if placed == complete_count:
            break

        cy, cx = divmod(int(proposal), width)
        cy += 4
        cx += 4

        disk_area = int(complete_areas[placed])

        gain = _try_place(
            fiber,
            blocked,
            center_blocked,
            cy,
            cx,
            disk_area,
            template_y[index],
            template_x[index],
            exclusion_y,
            exclusion_x,
            False,
        )

        if gain == 0:
            continue

        placed += 1
        accumulated_area += gain

    if placed != complete_count:
        return None

    if accumulated_area != target_area:
        return None

    if int(fiber.sum()) != target_area:
        return None

    if np.any(fiber & void):
        return None

    return fiber


def _fiber_metrics(fiber):
    labels, count = ndi.label(fiber)

    if count == 0:
        return None

    areas = np.bincount(labels.ravel(), minlength=count + 1)
    border = _border_ids(labels)

    complete = np.ones(count + 1, dtype=bool)
    complete[0] = False
    complete[border] = False

    ids = np.flatnonzero(complete)

    if ids.size < 2:
        return None

    diameters = 2.0 * np.sqrt(areas[ids] / np.pi)

    centroids = np.asarray(
        ndi.center_of_mass(fiber, labels, ids),
        dtype=float,
    )

    distances, _ = cKDTree(centroids).query(
        centroids,
        k=2,
    )

    nn_mean = float(distances[:, 1].mean())

    s2_x = np.mean(fiber[:, :-8] & fiber[:, 8:])
    s2_y = np.mean(fiber[:-8, :] & fiber[8:, :])

    return (
        float(s2_x - s2_y),
        nn_mean,
        float(ids.size),
        float(diameters.mean()),
        float(diameters.std()),
    )


def _void_metrics(void):
    labels, count = ndi.label(void)

    if count == 0:
        return 0.0, None

    areas = np.bincount(labels.ravel(), minlength=count + 1)
    border = _border_ids(labels)

    complete = np.ones(count + 1, dtype=bool)
    complete[0] = False
    complete[border] = False

    ids = np.flatnonzero(complete)

    if ids.size == 0:
        return float(count), None

    diameters = 2.0 * np.sqrt(areas[ids] / np.pi)

    return float(count), float(diameters.mean())


def _score(fiber_metrics, void_metrics):
    metrics = tuple(fiber_metrics) + tuple(void_metrics)
    errors = []

    for value, target, scale in zip(metrics, TARGETS, SCALES):
        if value is None or not np.isfinite(value):
            return np.inf

        errors.append(abs(value - target) / scale)

    return float(np.mean(errors))


def _validate_parameters(parameters):
    options = dict(parameters)
    counts = options.pop("phase_counts", DEFAULT_COUNTS.copy())

    if not isinstance(counts, dict):
        raise ValueError("phase_counts must be a dictionary")

    if set(counts) != {"0", "1", "2"}:
        raise ValueError("Expected string phase IDs '0', '1', and '2'")

    for key, value in counts.items():
        if isinstance(value, (bool, np.bool_)):
            raise ValueError("Phase counts must be integers")

        if not isinstance(value, (int, np.integer)):
            raise ValueError("Phase counts must be integers")

        minimum = 0 if key == "2" else 1

        if value < minimum:
            raise ValueError("Invalid phase count")

    counts = {key: int(value) for key, value in counts.items()}

    if sum(counts.values()) != SIZE**2:
        raise ValueError("Phase counts must sum to 65536")

    options = {**DEFAULTS, **options}

    if set(options) != set(DEFAULTS):
        raise ValueError("Unknown generator parameter")

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown fiber organization")

    for key, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[key]

        if isinstance(value, (bool, np.bool_)):
            raise ValueError("Numeric parameters cannot be boolean")

        if not isinstance(
            value,
            (int, float, np.integer, np.floating),
        ):
            raise ValueError("Expected numeric parameter")

        if not lower <= value <= upper:
            raise ValueError(
                f"Parameter outside registered bounds: {key}"
            )

    return counts, options


def generate_microstructure(seed, parameters):
    counts, options = _validate_parameters(parameters)

    rng = np.random.default_rng(seed)

    target_area = counts["1"]
    target_void = counts["2"]

    void = None

    for _ in range(MAX_VOID_FIELDS):
        candidate = _make_voids(
            rng,
            target_void,
            options["void_dispersion"],
        )

        if candidate is None:
            continue

        if int(candidate.sum()) != target_void:
            continue

        if not _solid_is_admissible(candidate):
            continue

        void = candidate
        break

    if void is None:
        raise RuntimeError("F1_EXT_02_BOUNDED_VOID_EXHAUSTED")

    void_metrics = _void_metrics(void)

    templates = _make_disk_templates(rng)

    # Small realization-level variations preserve a stochastic population
    # rather than forcing identical component statistics across seeds.
    nominal_count = TARGET_COUNT * target_area / DEFAULT_COUNTS["1"]

    count_jitter = np.clip(
        rng.normal(0.0, 4.0),
        -9.0,
        9.0,
    )

    complete_count = max(
        2,
        int(np.rint(nominal_count + count_jitter)),
    )

    realization_mean = TARGET_MEAN + np.clip(
        rng.normal(0.0, 0.025),
        -0.055,
        0.055,
    )

    nominal_complete_area = int(
        np.rint(
            complete_count
            * np.pi
            * (
                realization_mean**2
                + (
                    TARGET_STD
                    * options["fiber_size_spread"]
                )**2
            )
            / 4.0
        )
    )

    # Account explicitly for the composition contributed by censored fibers.
    edge_goal = target_area - nominal_complete_area

    minimum_edge_area = int(np.rint(0.035 * target_area))
    maximum_edge_area = int(np.rint(0.11 * target_area))

    edge_goal = int(
        np.clip(
            edge_goal,
            minimum_edge_area,
            maximum_edge_area,
        )
    )

    best = None
    best_score = np.inf

    for separation, modulation in PACKING_CANDIDATES[:MAX_CANDIDATES]:
        separation += rng.uniform(-0.075, 0.075)

        candidate = _pack_fibers(
            rng,
            void,
            target_area,
            complete_count,
            edge_goal,
            separation,
            modulation,
            options,
            templates,
        )

        if candidate is None:
            continue

        if not _component_rules(candidate, 128, 0.03):
            continue

        metrics = _fiber_metrics(candidate)

        if metrics is None:
            continue

        score = _score(metrics, void_metrics)

        if score < best_score:
            best = candidate.copy()
            best_score = score

        if best_score < 0.018:
            break

    if best is None:
        raise RuntimeError("F1_EXT_02_BOUNDED_PACKING_EXHAUSTED")

    result = best.astype(np.uint8)
    result[void] = 2

    actual_counts = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected_counts = np.array(
        [counts["0"], counts["1"], counts["2"]],
        dtype=np.int64,
    )

    if not np.array_equal(actual_counts, expected_counts):
        raise RuntimeError("F1_EXT_02_COMPOSITION_MISMATCH")

    if not _component_rules(result == 1, 128, 0.03):
        raise RuntimeError("F1_EXT_02_INVALID_FIBER_TOPOLOGY")

    if not _component_rules(result == 2, 80, 0.03):
        raise RuntimeError("F1_EXT_02_INVALID_VOID_TOPOLOGY")

    if not _solid_is_admissible(result == 2):
        raise RuntimeError("F1_EXT_02_INVALID_SOLID_DOMAIN")

    return result
