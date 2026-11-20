
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.distance import cdist
from skimage.measure import regionprops

SIZE = 256
REINFORCEMENT_PIXELS = 20731
MATRIX_PIXELS = 44805
MAX_CANDIDATES = 8

N_INTERIOR = 62
N_EDGE_PER_SIDE = 6
MIN_CENTER_SPACING = 21.5
VORONOI_CLEARANCE = 6.1

LAGS = (8, 16, 32, 64)
WIDTHS = (1, 8, 16, 32)

MORPHOLOGY_BOUNDS = {
    "all_observed.area_fraction_aspect_gt3": (0, 0.27),
    "all_observed.area_fraction_aspect_gt4": (0, 0.16),
    "all_observed.area_weighted_aspect": (1, 2.59),
    "all_observed.area_weighted_aspect_p95": (1, 6.13),
    "all_observed.axial_order": (0, 0.59),
    "all_observed.defined_aspect_area_fraction": (0.995, 1),
    "gap_dilation.2.largest_fraction": (0, 0.59),
    "limited_gap_run_x": (0, 0.6),
    "limited_gap_run_y": (0, 0.56),
    "long_range_abs_S2_difference": (0, 0.04),
    "nearest_neighbor_cv": (0.1, 0.69),
    "strips.1.column_max": (0, 0.79),
    "strips.1.column_std": (0, 0.18),
    "strips.1.row_max": (0, 0.78),
    "strips.1.row_std": (0, 0.2),
    "strips.8.column_max": (0, 0.74),
    "strips.8.column_std": (0, 0.17),
    "strips.8.row_max": (0, 0.75),
    "strips.8.row_std": (0, 0.19),
    "strips.16.column_max": (0, 0.71),
    "strips.16.column_std": (0, 0.16),
    "strips.16.row_max": (0, 0.69),
    "strips.16.row_std": (0, 0.17),
    "strips.32.column_max": (0, 0.64),
    "strips.32.column_std": (0, 0.14),
    "strips.32.row_max": (0, 0.63),
    "strips.32.row_std": (0, 0.16),
}


def _sample_centers(rng):
    """
    Stochastic inhibited point process with explicitly sampled edge
    intersections. No regular interior lattice or prescribed channels.

    Coordinates are in image row-column order.
    """
    centers = []
    boundary_flags = []

    for side in range(4):
        base = (
            np.arange(N_EDGE_PER_SIDE) + 0.5
        ) * SIZE / N_EDGE_PER_SIDE

        offsets = rng.uniform(-6.0, 6.0, N_EDGE_PER_SIDE)
        positions = np.clip(base + offsets, 12.0, SIZE - 13.0)

        for position in positions:
            if side == 0:
                point = (0.0, float(position))
            elif side == 1:
                point = (255.0, float(position))
            elif side == 2:
                point = (float(position), 0.0)
            else:
                point = (float(position), 255.0)

            centers.append(point)
            boundary_flags.append(True)

    spacing2 = MIN_CENTER_SPACING ** 2
    accepted = 0

    # Bounded point proposals, not additional geometry candidates.
    for _ in range(20000):
        if accepted == N_INTERIOR:
            break

        point = rng.uniform(9.0, 247.0, size=2)

        existing = np.asarray(centers)
        distances2 = np.sum((existing - point) ** 2, axis=1)

        if distances2.min() < spacing2:
            continue

        centers.append((float(point[0]), float(point[1])))
        boundary_flags.append(False)
        accepted += 1

    if accepted != N_INTERIOR:
        raise RuntimeError("Inhibited center sampling exhausted")

    centers = np.asarray(centers, dtype=float)
    boundary_flags = np.asarray(boundary_flags, dtype=bool)

    order = rng.permutation(len(centers))
    return centers[order], boundary_flags[order]


def _territories(centers):
    """
    Finite nearest-center territories with a conservative clearance.

    The difference between the two smallest Euclidean distances
    defines the clearance zone. It is not a grid of straight lanes
    or a periodically repeated tessellation.

    The clearance ensures that separately constructed particles
    cannot accidentally join under the two-pixel diagnostic dilation.
    """
    yy, xx = np.indices((SIZE, SIZE), dtype=float)

    closest = np.full((SIZE, SIZE), np.inf)
    second = np.full((SIZE, SIZE), np.inf)
    owner = np.full((SIZE, SIZE), -1, dtype=np.int16)

    for i, (cy, cx) in enumerate(centers):
        d = np.hypot(yy - cy, xx - cx)

        closer = d < closest

        second = np.where(
            closer,
            closest,
            np.minimum(second, d),
        )

        owner = np.where(closer, i, owner)
        closest = np.minimum(closest, d)

    clearance = second - closest
    eligible = clearance >= VORONOI_CLEARANCE

    return owner, eligible


