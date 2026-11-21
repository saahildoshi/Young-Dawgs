import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage.measure import regionprops

SIZE = 256
TARGET_REINFORCEMENT = 20731
TARGET_MATRIX = 44805
MAX_CANDIDATES = 8

GRID_COUNT = 9
INTERIOR_AREA_BUDGET = 13600
BOUNDARY_AREA_BUDGET = TARGET_REINFORCEMENT - INTERIOR_AREA_BUDGET

TERRITORY_CLEARANCE = 6.8
MAX_TERRITORY_OCCUPANCY = 0.90

# Mechanical-informed geometric revision:
# Preferential reinforcement orientation along the vertical loading axis.
# Axial angles are sampled modulo pi, not as directional 2-pi angles.
# The concentration is deliberately moderate rather than strongly aligned.
ORIENTATION_MEAN = np.pi / 2.0
ORIENTATION_KAPPA = 1.0

# Preserve the initial inclusion size and shape distribution.
ASPECT_MEDIAN = 1.48
ASPECT_LOG_SIGMA = 0.27

MORPHOLOGY_BOUNDS = {
    "all_observed.area_fraction_aspect_gt3": (0.0, 0.27),
    "all_observed.area_fraction_aspect_gt4": (0.0, 0.16),
    "all_observed.area_weighted_aspect": (1.0, 2.59),
    "all_observed.area_weighted_aspect_p95": (1.0, 6.13),
    "all_observed.axial_order": (0.0, 0.59),
    "all_observed.defined_aspect_area_fraction": (0.995, 1.0),
    "gap_dilation.2.largest_fraction": (0.0, 0.59),
    "limited_gap_run_x": (0.0, 0.60),
    "limited_gap_run_y": (0.0, 0.56),
    "long_range_abs_S2_difference": (0.0, 0.04),
    "nearest_neighbor_cv": (0.10, 0.69),
    "strips.1.column_max": (0.0, 0.79),
    "strips.1.column_std": (0.0, 0.18),
    "strips.1.row_max": (0.0, 0.78),
    "strips.1.row_std": (0.0, 0.20),
    "strips.8.column_max": (0.0, 0.74),
    "strips.8.column_std": (0.0, 0.17),
    "strips.8.row_max": (0.0, 0.75),
    "strips.8.row_std": (0.0, 0.19),
    "strips.16.column_max": (0.0, 0.71),
    "strips.16.column_std": (0.0, 0.16),
    "strips.16.row_max": (0.0, 0.69),
    "strips.16.row_std": (0.0, 0.17),
    "strips.32.column_max": (0.0, 0.64),
    "strips.32.column_std": (0.0, 0.14),
    "strips.32.row_max": (0.0, 0.63),
    "strips.32.row_std": (0.0, 0.16),
}


