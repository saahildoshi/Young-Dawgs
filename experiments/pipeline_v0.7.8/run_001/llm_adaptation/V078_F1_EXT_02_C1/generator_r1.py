"""Registered structural-feedback revision for F1_EXT_02.

Development evidence:
    All four realizations satisfied composition and geometry constraints.
    Mean visible loss: 0.02282200685295813.
    The dominant remaining error was complete-fiber nearest-neighbor
    distance: 7.92625434817369 px versus 8.238843568433733 px.

Revision:
    Introduce controlled centroid exclusion during stochastic packing.
    Reduce the tendency toward closely spaced fiber pairs while retaining
    stochastic spatial organization and approximate circular sections.
    Calibrate complete-fiber areas more tightly to the diameter targets.
    Retain the successful two-component void construction.
    Select candidates using the original normalized absolute-error loss.

The revised module has not been externally evaluated.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_02_COMPOSITION_CONDITIONED_R1"

SIZE = 256
PAD = 7
N = 270

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PROPOSALS = 22000

DEFAULT_COUNTS = {"0": 46511, "1": 18483, "2": 542}

TARGETS = {
    "fiber.S2_x_minus_y_8": 0.0013545866935483902,
    "fiber.centroid_nn_mean_px": 8.238843568433733,
    "fiber.complete": 587,
    "fiber.diameter_mean_px": 6.097947063683779,
    "fiber.diameter_sd_px": 0.23130592959221657,
    "void.count4": 2,
    "void.diameter_mean_px": 19.182445840623714,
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
    "parent": (0.12, (12, 12)),
    "dispersed": (0.05, (12, 12)),
    "clustered": (0.30, (12, 12)),
    "horizontal": (0.24, (8, 18)),
    "vertical": (0.24, (18, 8)),
}

TARGET_COMPLETE = 587
TARGET_FIBER_AREA_MEAN = 29.247
TARGET_FIBER_AREA_SD = 2.215
TARGET_COMPLETE_VOID_AREA = 289

LOCAL_RADIUS = 6
LOCAL_WIDTH = 13

MIN_BOUNDARY_AREA = 10
MAX_BOUNDARY_AREA = 27

# Settings:
# (minimum centroid separation, guided proposal fraction,
#  horizontal guide probability, guide distance lower, guide distance upper)
PACKING_SETTINGS = (
    (7.40, 0.18, 0.12, 8.15, 10.00),
    (7.65, 0.16, 0.12, 8.25, 10.10),
    (7.20, 0.12, 0.10, 8.10, 10.20),
    (7.85, 0.10, 0.12, 8.35, 10.25),
    (7.50, 0.06, 0.18, 8.20, 10.20),
    (7.30, 0.25, 0.06, 8.10, 9.80),
    (7.70, 0.20, 0.20, 8.30, 10.10),
    (7.10, 0.00, 0.00, 8.10, 10.20),
    (7.55, 0.12, 0.10, 8.25, 10.00),
    (7.35, 0.18, 0.15, 8.15, 10.00),
    (6.90, 0.18, 0.10, 8.00, 9.80),
    (0.00, 0.22, 0.10, 7.50, 9.30),
)


def _validate_parameters(parameters):
    options = parameters.copy()
    counts = options.pop("phase_counts", DEFAULT_COUNTS.copy())

    if not isinstance(counts, dict) or set(counts) != {"0", "1", "2"}:
        raise ValueError("Expected native phase counts with string phase IDs")

    if any(
        isinstance(value, (bool, np.bool_))
        or not isinstance(value, (int, np.integer))
        or value < 0
        for value in counts.values()
    ):
        raise ValueError("Phase counts must be nonnegative integers")

    counts = {key: int(value) for key, value in counts.items()}

    if sum(counts.values()) != SIZE * SIZE:
        raise ValueError("Phase counts do not sum to the native crop area")

    if counts["0"] == 0 or counts["1"] == 0:
        raise ValueError("Matrix and fiber phases must be nonempty")

    options = DEFAULTS | options

    if set(options) != set(DEFAULTS):
        raise ValueError("Unknown F1 generation parameter")

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown fiber organization")

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(
                value, (int, float, np.integer, np.floating)
            )
            or not np.isfinite(value)
            or not lower <= value <= upper
        ):
            raise ValueError(f"Invalid F1 parameter: {name}")

    return counts, options


def _component_information(mask):
    labels, count = ndi.label(mask)
    areas = np.bincount(labels.ravel(), minlength=count + 1)

    edge_ids = np.unique(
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
    complete[edge_ids] = False
    complete[0] = False

    return labels, count, areas, complete


def _phase_is_admissible(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask)

    if count == 0:
        return not mask.any()

    areas = np.bincount(labels.ravel())[1:]

    if areas[areas < 3].sum() > max_noise_fraction * areas.sum():
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue

        sy, sx = extent
        height = sy.stop - sy.start
        width = sx.stop - sx.start

        if max(height, width) > max_extent:
            return False

        if height == SIZE or width == SIZE:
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


def _ranked_blob(rng, center, area, aspect):
    """Rasterize a stochastic compact irregular region at exact area."""
    if area == 0:
        return np.zeros((SIZE, SIZE), dtype=bool)

    cy, cx = center
    y, x = np.ogrid[:SIZE, :SIZE]

    theta = rng.uniform(0.0, 2.0 * np.pi)
    dy = y - cy
    dx = x - cx

    u = dx * np.cos(theta) + dy * np.sin(theta)
    v = -dx * np.sin(theta) + dy * np.cos(theta)

    u /= np.sqrt(aspect)
    v *= np.sqrt(aspect)

    radius = np.hypot(u, v)
    angle = np.arctan2(v, u)

    radial_modulation = np.ones_like(radius)

    for harmonic, amplitude in (
        (2, 0.065),
        (3, 0.055),
        (4, 0.035),
        (5, 0.020),
    ):
        radial_modulation += (
            rng.uniform(0.35, 1.0)
            * amplitude
            * np.cos(
                harmonic * angle
                + rng.uniform(0.0, 2.0 * np.pi)
            )
        )

    distance = radius / radial_modulation

    order = np.argpartition(
        distance.ravel(), area - 1
    )[:area]

    mask = np.zeros((SIZE, SIZE), dtype=bool)
    mask.flat[order] = True

    return mask


def _make_voids(rng, target_void, options):
    """Preserve one complete void and one boundary-censored void."""
    if target_void == 0:
        return np.zeros((SIZE, SIZE), dtype=bool)

    dispersion = options["void_dispersion"]

    if target_void < 20:
        return _ranked_blob(
            rng,
            rng.uniform(20, SIZE - 21, size=2),
            target_void,
            1.0,
        )

    complete_area = int(
        np.clip(
            round(target_void * TARGET_COMPLETE_VOID_AREA / 542.0),
            10,
            target_void - 10,
        )
    )

    boundary_area = target_void - complete_area

    side = int(rng.integers(4))
    along = rng.uniform(24.0, SIZE - 25.0)
    depth = rng.uniform(-2.0, 4.0)

    if side == 0:
        boundary_center = np.array((depth, along))
    elif side == 1:
        boundary_center = np.array((SIZE - 1 - depth, along))
    elif side == 2:
        boundary_center = np.array((along, depth))
    else:
        boundary_center = np.array((along, SIZE - 1 - depth))

    complete_center = rng.uniform(20.0, SIZE - 21.0, size=2)

    if (
        np.linalg.norm(complete_center - boundary_center)
        < 35.0 * dispersion
    ):
        return None

    complete_void = _ranked_blob(
        rng,
        complete_center,
        complete_area,
        rng.uniform(0.70, 1.45),
    )

    boundary_void = _ranked_blob(
        rng,
        boundary_center,
        boundary_area,
        rng.uniform(0.65, 1.55),
    )

    if np.any(complete_void & boundary_void):
        return None

    if (
        complete_void[0, :].any()
        or complete_void[-1, :].any()
        or complete_void[:, 0].any()
        or complete_void[:, -1].any()
    ):
        return None

    if not (
        boundary_void[0, :].any()
        or boundary_void[-1, :].any()
        or boundary_void[:, 0].any()
        or boundary_void[:, -1].any()
    ):
        return None

    void = complete_void | boundary_void

    if ndi.label(void)[1] != 2:
        return None

    return void


def _select_void_field(rng, target_void, options):
    for _ in range(MAX_VOID_FIELDS):
        void = _make_voids(rng, target_void, options)

        if void is None or int(void.sum()) != target_void:
            continue

        if not _phase_is_admissible(void, 80, 0.03):
            continue

        if not _solid_is_admissible(void):
            continue

        return void

    raise RuntimeError("F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED")


def _integer_areas(rng, count, total, spread, lower, upper):
    """Draw a stochastic bounded area population with exact total."""
    if count <= 0 or not count * lower <= total <= count * upper:
        return None

    samples = np.clip(
        rng.normal(size=count),
        -2.70,
        2.70,
    )

    samples -= samples.mean()

    if count > 1:
        samples /= samples.std() + 1e-12

    continuous = np.clip(
        total / count + spread * samples,
        lower,
        upper,
    )

    areas = np.rint(continuous).astype(np.int32)
    difference = total - int(areas.sum())

    for _ in range(upper - lower + 1):
        if difference == 0:
            break

        if difference > 0:
            eligible = np.flatnonzero(areas < upper)

            if not eligible.size:
                return None

            # Prefer increments that least disturb the sampled sizes.
            cost = (
                areas[eligible]
                + 0.5
                - continuous[eligible]
                + rng.uniform(0.0, 1e-6, eligible.size)
            )

            order = np.argsort(cost, kind="stable")
            chosen = eligible[order[:difference]]

            areas[chosen] += 1
            difference -= chosen.size

        else:
            eligible = np.flatnonzero(areas > lower)

            if not eligible.size:
                return None

            cost = (
                continuous[eligible]
                - areas[eligible]
                + 0.5
                + rng.uniform(0.0, 1e-6, eligible.size)
            )

            order = np.argsort(cost, kind="stable")
            chosen = eligible[order[:-difference]]

            areas[chosen] -= 1
            difference += chosen.size

    if difference != 0:
        return None

    rng.shuffle(areas)

    return areas


def _allocate_fiber_areas(rng, target_area, options):
    """Fix the complete population and allocate exact censored areas."""
    complete_count = min(
        TARGET_COMPLETE,
        int(0.93 * target_area / TARGET_FIBER_AREA_MEAN),
    )

    if complete_count < 2:
        return None

    complete_total = int(
        round(complete_count * TARGET_FIBER_AREA_MEAN)
    )

    complete_areas = _integer_areas(
        rng,
        complete_count,
        complete_total,
        TARGET_FIBER_AREA_SD * options["fiber_size_spread"],
        23,
        36,
    )

    if complete_areas is None:
        return None

    boundary_total = target_area - complete_total

    if boundary_total < MIN_BOUNDARY_AREA:
        return None

    boundary_mean = rng.uniform(16.8, 18.8)

    boundary_count = max(
        1,
        int(round(boundary_total / boundary_mean)),
    )

    boundary_areas = _integer_areas(
        rng,
        boundary_count,
        boundary_total,
        3.0,
        MIN_BOUNDARY_AREA,
        MAX_BOUNDARY_AREA,
    )

    if boundary_areas is None:
        return None

    # Boundary components are more spatially constrained.
    boundary_areas = np.sort(boundary_areas)[::-1]

    return complete_areas, boundary_areas


def _ranked_disk(dy, dx, oy, ox, area, valid=None):
    """Rasterize an approximately circular section at prescribed area."""
    distance = (dy - oy) ** 2 + (dx - ox) ** 2

    if valid is not None:
        if np.count_nonzero(valid) < area:
            return None

        distance = np.where(valid, distance, np.inf)

    order = np.argpartition(
        distance.ravel(), area - 1
    )[:area]

    disk = np.zeros(
        (LOCAL_WIDTH, LOCAL_WIDTH),
        dtype=bool,
    )

    disk.flat[order] = True

    return disk


def _stamp(fiber, blocked, disk, cy, cx):
    """Stamp a disk and exclude subsequent four-neighbor contacts."""
    r = LOCAL_RADIUS

    sl = np.s_[
        cy - r:cy + r + 1,
        cx - r:cx + r + 1
    ]

    fiber[sl] |= disk

    local = blocked[sl]

    local |= disk
    local[1:, :] |= disk[:-1, :]
    local[:-1, :] |= disk[1:, :]
    local[:, 1:] |= disk[:, :-1]
    local[:, :-1] |= disk[:, 1:]


def _boundary_proposal(rng, area, dy, dx):
    side = int(rng.integers(4))
    along = int(rng.integers(5, SIZE - 5))

    nominal_radius = np.sqrt(
        TARGET_FIBER_AREA_MEAN / np.pi
    )

    depth = (
        (area - 0.5 * TARGET_FIBER_AREA_MEAN)
        / (2.0 * nominal_radius)
        - 0.5
        + rng.uniform(-0.25, 0.25)
    )

    tangent = rng.uniform(-0.49, 0.49)

    if side == 0:
        cy, cx = 0, along
        oy, ox = depth, tangent
    elif side == 1:
        cy, cx = SIZE - 1, along
        oy, ox = -depth, tangent
    elif side == 2:
        cy, cx = along, 0
        oy, ox = tangent, depth
    else:
        cy, cx = along, SIZE - 1
        oy, ox = tangent, -depth

    yy = cy + dy
    xx = cx + dx

    valid = (
        (yy >= 0)
        & (yy < SIZE)
        & (xx >= 0)
        & (xx < SIZE)
    )

    edge = (
        (yy == 0)
        | (yy == SIZE - 1)
        | (xx == 0)
        | (xx == SIZE - 1)
    )

    disk = _ranked_disk(
        dy, dx, oy, ox, area, valid
    )

    if disk is None or not np.any(disk & edge):
        return None

    return cy + PAD, cx + PAD, disk


def _density_weights(rng, void, options):
    amplitude, sigma = ORGANIZATION[
        options["fiber_organization"]
    ]

    field = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=sigma,
        mode="reflect",
    )

    field -= field.mean()
    field /= field.std() + 1e-12

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros_like(field)

    density = np.exp(
        amplitude * field
        + options["fiber_void_association"] * near_void
    )

    density[:3, :] = 0.0
    density[-3:, :] = 0.0
    density[:, :3] = 0.0
    density[:, -3:] = 0.0
    density[void] = 0.0

    weights = density.ravel()

    return weights / weights.sum()


def _guided_center(rng, centers, n_centers, settings):
    """Propose a nearby but separated complete-fiber center."""
    _, _, horizontal_bias, lower, upper = settings

    parent = centers[int(rng.integers(n_centers))]
    separation = rng.uniform(lower, upper)

    if rng.random() < horizontal_bias:
        angle = (
            rng.normal(0.0, 0.35)
            + np.pi * int(rng.integers(2))
        )
    else:
        angle = rng.uniform(0.0, 2.0 * np.pi)

    cy = int(round(
        parent[0] + separation * np.sin(angle)
    ))

    cx = int(round(
        parent[1] + separation * np.cos(angle)
    ))

    return cy, cx


def _centroid_is_admissible(
    centers,
    n_centers,
    cy,
    cx,
    minimum_distance,
):
    """Apply finite, nonperiodic centroid exclusion."""
    if n_centers == 0 or minimum_distance <= 0.0:
        return True

    delta_y = centers[:n_centers, 0] - cy
    delta_x = centers[:n_centers, 1] - cx

    squared_distances = (
        delta_y * delta_y
        + delta_x * delta_x
    )

    return bool(
        np.all(squared_distances >= minimum_distance ** 2)
    )


def _effective_exclusion(
    nominal_distance,
    proposal_index,
    remaining_budget,
    placed_count,
    requested_count,
):
    """Relax exclusion only when bounded packing approaches exhaustion.

    Fiber connectivity and exact area constraints are never relaxed.
    """
    if nominal_distance <= 0.0:
        return 0.0

    used_fraction = proposal_index / max(
        1, remaining_budget - 1
    )

    placed_fraction = placed_count / requested_count

    if used_fraction <= 0.65:
        return nominal_distance

    # Keep the intended exclusion whenever packing is progressing
    # sufficiently quickly. Permit limited late-stage relaxation
    # instead of discarding otherwise satisfactory geometries.
    lateness = np.clip(
        (used_fraction - 0.65) / 0.35,
        0.0,
        1.0,
    )

    expected_progress = 0.80 + 0.20 * used_fraction

    deficit = np.clip(
        (expected_progress - placed_fraction) / 0.18,
        0.0,
        1.0,
    )

    relaxation = 0.90 * lateness * (0.35 + 0.65 * deficit)

    return max(6.40, nominal_distance - relaxation)


def _pack_fibers(
    rng,
    void,
    options,
    target_area,
    settings,
):
    allocations = _allocate_fiber_areas(
        rng,
        target_area,
        options,
    )

    if allocations is None:
        return None

    complete_areas, boundary_areas = allocations

    fiber = np.zeros((N, N), dtype=bool)
    blocked = np.zeros_like(fiber)

    padded_void = np.zeros_like(fiber)
    padded_void[
        PAD:PAD + SIZE,
        PAD:PAD + SIZE
    ] = void

    # Retain the successful matrix separation between fibers and voids.
    blocked |= ndi.binary_dilation(
        padded_void,
        iterations=1,
    )

    r = LOCAL_RADIUS
    dy, dx = np.mgrid[-r:r + 1, -r:r + 1]

    proposals_used = 0

    # Boundary-censored sections retain their independently allocated
    # visible areas and are not included in complete-centroid exclusion.
    for area in boundary_areas:
        placed = False

        while proposals_used < min(5000, MAX_PROPOSALS):
            proposals_used += 1

            proposal = _boundary_proposal(
                rng,
                int(area),
                dy,
                dx,
            )

            if proposal is None:
                continue

            cy, cx, disk = proposal

            sl = np.s_[
                cy - r:cy + r + 1,
                cx - r:cx + r + 1
            ]

            if np.any(disk & blocked[sl]):
                continue

            _stamp(fiber, blocked, disk, cy, cx)

            placed = True
            break

        if not placed:
            return None

    weights = _density_weights(rng, void, options)

    remaining_budget = MAX_PROPOSALS - proposals_used

    if remaining_budget <= 0:
        return None

    uniform_proposals = rng.choice(
        SIZE * SIZE,
        size=remaining_budget,
        replace=True,
        p=weights,
    )

    centers = np.empty(
        (len(complete_areas), 2),
        dtype=np.float64,
    )

    n_centers = 0

    nominal_exclusion = settings[0]
    pair_fraction = settings[1]

    for proposal_index in range(remaining_budget):
        if n_centers and rng.random() < pair_fraction:
            cy, cx = _guided_center(
                rng,
                centers,
                n_centers,
                settings,
            )
        else:
            cy, cx = divmod(
                int(uniform_proposals[proposal_index]),
                SIZE,
            )

        if not (
            3 <= cy <= SIZE - 4
            and 3 <= cx <= SIZE - 4
        ):
            continue

        py = cy + PAD
        px = cx + PAD

        if blocked[py, px]:
            continue

        exclusion = _effective_exclusion(
            nominal_exclusion,
            proposal_index,
            remaining_budget,
            n_centers,
            len(complete_areas),
        )

        # Inexpensive preliminary exclusion using the nominal center.
        # A tolerance accommodates subsequent subpixel rasterization.
        if exclusion > 0.0 and not _centroid_is_admissible(
            centers,
            n_centers,
            cy,
            cx,
            max(0.0, exclusion - 0.85),
        ):
            continue

        oy, ox = rng.uniform(-0.49, 0.49, size=2)
        area = int(complete_areas[n_centers])

        disk = _ranked_disk(
            dy, dx, oy, ox, area
        )

        yy = cy + dy
        xx = cx + dx

        interior = (
            (yy > 0)
            & (yy < SIZE - 1)
            & (xx > 0)
            & (xx < SIZE - 1)
        )

        if np.any(disk & ~interior):
            continue

        sl = np.s_[
            py - r:py + r + 1,
            px - r:px + r + 1
        ]

        if np.any(disk & blocked[sl]):
            continue

        # Evaluate the actual rasterized centroid, consistent with
        # the visible nearest-neighbor descriptor.
        centroid_y = cy + float(dy[disk].mean())
        centroid_x = cx + float(dx[disk].mean())

        if not _centroid_is_admissible(
            centers,
            n_centers,
            centroid_y,
            centroid_x,
            exclusion,
        ):
            continue

        _stamp(
            fiber,
            blocked,
            disk,
            py,
            px,
        )

        centers[n_centers] = (
            centroid_y,
            centroid_x,
        )

        n_centers += 1

        if n_centers == len(complete_areas):
            break

    if n_centers != len(complete_areas):
        return None

    fiber = fiber[
        PAD:PAD + SIZE,
        PAD:PAD + SIZE
    ].copy()

    if int(fiber.sum()) != target_area:
        return None

    if np.any(fiber & void):
        return None

    if not _phase_is_admissible(fiber, 128, 0.03):
        return None

    return fiber


def _measure(fiber, void):
    labels, count, areas, complete = (
        _component_information(fiber)
    )

    complete_ids = np.flatnonzero(complete)
    complete_areas = areas[complete_ids]

    if complete_ids.size < 2:
        return None

    diameters = 2.0 * np.sqrt(
        complete_areas / np.pi
    )

    yy, xx = np.nonzero(fiber)
    region_ids = labels[yy, xx]

    sum_y = np.bincount(
        region_ids,
        weights=yy,
        minlength=count + 1,
    )

    sum_x = np.bincount(
        region_ids,
        weights=xx,
        minlength=count + 1,
    )

    centroids = np.column_stack(
        (
            sum_y[complete_ids] / complete_areas,
            sum_x[complete_ids] / complete_areas,
        )
    )

    distances, _ = cKDTree(centroids).query(
        centroids,
        k=2,
    )

    nn_mean = float(distances[:, 1].mean())

    lag = 8

    s2_x = np.mean(
        fiber[:, :-lag] & fiber[:, lag:]
    )

    s2_y = np.mean(
        fiber[:-lag, :] & fiber[lag:, :]
    )

    _, void_count, void_areas, void_complete = (
        _component_information(void)
    )

    complete_void_areas = void_areas[void_complete]

    if complete_void_areas.size:
        void_diameter = float(
            np.mean(
                2.0 * np.sqrt(
                    complete_void_areas / np.pi
                )
            )
        )
    else:
        void_diameter = None

    return {
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
        "fiber.centroid_nn_mean_px": nn_mean,
        "fiber.complete": int(complete_ids.size),
        "fiber.diameter_mean_px": float(diameters.mean()),
        "fiber.diameter_sd_px": float(diameters.std()),
        "void.count4": int(void_count),
        "void.diameter_mean_px": void_diameter,
    }


def _score(metrics):
    """Original equally weighted absolute normalized descriptor loss."""
    if metrics is None:
        return np.inf

    errors = []

    for name, target in TARGETS.items():
        if target is None:
            continue

        measured = metrics.get(name)

        if measured is None or not np.isfinite(measured):
            return np.inf

        errors.append(
            abs(measured - target) / SCALES[name]
        )

    return float(np.mean(errors))


def _adapt_settings(rng, settings, metrics):
    """Tune centroid exclusion and directional pair organization."""
    exclusion, pair_fraction, horizontal_bias, lower, upper = (
        settings
    )

    nn_error = (
        TARGETS["fiber.centroid_nn_mean_px"]
        - metrics["fiber.centroid_nn_mean_px"]
    )

    anisotropy_error = (
        TARGETS["fiber.S2_x_minus_y_8"]
        - metrics["fiber.S2_x_minus_y_8"]
    )

    exclusion = np.clip(
        exclusion
        + 1.20 * nn_error
        + rng.normal(0.0, 0.075),
        6.85,
        7.95,
    )

    # Positive NN error calls for weaker close-pair organization
    # and slightly larger characteristic guide distances.
    pair_fraction = np.clip(
        pair_fraction
        - 0.20 * nn_error
        + rng.normal(0.0, 0.035),
        0.03,
        0.35,
    )

    lower = np.clip(
        lower
        + 0.55 * nn_error
        + rng.normal(0.0, 0.05),
        max(7.70, exclusion + 0.15),
        8.80,
    )

    upper = np.clip(
        upper
        + 0.65 * nn_error
        + rng.normal(0.0, 0.08),
        lower + 0.80,
        10.80,
    )

    horizontal_bias = np.clip(
        horizontal_bias
        + 14.0 * anisotropy_error
        + rng.normal(0.0, 0.025),
        0.0,
        0.40,
    )

    return (
        float(exclusion),
        float(pair_fraction),
        float(horizontal_bias),
        float(lower),
        float(upper),
    )


def generate_microstructure(seed, parameters):
    counts, options = _validate_parameters(parameters)

    rng = np.random.default_rng(seed)

    target_area = counts["1"]
    target_void = counts["2"]

    void = _select_void_field(
        rng,
        target_void,
        options,
    )

    best = None
    best_metrics = None
    best_settings = None
    best_score = np.inf

    for candidate_index in range(MAX_CANDIDATES):

        # Interleave predetermined exploration with adaptation based
        # solely on the current realization's internal descriptors.
        if (
            candidate_index >= 4
            and candidate_index in (4, 6, 8, 10)
            and best_metrics is not None
        ):
            settings = _adapt_settings(
                rng,
                best_settings,
                best_metrics,
            )
        else:
            settings = PACKING_SETTINGS[candidate_index]

        fiber = _pack_fibers(
            rng,
            void,
            options,
            target_area,
            settings,
        )

        if fiber is None:
            continue

        metrics = _measure(fiber, void)
        score = _score(metrics)

        if not np.isfinite(score):
            continue

        if score < best_score:
            best = fiber
            best_metrics = metrics
            best_settings = settings
            best_score = score

        # Require particularly close agreement in the dominant
        # remaining descriptor before early termination.
        if candidate_index >= 2:
            nn_error = abs(
                best_metrics["fiber.centroid_nn_mean_px"]
                - TARGETS["fiber.centroid_nn_mean_px"]
            )

            anisotropy_error = abs(
                best_metrics["fiber.S2_x_minus_y_8"]
                - TARGETS["fiber.S2_x_minus_y_8"]
            )

            if (
                best_score <= 0.006
                and nn_error <= 0.055
                and anisotropy_error <= 0.00055
            ):
                break

    if best is None:
        raise RuntimeError(
            "F1_BOUNDED_PACKING_EXHAUSTED"
        )

    result = best.astype(np.uint8)
    result[void] = 2

    observed = np.bincount(
        result.ravel(),
        minlength=3,
    )

    expected = np.array(
        [
            counts["0"],
            counts["1"],
            counts["2"],
        ],
        dtype=np.int64,
    )

    if (
        result.shape != (SIZE, SIZE)
        or result.dtype != np.uint8
        or not np.array_equal(observed, expected)
    ):
        raise RuntimeError(
            "F1_EXACT_COMPOSITION_CHECK_FAILED"
        )

    if not _solid_is_admissible(result == 2):
        raise RuntimeError(
            "F1_SOLID_CONNECTIVITY_CHECK_FAILED"
        )

    if not _phase_is_admissible(result == 1, 128, 0.03):
        raise RuntimeError(
            "F1_FIBER_TOPOLOGY_CHECK_FAILED"
        )

    if not _phase_is_admissible(result == 2, 80, 0.03):
        raise RuntimeError(
            "F1_VOID_TOPOLOGY_CHECK_FAILED"
        )

    return result