def _allocate_areas(rng, centers, edge_flags, owner, eligible):
    """
    Allocate exactly the required reinforcement count before
    rasterizing individual particles.

    Boundary-truncated inclusions receive smaller observed areas.
    Capacity constraints prevent incompatible allocations in
    crowded local neighborhoods.
    """
    n = len(centers)

    capacities = np.bincount(
        owner[eligible].ravel(),
        minlength=n,
    )

    caps = np.floor(0.94 * capacities).astype(int)

    if np.any(caps < 40):
        raise RuntimeError("Insufficient territory capacity")

    if caps.sum() < REINFORCEMENT_PIXELS:
        raise RuntimeError("Insufficient total particle capacity")

    field = ndi.gaussian_filter(
        rng.standard_normal((SIZE, SIZE)),
        sigma=31.0,
        mode="reflect",
    )

    field /= max(float(field.std()), 1e-8)

    cy = np.clip(np.rint(centers[:, 0]).astype(int), 0, 255)
    cx = np.clip(np.rint(centers[:, 1]).astype(int), 0, 255)

    spatial_modulation = np.exp(
        0.18 * np.clip(field[cy, cx], -2.5, 2.5)
    )

    random_modulation = rng.lognormal(
        mean=0.0,
        sigma=0.33,
        size=n,
    )

    weights = spatial_modulation * random_modulation
    weights *= np.where(edge_flags, 0.57, 1.0)

    # A positive baseline preserves the intended region population.
    baseline = np.minimum(caps, 45)
    available = caps - baseline

    remaining = REINFORCEMENT_PIXELS - int(baseline.sum())

    if remaining < 0 or remaining > available.sum():
        raise RuntimeError("Area allocation is infeasible")

    lo = 0.0
    hi = float(REINFORCEMENT_PIXELS / weights.min()) + 1.0

    for _ in range(55):
        mid = 0.5 * (lo + hi)
        allocated = np.minimum(available, mid * weights)

        if allocated.sum() < remaining:
            lo = mid
        else:
            hi = mid

    continuous = np.minimum(available, hi * weights)

    increments = np.floor(continuous).astype(int)
    areas = baseline + increments

    shortfall = REINFORCEMENT_PIXELS - int(areas.sum())

    if shortfall > 0:
        fractional = continuous - increments
        fractional[areas >= caps] = -np.inf

        order = np.argsort(-fractional, kind="stable")

        for i in order:
            if shortfall == 0:
                break
            if areas[i] < caps[i]:
                areas[i] += 1
                shortfall -= 1

    if shortfall != 0:
        raise RuntimeError("Integer area allocation exhausted")

    if int(areas.sum()) != REINFORCEMENT_PIXELS:
        raise RuntimeError("Area conservation failure")

    return areas


def _particle_score(rng, ys, xs, center):
    """
    Randomly oriented anisotropic radial shape with angular
    harmonics and small-scale boundary disorder.

    Each realization uses fresh shape coefficients. The radial
    function generates angular, imperfect inclusions without
    tracing or copying reference-image coordinates.
    """
    cy, cx = center

    dx = xs.astype(float) - cx
    dy = ys.astype(float) - cy

    angle = rng.uniform(0.0, np.pi)

    ca = np.cos(angle)
    sa = np.sin(angle)

    u = ca * dx + sa * dy
    v = -sa * dx + ca * dy

    aspect = np.clip(
        rng.lognormal(np.log(1.39), 0.22),
        1.04,
        2.45,
    )

    a = np.sqrt(aspect)

    radial = np.hypot(u / a, v * a)
    theta = np.arctan2(v * a, u / a)

    phases = rng.uniform(0.0, 2 * np.pi, 4)

    roughness = (
        0.115 * np.cos(3 * theta + phases[0])
        + 0.085 * np.sin(5 * theta + phases[1])
        + 0.058 * np.cos(7 * theta + phases[2])
        + 0.037 * np.sin(9 * theta + phases[3])
    )

    envelope = np.clip(1.0 + roughness, 0.68, 1.36)

    score = radial / envelope

    # Small, smooth coordinate-dependent perturbation avoids
    # mechanically identical polygon families and raster ties.
    fine_phase = rng.uniform(0.0, 2 * np.pi, 2)

    score += 0.13 * np.sin(
        0.68 * dx + 0.47 * dy + fine_phase[0]
    )

    score += 0.10 * np.cos(
        0.41 * dx - 0.75 * dy + fine_phase[1]
    )

    score += rng.uniform(-0.008, 0.008, size=len(score))

    return score