def _make_centers(rng):
    """Generate dispersed, jittered centers without periodic boundaries."""
    base = np.array(
        [8.0, 38.0, 68.0, 98.0, 128.0, 158.0, 188.0, 218.0, 247.0],
        dtype=float,
    )

    centers = np.zeros((GRID_COUNT * GRID_COUNT, 2), dtype=float)

    for row in range(GRID_COUNT):
        for col in range(GRID_COUNT):
            i = row * GRID_COUNT + col

            centers[i, 0] = base[row] + rng.normal(0.0, 7.2)
            centers[i, 1] = base[col] + rng.normal(0.0, 7.2)

            if row == 0:
                centers[i, 0] = 8.0 + rng.normal(0.0, 0.8)
            elif row == GRID_COUNT - 1:
                centers[i, 0] = 247.0 + rng.normal(0.0, 0.8)

            if col == 0:
                centers[i, 1] = 8.0 + rng.normal(0.0, 0.8)
            elif col == GRID_COUNT - 1:
                centers[i, 1] = 247.0 + rng.normal(0.0, 0.8)

    for _ in range(7):
        pairs = list(cKDTree(centers).query_pairs(23.0))

        if not pairs:
            break

        displacement = np.zeros_like(centers)

        for i, j in pairs:
            direction = centers[i] - centers[j]
            distance = float(np.linalg.norm(direction))

            if distance < 1e-9:
                direction = rng.normal(size=2)
                distance = float(np.linalg.norm(direction))

            push = 0.55 * (23.0 - distance) * direction / distance
            displacement[i] += push
            displacement[j] -= push

        centers += displacement

        for row in range(GRID_COUNT):
            for col in range(GRID_COUNT):
                i = row * GRID_COUNT + col

                if row == 0:
                    centers[i, 0] = np.clip(centers[i, 0], 6.5, 9.5)
                elif row == GRID_COUNT - 1:
                    centers[i, 0] = np.clip(centers[i, 0], 245.5, 248.5)
                else:
                    centers[i, 0] = np.clip(centers[i, 0], 22.0, 233.0)

                if col == 0:
                    centers[i, 1] = np.clip(centers[i, 1], 6.5, 9.5)
                elif col == GRID_COUNT - 1:
                    centers[i, 1] = np.clip(centers[i, 1], 245.5, 248.5)
                else:
                    centers[i, 1] = np.clip(centers[i, 1], 22.0, 233.0)

    return centers


def _make_territories(centers):
    """
    Construct finite Voronoi-like territories.

    The nearest/second-nearest distance margin leaves a finite separation
    between independently generated reinforcement regions.
    """
    yy, xx = np.indices((SIZE, SIZE))
    pixels = np.column_stack((yy.ravel(), xx.ravel()))

    distances, indices = cKDTree(centers).query(pixels, k=2)

    safe = distances[:, 1] - distances[:, 0] >= TERRITORY_CLEARANCE

    territories = np.full(SIZE * SIZE, -1, dtype=np.int16)
    territories[safe] = indices[safe, 0].astype(np.int16)
    territories = territories.reshape(SIZE, SIZE)

    counts = np.bincount(
        territories[territories >= 0],
        minlength=len(centers),
    )

    return territories, counts


def _allocate_area(weights, capacities, total, minimum):
    """Bounded integer allocation with no residual area correction."""
    weights = np.asarray(weights, dtype=float)
    capacities = np.asarray(capacities, dtype=np.int64)

    if (
        len(weights) == 0
        or np.any(capacities < minimum)
        or np.any(weights <= 0)
    ):
        raise RuntimeError("Infeasible particle area allocation")

    quotas = np.full(len(weights), minimum, dtype=np.int64)
    remaining = int(total - quotas.sum())

    if remaining < 0 or int(capacities.sum()) < total:
        raise RuntimeError("Insufficient territory capacity")

    while remaining > 0:
        available = capacities - quotas
        active = available > 0

        if not np.any(active):
            raise RuntimeError("Area allocation exhausted")

        active_weights = weights * active
        shares = remaining * active_weights / active_weights.sum()

        increments = np.minimum(
            available,
            np.floor(shares).astype(np.int64),
        )

        assigned = int(increments.sum())

        if assigned:
            quotas += increments
            remaining -= assigned
            continue

        order = np.argsort(
            -(shares - np.floor(shares)),
            kind="stable",
        )

        for i in order:
            if remaining == 0:
                break

            if available[i] > 0:
                quotas[i] += 1
                remaining -= 1

    if int(quotas.sum()) != total:
        raise RuntimeError("Integer allocation mismatch")

    return quotas