def _connected_particle(eligible, owner, index, ys, xs, score, area):
    """
    Select an exact-area radial superlevel region.

    If digital rasterization disconnects an angular tip, discard
    detached pixels and regrow from the principal component using
    eligible neighboring sites only.
    """
    if len(ys) < area:
        raise RuntimeError("Particle area exceeds available territory")

    chosen = np.argpartition(score, area - 1)[:area]

    local = np.zeros((SIZE, SIZE), dtype=bool)
    local[ys[chosen], xs[chosen]] = True

    labels, count = ndi.label(local)

    if count == 1:
        return local

    sizes = np.bincount(labels.ravel())
    sizes[0] = 0

    main = labels == int(np.argmax(sizes))
    missing = area - int(main.sum())

    allowed = eligible & (owner == index)

    # Use the stored rank of each allowed pixel for deterministic
    # frontier selection; no additional stochastic realization.
    rank = np.full((SIZE, SIZE), np.inf, dtype=float)
    rank[ys, xs] = score

    cross = ndi.generate_binary_structure(2, 1)

    for _ in range(512):
        if missing == 0:
            break

        frontier = (
            ndi.binary_dilation(main, structure=cross)
            & allowed
            & ~main
        )

        fy, fx = np.where(frontier)

        if len(fy) == 0:
            raise RuntimeError("Connected particle regrowth exhausted")

        order = np.argsort(rank[fy, fx], kind="stable")
        take = order[:min(missing, len(order))]

        main[fy[take], fx[take]] = True
        missing -= len(take)

    if missing:
        raise RuntimeError("Connected particle correction exhausted")

    if ndi.label(main)[1] != 1:
        raise RuntimeError("Particle connectivity correction failed")

    return main


def _generate_candidate(seed, parameters):
    rng = np.random.default_rng(seed)

    centers, edge_flags = _sample_centers(rng)
    owner, eligible = _territories(centers)

    areas = _allocate_areas(
        rng,
        centers,
        edge_flags,
        owner,
        eligible,
    )

    canvas = np.zeros((SIZE, SIZE), dtype=bool)

    # The order changes computational construction only, not the
    # prescribed area budget or physical phase definitions.
    order = rng.permutation(len(centers))

    for i in order:
        region = eligible & (owner == i)

        ys, xs = np.where(region)

        score = _particle_score(
            rng,
            ys,
            xs,
            centers[i],
        )

        particle = _connected_particle(
            eligible,
            owner,
            int(i),
            ys,
            xs,
            score,
            int(areas[i]),
        )

        if np.any(canvas & particle):
            raise RuntimeError("Overlapping generated regions")

        canvas |= particle

    if int(canvas.sum()) != REINFORCEMENT_PIXELS:
        raise RuntimeError("Exact composition constraint violated")

    return np.where(canvas, 5, 1).astype(np.uint8)


def _topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(2, connectivity)
    labels, count = ndi.label(mask, structure)

    sizes = np.bincount(labels.ravel())[1:]

    left = np.unique(labels[:, 0])
    right = np.unique(labels[:, -1])
    top = np.unique(labels[0, :])
    bottom = np.unique(labels[-1, :])

    spans_x = np.intersect1d(left, right)
    spans_y = np.intersect1d(top, bottom)

    largest = (
        float(sizes.max() / mask.sum())
        if sizes.size and mask.sum()
        else 0.0
    )

    singleton = (
        float(sizes[sizes == 1].sum() / mask.sum())
        if sizes.size and mask.sum()
        else 0.0
    )

    return {
        "regions": int(count),
        "largest_fraction": largest,
        "spans_x": bool(np.any(spans_x != 0)),
        "spans_y": bool(np.any(spans_y != 0)),
        "singleton_area_fraction": singleton,
    }


def _weighted_quantile(values, weights, q):
    if not len(values) or np.sum(weights) <= 0:
        return None

    order = np.argsort(values, kind="stable")
    values = np.asarray(values)[order]
    weights = np.asarray(weights)[order]

    threshold = q * weights.sum()
    index = np.searchsorted(
        np.cumsum(weights),
        threshold,
        side="left",
    )

    return float(values[min(index, len(values) - 1)])


def _region_shapes(regions):
    total = sum(r.area for r in regions)

    aspects = []
    areas = []
    angles = []
    anisotropies = []

    for r in regions:
        xy = r.coords[:, [1, 0]].astype(float)
        xy[:, 1] *= -1.0
        xy -= xy.mean(axis=0)

        covariance = xy.T @ xy / len(xy)
        eigenvalues, eigenvectors = np.linalg.eigh(covariance)

        if eigenvalues[0] <= 1e-12:
            continue

        aspect = float(
            np.sqrt(eigenvalues[1] / eigenvalues[0])
        )

        direction = eigenvectors[:, 1]

        angle = float(
            np.arctan2(direction[1], direction[0]) % np.pi
        )

        anisotropy = float(
            (eigenvalues[1] - eigenvalues[0])
            / max(eigenvalues.sum(), 1e-12)
        )

        aspects.append(aspect)
        areas.append(float(r.area))
        angles.append(angle)
        anisotropies.append(anisotropy)

    aspects = np.asarray(aspects)
    areas = np.asarray(areas)
    angles = np.asarray(angles)
    anisotropies = np.asarray(anisotropies)

    if len(aspects):
        weights = areas * anisotropies * (
            anisotropies >= 0.05
        )

        if weights.sum() > 1e-12:
            z = np.sum(
                weights * np.exp(2j * angles)
            ) / weights.sum()
            axial_order = float(abs(z))
        else:
            axial_order = None

        return {
            "regions": len(regions),
            "area": int(total),
            "defined_aspect_area_fraction": (
                float(areas.sum() / total) if total else None
            ),
            "unweighted_aspect_mean": float(aspects.mean()),
            "area_weighted_aspect": float(
                np.average(aspects, weights=areas)
            ),
            "area_weighted_aspect_p95": _weighted_quantile(
                aspects, areas, 0.95
            ),
            "area_fraction_aspect_gt3": float(
                areas[aspects > 3].sum() / total
            ),
            "area_fraction_aspect_gt4": float(
                areas[aspects > 4].sum() / total
            ),
            "axial_order": axial_order,
        }

    return {
        "regions": len(regions),
        "area": int(total),
        "defined_aspect_area_fraction": None,
        "unweighted_aspect_mean": None,
        "area_weighted_aspect": None,
        "area_weighted_aspect_p95": None,
        "area_fraction_aspect_gt3": None,
        "area_fraction_aspect_gt4": None,
        "axial_order": None,
    }


def _directional_s2(mask, lag, axis):
    if lag == 0:
        return float(mask.mean())

    lo = [slice(None), slice(None)]
    hi = [slice(None), slice(None)]

    lo[axis] = slice(None, -lag)
    hi[axis] = slice(lag, None)

    return float(
        np.mean(
            mask[tuple(lo)].astype(float)
            * mask[tuple(hi)]
        )
    )


def _limited_gap_run(line, maxgap=2):
    positions = np.flatnonzero(line)

    if len(positions) == 0:
        return 0

    splits = np.r_[
        0,
        np.flatnonzero(
            np.diff(positions) > maxgap + 1
        ) + 1,
        len(positions),
    ]

    return max(
        int(positions[b - 1] - positions[a] + 1)
        for a, b in zip(splits[:-1], splits[1:])
    )


def _describe(mask):
    a = np.asarray(mask, dtype=bool)

    labels, count = ndi.label(a)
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
        r for r in regions
        if r.label not in edge_labels
    ]

    centers = np.asarray(
        [r.centroid for r in complete],
        dtype=float,
    )

    nn = []

    if len(centers) > 1:
        distances = cdist(centers, centers)
        np.fill_diagonal(distances, np.inf)
        nn = distances.min(axis=1)

    nearest_cv = (
        float(np.std(nn) / np.mean(nn))
        if len(nn) and np.mean(nn) > 0
        else None
    )

    out = {
        "complete": _region_shapes(complete),
        "all_observed": _region_shapes(regions),
        "boundary_censored_regions": len(edge_labels),
        "nearest_neighbor_cv": nearest_cv,
        "strips": {},
        "gap_dilation": {},
    }

    differences = []

    for lag in LAGS:
        sx = _directional_s2(a, lag, axis=1)
        sy = _directional_s2(a, lag, axis=0)

        if lag >= 16:
            differences.append(abs(sy - sx))

    out["long_range_abs_S2_difference"] = float(
        np.mean(differences)
    )

    column_fractions = a.mean(axis=0)
    row_fractions = a.mean(axis=1)

    for width in WIDTHS:
        kernel = np.ones(width, dtype=float) / width

        x = np.convolve(
            column_fractions,
            kernel,
            mode="valid",
        )

        y = np.convolve(
            row_fractions,
            kernel,
            mode="valid",
        )

        out["strips"][str(width)] = {
            "column_std": float(x.std()),
            "column_max": float(x.max()),
            "row_std": float(y.std()),
            "row_max": float(y.max()),
        }

    yy, xx = np.mgrid[-2:3, -2:3]
    disk = xx * xx + yy * yy <= 4

    dilated = ndi.binary_dilation(
        a,
        structure=disk,
        border_value=0,
    )

    out["gap_dilation"]["2"] = _topology(
        dilated,
        connectivity=2,
    )

    out["limited_gap_run_x"] = (
        max(_limited_gap_run(a[i, :]) for i in range(SIZE))
        / SIZE
    )

    out["limited_gap_run_y"] = (
        max(_limited_gap_run(a[:, i]) for i in range(SIZE))
        / SIZE
    )

    return out