def _make_quotas(rng, territories, counts):
    """Preserve the initial complete and boundary region populations."""
    indices = np.arange(GRID_COUNT * GRID_COUNT)

    rows = indices // GRID_COUNT
    cols = indices % GRID_COUNT

    interior = (
        (rows > 0)
        & (rows < GRID_COUNT - 1)
        & (cols > 0)
        & (cols < GRID_COUNT - 1)
    )

    corners = (
        ((rows == 0) | (rows == GRID_COUNT - 1))
        & ((cols == 0) | (cols == GRID_COUNT - 1))
    )

    boundary = ~interior
    side = boundary & ~corners

    capacities = np.floor(
        MAX_TERRITORY_OCCUPANCY * counts
    ).astype(np.int64)

    weights = np.empty(len(indices), dtype=float)

    weights[interior] = (
        277.0
        * rng.lognormal(0.0, 0.22, int(interior.sum()))
    )

    weights[side] = (
        240.0
        * rng.lognormal(0.0, 0.19, int(side.sum()))
    )

    weights[corners] = (
        165.0
        * rng.lognormal(0.0, 0.17, int(corners.sum()))
    )

    quotas = np.zeros(len(indices), dtype=np.int64)

    quotas[interior] = _allocate_area(
        weights[interior],
        capacities[interior],
        INTERIOR_AREA_BUDGET,
        110,
    )

    quotas[boundary] = _allocate_area(
        weights[boundary],
        capacities[boundary],
        BOUNDARY_AREA_BUDGET,
        55,
    )

    if int(quotas.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Reinforcement composition mismatch")

    return quotas


def _heap_push(heap, item):
    heap.append(item)
    i = len(heap) - 1

    while i:
        parent = (i - 1) // 2

        if heap[parent] <= item:
            break

        heap[i] = heap[parent]
        i = parent

    heap[i] = item


def _heap_pop(heap):
    result = heap[0]
    last = heap.pop()

    if not heap:
        return result

    n = len(heap)
    i = 0

    while True:
        left = 2 * i + 1

        if left >= n:
            break

        right = left + 1
        child = left

        if right < n and heap[right] < heap[left]:
            child = right

        if last <= heap[child]:
            break

        heap[i] = heap[child]
        i = child

    heap[i] = last

    return result


def _sample_axial_orientation(rng):
    """
    Sample an axial von Mises orientation.

    Sampling the doubled angle gives a genuinely axial distribution:
    theta and theta + pi describe the same inclusion orientation.

    The preferred axis is vertical, parallel to the prescribed
    macroscopic compression direction.
    """
    doubled_angle = rng.vonmises(
        2.0 * ORIENTATION_MEAN,
        ORIENTATION_KAPPA,
    )

    return float((0.5 * doubled_angle) % np.pi)


def _growth_score(rng, center, y0, y1, x0, x1):
    """
    Construct a stochastic, irregular inclusion growth potential.

    The original size and angular-irregularity distributions are retained.
    The single registered geometric revision is the moderate vertical
    axial orientation preference.
    """
    yy, xx = np.mgrid[y0:y1, x0:x1]

    dx = xx - center[1]
    dy = yy - center[0]

    angle = _sample_axial_orientation(rng)

    ca = np.cos(angle)
    sa = np.sin(angle)

    u = ca * dx + sa * dy
    v = -sa * dx + ca * dy

    aspect = np.clip(
        rng.lognormal(
            np.log(ASPECT_MEDIAN),
            ASPECT_LOG_SIGMA,
        ),
        1.04,
        2.55,
    )

    radius = np.sqrt(
        u * u / aspect + v * v * aspect
    )

    theta = np.arctan2(
        v * np.sqrt(aspect),
        u / np.sqrt(aspect),
    )

    p3, p5, p7 = rng.uniform(0.0, 2.0 * np.pi, 3)

    a3 = rng.uniform(0.075, 0.155)
    a5 = rng.uniform(0.035, 0.090)
    a7 = rng.uniform(0.015, 0.050)

    modulation = (
        1.0
        + a3 * np.sin(3.0 * theta + p3)
        + a5 * np.cos(5.0 * theta + p5)
        + a7 * np.sin(7.0 * theta + p7)
    )

    smooth_noise = ndi.gaussian_filter(
        rng.standard_normal(radius.shape),
        sigma=rng.uniform(1.1, 1.8),
        mode="reflect",
    )

    smooth_noise /= max(
        float(smooth_noise.std()),
        1e-8,
    )

    fine_noise = rng.standard_normal(radius.shape)

    return (
        radius / modulation
        + rng.uniform(0.28, 0.52) * smooth_noise
        + 0.045 * fine_noise
    )


def _growth_anchor(index, centers, rng):
    """Place boundary-region growth anchors on actual specimen edges."""
    row = index // GRID_COUNT
    col = index % GRID_COUNT

    cy, cx = centers[index]

    y = int(np.clip(np.rint(cy), 0, SIZE - 1))
    x = int(np.clip(np.rint(cx), 0, SIZE - 1))

    if row == 0 and col == 0:
        if rng.random() < 0.5:
            y = 0
        else:
            x = 0

    elif row == 0 and col == GRID_COUNT - 1:
        if rng.random() < 0.5:
            y = 0
        else:
            x = SIZE - 1

    elif row == GRID_COUNT - 1 and col == 0:
        if rng.random() < 0.5:
            y = SIZE - 1
        else:
            x = 0

    elif row == GRID_COUNT - 1 and col == GRID_COUNT - 1:
        if rng.random() < 0.5:
            y = SIZE - 1
        else:
            x = SIZE - 1

    elif row == 0:
        y = 0

    elif row == GRID_COUNT - 1:
        y = SIZE - 1

    elif col == 0:
        x = 0

    elif col == GRID_COUNT - 1:
        x = SIZE - 1

    return y, x


def _grow_region(rng, territories, index, center, anchor, quota):
    """
    Grow one connected inclusion to its exact allocated pixel area.

    Growth is restricted to its own territory. No post-growth count
    correction or mechanical-outcome-dependent modification is used.
    """
    yy, xx = np.where(territories == index)

    if len(yy) < quota:
        raise RuntimeError("Region quota exceeds territory")

    y0 = int(yy.min())
    y1 = int(yy.max()) + 1
    x0 = int(xx.min())
    x1 = int(xx.max()) + 1

    allowed = territories[y0:y1, x0:x1] == index

    score = _growth_score(
        rng,
        center,
        y0,
        y1,
        x0,
        x1,
    )

    sy = anchor[0] - y0
    sx = anchor[1] - x0

    if (
        sy < 0
        or sx < 0
        or sy >= allowed.shape[0]
        or sx >= allowed.shape[1]
        or not allowed[sy, sx]
    ):
        raise RuntimeError("Region anchor outside safe territory")

    selected = np.zeros_like(allowed, dtype=bool)
    queued = np.zeros_like(allowed, dtype=bool)

    heap = []
    _heap_push(heap, (float(score[sy, sx]), sy, sx))
    queued[sy, sx] = True

    height, width = allowed.shape

    for _ in range(int(quota)):
        if not heap:
            raise RuntimeError("Connected growth territory exhausted")

        _, y, x = _heap_pop(heap)
        selected[y, x] = True

        if y > 0 and allowed[y - 1, x] and not queued[y - 1, x]:
            queued[y - 1, x] = True
            _heap_push(
                heap,
                (float(score[y - 1, x]), y - 1, x),
            )

        if y + 1 < height and allowed[y + 1, x] and not queued[y + 1, x]:
            queued[y + 1, x] = True
            _heap_push(
                heap,
                (float(score[y + 1, x]), y + 1, x),
            )

        if x > 0 and allowed[y, x - 1] and not queued[y, x - 1]:
            queued[y, x - 1] = True
            _heap_push(
                heap,
                (float(score[y, x - 1]), y, x - 1),
            )

        if x + 1 < width and allowed[y, x + 1] and not queued[y, x + 1]:
            queued[y, x + 1] = True
            _heap_push(
                heap,
                (float(score[y, x + 1]), y, x + 1),
            )

    if int(selected.sum()) != quota:
        raise RuntimeError("Connected growth area mismatch")

    return y0, y1, x0, x1, selected


def _generate_candidate(rng):
    centers = _make_centers(rng)

    territories, counts = _make_territories(centers)

    quotas = _make_quotas(
        rng,
        territories,
        counts,
    )

    reinforcement = np.zeros((SIZE, SIZE), dtype=bool)

    for index in rng.permutation(len(centers)):
        index = int(index)

        anchor = _growth_anchor(
            index,
            centers,
            rng,
        )

        y0, y1, x0, x1, region = _grow_region(
            rng,
            territories,
            index,
            centers[index],
            anchor,
            int(quotas[index]),
        )

        destination = reinforcement[y0:y1, x0:x1]

        if np.any(destination & region):
            raise RuntimeError("Overlapping reinforcement regions")

        destination |= region

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Exact reinforcement count not achieved")

    return np.where(reinforcement, 5, 1).astype(np.uint8)


def _topology(mask, connectivity):
    structure = ndi.generate_binary_structure(2, connectivity)

    labels, count = ndi.label(
        mask,
        structure=structure,
    )

    sizes = np.bincount(labels.ravel())[1:]
    total = int(mask.sum())

    if total == 0:
        return {
            "count": 0,
            "largest_fraction": 0.0,
            "singleton_fraction": 0.0,
            "spans_x": False,
            "spans_y": False,
        }

    def spans(a, b):
        shared = np.intersect1d(
            np.unique(a),
            np.unique(b),
        )
        return bool(np.any(shared != 0))

    return {
        "count": int(count),
        "largest_fraction": float(sizes.max() / total),
        "singleton_fraction": float(sizes[sizes == 1].sum() / total),
        "spans_x": spans(labels[:, 0], labels[:, -1]),
        "spans_y": spans(labels[0, :], labels[-1, :]),
    }


def _weighted_quantile(values, weights, q):
    order = np.argsort(values, kind="stable")

    sorted_values = values[order]
    sorted_weights = weights[order]

    cutoff = q * sorted_weights.sum()

    index = np.searchsorted(
        np.cumsum(sorted_weights),
        cutoff,
        side="left",
    )

    return float(
        sorted_values[min(index, len(sorted_values) - 1)]
    )


def _shape_statistics(regions):
    """
    Compute all-observed region shape and axial-orientation descriptors.

    Image coordinates are transformed to x-right/y-up. Orientation weights
    are area multiplied by eigenvalue anisotropy, excluding anisotropy <0.05.
    """
    areas = []
    aspects = []
    angles = []
    anisotropies = []

    total = sum(float(r.area) for r in regions)

    for region in regions:
        coordinates = region.coords[:, [1, 0]].astype(float)

        coordinates[:, 1] *= -1.0
        coordinates -= coordinates.mean(axis=0)

        covariance = (
            coordinates.T @ coordinates
        ) / len(coordinates)

        eigenvalues, eigenvectors = np.linalg.eigh(covariance)

        if eigenvalues[0] <= 1e-12:
            continue

        aspect = float(
            np.sqrt(eigenvalues[1] / eigenvalues[0])
        )

        anisotropy = float(
            (eigenvalues[1] - eigenvalues[0])
            / max(eigenvalues.sum(), 1e-12)
        )

        direction = eigenvectors[:, 1]

        orientation = float(
            np.arctan2(direction[1], direction[0]) % np.pi
        )

        areas.append(float(region.area))
        aspects.append(aspect)
        angles.append(orientation)
        anisotropies.append(anisotropy)

    if not areas or total <= 0:
        return None

    areas = np.asarray(areas)
    aspects = np.asarray(aspects)
    angles = np.asarray(angles)
    anisotropies = np.asarray(anisotropies)

    orientation_weights = (
        areas
        * anisotropies
        * (anisotropies >= 0.05)
    )

    if orientation_weights.sum() <= 1e-12:
        axial_order = None
    else:
        resultant = np.sum(
            orientation_weights * np.exp(2j * angles)
        ) / orientation_weights.sum()

        axial_order = float(abs(resultant))

    return {
        "area_fraction_aspect_gt3": float(
            areas[aspects > 3.0].sum() / total
        ),
        "area_fraction_aspect_gt4": float(
            areas[aspects > 4.0].sum() / total
        ),
        "area_weighted_aspect": float(
            np.average(aspects, weights=areas)
        ),
        "area_weighted_aspect_p95": _weighted_quantile(
            aspects,
            areas,
            0.95,
        ),
        "defined_aspect_area_fraction": float(
            areas.sum() / total
        ),
        "axial_order": axial_order,
    }


def _limited_gap_run(line, maxgap=2):
    """Measure occupied spans bridged by at most maxgap zeros."""
    occupied = np.flatnonzero(line)

    if occupied.size == 0:
        return 0

    splits = np.r_[
        0,
        np.flatnonzero(np.diff(occupied) > maxgap + 1) + 1,
        len(occupied),
    ]

    return max(
        int(occupied[b - 1] - occupied[a] + 1)
        for a, b in zip(splits[:-1], splits[1:])
    )


def _structural_ok(array):
    """
    Apply the unchanged structural acceptance envelope.

    Mechanical properties are not estimated here. Diagnostic dilation
    is used exclusively for topology screening and never modifies the
    returned mechanical specimen.
    """
    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if not np.all((array == 1) | (array == 5)):
        return False

    reinforcement = array == 5

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        return False

    if int((array == 1).sum()) != TARGET_MATRIX:
        return False

    matrix = ~reinforcement
    matrix_topology = _topology(matrix, 1)

    if (
        matrix_topology["largest_fraction"] < 0.95
        or not matrix_topology["spans_x"]
        or not matrix_topology["spans_y"]
    ):
        return False

    for connectivity in (1, 2):
        result = _topology(reinforcement, connectivity)

        if (
            result["spans_x"]
            or result["spans_y"]
            or result["largest_fraction"] > 0.15
        ):
            return False

        if (
            connectivity == 1
            and result["singleton_fraction"] > 0.001
        ):
            return False

    labels, count = ndi.label(reinforcement)

    if not 50 <= count <= 125:
        return False

    regions = regionprops(labels)

    edge_labels = set(
        np.unique(
            np.r_[
                labels[0, :],
                labels[-1, :],
                labels[:, 0],
                labels[:, -1],
            ]
        )
    ) - {0}

    complete = [
        region
        for region in regions
        if region.label not in edge_labels
    ]

    if not 40 <= len(complete) <= 75:
        return False

    if not 5 <= len(edge_labels) <= 50:
        return False

    complete_diameters = np.asarray(
        [r.equivalent_diameter_area for r in complete],
        dtype=float,
    )

    if not 12.0 <= float(complete_diameters.mean()) <= 20.0:
        return False

    complete_aspects = np.asarray(
        [
            r.axis_major_length / r.axis_minor_length
            for r in complete
            if r.axis_minor_length > 0
        ]
    )

    if (
        complete_aspects.size == 0
        or not 1.2 <= float(complete_aspects.mean()) <= 3.0
    ):
        return False

    # Retain complete-region and all-observed shape statistics separately.
    complete_shape_statistics = _shape_statistics(complete)
    all_shape_statistics = _shape_statistics(regions)

    if (
        complete_shape_statistics is None
        or all_shape_statistics is None
    ):
        return False

    values = {
        "all_observed." + key: value
        for key, value in all_shape_statistics.items()
    }

    centers = np.asarray(
        [region.centroid for region in complete],
        dtype=float,
    )

    distances, _ = cKDTree(centers).query(centers, k=2)

    nearest = distances[:, 1]

    if nearest.mean() <= 0:
        return False

    values["nearest_neighbor_cv"] = float(
        nearest.std() / nearest.mean()
    )

    # Finite-support two-point correlation; no periodic wrapping.
    correlations = []

    for lag in (16, 32, 64):
        sx = float(
            np.mean(
                reinforcement[:, :-lag]
                & reinforcement[:, lag:]
            )
        )

        sy = float(
            np.mean(
                reinforcement[:-lag, :]
                & reinforcement[lag:, :]
            )
        )

        correlations.append(abs(sy - sx))

    values["long_range_abs_S2_difference"] = float(
        np.mean(correlations)
    )

    # Finite strip windows.
    column_fraction = reinforcement.mean(axis=0)
    row_fraction = reinforcement.mean(axis=1)

    for width in (1, 8, 16, 32):
        kernel = np.ones(width, dtype=float) / width

        columns = np.convolve(
            column_fraction,
            kernel,
            mode="valid",
        )

        rows = np.convolve(
            row_fraction,
            kernel,
            mode="valid",
        )

        prefix = "strips." + str(width) + "."

        values[prefix + "column_max"] = float(columns.max())
        values[prefix + "column_std"] = float(columns.std())
        values[prefix + "row_max"] = float(rows.max())
        values[prefix + "row_std"] = float(rows.std())

    # Two-pixel disk dilation is diagnostic only.
    yy, xx = np.mgrid[-2:3, -2:3]
    disk = xx * xx + yy * yy <= 4

    dilated = ndi.binary_dilation(
        reinforcement,
        structure=disk,
        border_value=0,
    )

    dilated_topology = _topology(dilated, 2)

    values["gap_dilation.2.largest_fraction"] = (
        dilated_topology["largest_fraction"]
    )

    if (
        dilated_topology["spans_x"]
        or dilated_topology["spans_y"]
    ):
        return False

    values["limited_gap_run_x"] = (
        max(
            _limited_gap_run(line)
            for line in reinforcement
        )
        / SIZE
    )

    values["limited_gap_run_y"] = (
        max(
            _limited_gap_run(line)
            for line in reinforcement.T
        )
        / SIZE
    )

    for key, (lower, upper) in MORPHOLOGY_BOUNDS.items():
        value = values.get(key)

        if value is None or not np.isfinite(value):
            return False

        if not lower <= value <= upper:
            return False

    return True


def generate_microstructure(seed, parameters={}):
    """
    Generate one revised stochastic P3 microstructure.

    Labels:
        1: matrix-like solid, exactly 44,805 pixels.
        5: provisional reinforcement-like solid, exactly 20,731 pixels.

    The revision introduces a moderate vertical axial orientation
    preference for reinforcement regions, motivated by the prescribed
    vertical compression loading direction.

    The initial inclusion-area distribution, dispersed placement,
    boundary populations, irregular growth mechanism, and exact
    composition are retained.

    The orientation adjustment is a geometry hypothesis, not a
    calibrated prediction of the 1,640 MPa apparent modulus. No
    mechanical solver, cached mechanical response, or modulus-based
    candidate selection is used.

    Candidate construction is bounded to eight attempts. Each attempt
    uses an independent local RNG stream derived from the input seed.
    """
    if parameters is None:
        parameters = {}

    if not isinstance(parameters, dict):
        raise TypeError("parameters must be a dictionary")

    if parameters:
        raise ValueError("No nondefault generator parameters are defined")

    master_rng = np.random.default_rng(seed)

    for _ in range(MAX_CANDIDATES):
        candidate_seed = int(
            master_rng.integers(0, 2**63)
        )

        rng = np.random.default_rng(candidate_seed)

        try:
            candidate = _generate_candidate(rng)
        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "No structurally feasible revised P3 microstructure "
        "within eight registered geometry candidates"
    )