def _flattened(descriptors):
    values = {}

    for group in ("complete", "all_observed"):
        for key, value in descriptors[group].items():
            values[f"{group}.{key}"] = value

    for key in (
        "nearest_neighbor_cv",
        "long_range_abs_S2_difference",
        "limited_gap_run_x",
        "limited_gap_run_y",
    ):
        values[key] = descriptors[key]

    for width, row in descriptors["strips"].items():
        for key, value in row.items():
            values[f"strips.{width}.{key}"] = value

    for radius, row in descriptors["gap_dilation"].items():
        for key, value in row.items():
            values[f"gap_dilation.{radius}.{key}"] = value

    return values


def _structural_ok(array):
    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if not np.array_equal(
        np.unique(array),
        np.array([1, 5], dtype=np.uint8),
    ):
        return False

    reinforcement = array == 5

    if int(reinforcement.sum()) != REINFORCEMENT_PIXELS:
        return False

    if int((array == 1).sum()) != MATRIX_PIXELS:
        return False

    matrix = _topology(~reinforcement, connectivity=1)

    if matrix["largest_fraction"] < 0.95:
        return False

    if not matrix["spans_x"] or not matrix["spans_y"]:
        return False

    for connectivity in (1, 2):
        t = _topology(reinforcement, connectivity)

        if t["spans_x"] or t["spans_y"]:
            return False

        if t["largest_fraction"] > 0.15:
            return False

        if connectivity == 1:
            if t["singleton_area_fraction"] > 0.001:
                return False

    labels, count = ndi.label(reinforcement)
    regions = regionprops(labels)

    edge = set(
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
        r for r in regions
        if r.label not in edge
    ]

    if not 50 <= count <= 125:
        return False

    if not 40 <= len(complete) <= 75:
        return False

    if not 5 <= len(edge) <= 50:
        return False

    diameters = [
        r.equivalent_diameter_area for r in complete
    ]

    if not diameters:
        return False

    diameter_mean = float(np.mean(diameters))

    if not 12 <= diameter_mean <= 20:
        return False

    aspects = [
        r.axis_major_length / r.axis_minor_length
        for r in complete
        if r.axis_minor_length > 0
    ]

    if not aspects:
        return False

    if not 1.2 <= float(np.mean(aspects)) <= 3.0:
        return False

    values = _flattened(_describe(reinforcement))

    for key, (lower, upper) in MORPHOLOGY_BOUNDS.items():
        value = values.get(key)

        if value is None or not np.isfinite(value):
            return False

        if not lower <= value <= upper:
            return False

    if values["gap_dilation.2.spans_x"]:
        return False

    if values["gap_dilation.2.spans_y"]:
        return False

    return True


def generate_microstructure(seed, parameters={}):
    """
    Generate a finite 256x256 stochastic two-phase P3 microstructure.

    Labels:
        1: matrix-like solid
        5: provisional reinforcement-like solid

    The reinforcement count is exactly 20,731 pixels.

    The image is a computational morphology realization, not a
    segmentation or traced reconstruction of the reference SEM.

    No mechanically measured response is assumed or optimized.
    The provisional material properties and target modulus are
    intentionally excluded from the geometry construction.

    A maximum of eight independently sampled geometry candidates
    is permitted. The first structurally feasible candidate is
    returned; otherwise an explicit exception is raised.
    """
    if parameters is None:
        parameters = {}

    if not isinstance(parameters, dict):
        raise TypeError("parameters must be a dictionary")

    if parameters:
        raise ValueError(
            "This registered initial generator has no "
            "adjustable parameters"
        )

    rng = np.random.default_rng(seed)

    for attempt in range(MAX_CANDIDATES):
        candidate_seed = int(
            rng.integers(0, 2**63, dtype=np.int64)
        )

        try:
            candidate = _generate_candidate(
                candidate_seed,
                parameters,
            )
        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "No structurally feasible P3 microstructure "
        "within eight registered geometry candidates"
    )
