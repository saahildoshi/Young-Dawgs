
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.distance import cdist
from skimage.measure import regionprops

SIZE = 256
TARGET_REINFORCEMENT = 20731
TARGET_MATRIX = 44805
MAX_CANDIDATES = 8

GRID_SIDE = 9
BOUNDARY_SITES_PER_SIDE = 5
CELL_CLEARANCE = 4.0

LAGS = (8, 16, 32, 64)
WIDTHS = (1, 8, 16, 32)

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


def _site_configuration(rng):
    """
    Construct a jittered, nonperiodic population of potential inclusion
    centers. Selected peripheral centers cross the observation boundary.

    The sites define individual local admissible domains, not material
    interfaces or straight mechanical isolation lanes.
    """
    n = GRID_SIDE
    spacing = SIZE / n

    sites = np.empty((n * n, 2), dtype=float)

    for row in range(n):
        for col in range(n):
            index = row * n + col

            sites[index, 0] = (
                (row + 0.5) * spacing
                + rng.uniform(-8.0, 8.0)
            )
            sites[index, 1] = (
                (col + 0.5) * spacing
                + rng.uniform(-8.0, 8.0)
            )

    boundary = np.zeros(n * n, dtype=bool)

    top = rng.choice(n, BOUNDARY_SITES_PER_SIDE, replace=False)
    bottom = rng.choice(n, BOUNDARY_SITES_PER_SIDE, replace=False)

    left = rng.choice(
        np.arange(1, n - 1),
        BOUNDARY_SITES_PER_SIDE,
        replace=False,
    )
    right = rng.choice(
        np.arange(1, n - 1),
        BOUNDARY_SITES_PER_SIDE,
        replace=False,
    )

    for col in top:
        k = int(col)
        sites[k, 0] = rng.uniform(-2.5, 2.5)
        boundary[k] = True

    for col in bottom:
        k = (n - 1) * n + int(col)
        sites[k, 0] = SIZE - 1 + rng.uniform(-2.5, 2.5)
        boundary[k] = True

    for row in left:
        k = int(row) * n
        sites[k, 1] = rng.uniform(-2.5, 2.5)
        boundary[k] = True

    for row in right:
        k = int(row) * n + n - 1
        sites[k, 1] = SIZE - 1 + rng.uniform(-2.5, 2.5)
        boundary[k] = True

    return sites, boundary


def _nearest_site_cells(sites):
    """
    Finite, Euclidean nearest-site partition. There is no periodic
    extension, reflected specimen, or reference-image information.
    """
    yy, xx = np.indices((SIZE, SIZE), dtype=float)

    best = np.full((SIZE, SIZE), np.inf)
    ownership = np.zeros((SIZE, SIZE), dtype=np.int16)

    for k, (cy, cx) in enumerate(sites):
        d2 = (yy - cy) ** 2 + (xx - cx) ** 2
        update = d2 < best

        ownership[update] = k
        best[update] = d2[update]

    return ownership


def _admissible_regions(ownership, n_sites):
    """
    Reserve a small, irregular matrix separation between independently
    generated inclusions.

    External image edges are not exclusion boundaries. Padding extends
    only the ownership indicator for computing clearance; it does not
    extend the generated specimen or introduce periodic interactions.
    """
    regions = []
    capacities = []

    for k in range(n_sites):
        cell = ownership == k

        padded = np.pad(cell, 6, mode="edge")
        clearance = ndi.distance_transform_edt(padded)[6:-6, 6:-6]

        core = cell & (clearance >= CELL_CLEARANCE)

        labels, count = ndi.label(core)

        if count > 1:
            sizes = np.bincount(labels.ravel())
            sizes[0] = 0
            core = labels == int(np.argmax(sizes))

        ys, xs = np.nonzero(core)

        if len(ys) < 100:
            raise RuntimeError("Insufficient admissible inclusion domain")

        capacity = min(
            int(0.93 * len(ys)),
            len(ys) - 8,
        )

        regions.append((ys, xs))
        capacities.append(capacity)

    return regions, np.asarray(capacities, dtype=int)


def _allocate_areas(rng, boundary, capacities):
    """
    Allocate exactly the prescribed reinforcement population before
    rasterization.

    Area variability is stochastic; no mechanical result or stiffness
    surrogate enters the allocation.
    """
    n = len(capacities)

    minimum = np.where(boundary, 55, 90).astype(int)

    if np.any(capacities < minimum):
        raise RuntimeError("Local inclusion capacities are infeasible")

    if capacities.sum() < TARGET_REINFORCEMENT:
        raise RuntimeError("Insufficient total reinforcement capacity")

    if minimum.sum() > TARGET_REINFORCEMENT:
        raise RuntimeError("Minimum inclusion areas exceed composition")

    weights = rng.lognormal(
        mean=0.0,
        sigma=0.42,
        size=n,
    )

    weights *= np.where(boundary, 0.52, 1.0)

    low = 0.0
    high = 1.0

    for _ in range(32):
        proposed = np.clip(
            high * weights,
            minimum,
            capacities,
        )

        if proposed.sum() >= TARGET_REINFORCEMENT:
            break

        high *= 2.0
    else:
        raise RuntimeError("Area allocation could not be bracketed")

    for _ in range(55):
        mid = 0.5 * (low + high)

        proposed = np.clip(
            mid * weights,
            minimum,
            capacities,
        )

        if proposed.sum() < TARGET_REINFORCEMENT:
            low = mid
        else:
            high = mid

    real_areas = np.clip(
        high * weights,
        minimum,
        capacities,
    )

    areas = np.floor(real_areas).astype(int)
    remaining = TARGET_REINFORCEMENT - int(areas.sum())

    if remaining < 0:
        raise RuntimeError("Invalid area-allocation rounding")

    fractional = real_areas - areas
    order = np.argsort(-fractional, kind="stable")

    for k in order:
        if remaining == 0:
            break

        if areas[k] < capacities[k]:
            areas[k] += 1
            remaining -= 1

    if remaining:
        raise RuntimeError("Exact area allocation exhausted")

    if int(areas.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Incorrect allocated reinforcement count")

    return areas


def _angular_profile(rng):
    """
    Randomized polar contour with correlated facet perturbations and
    occasional local recesses.
    """
    n = int(rng.integers(15, 25))

    raw = rng.normal(0.0, 0.29, n)

    smoothed = (
        0.62 * raw
        + 0.19 * np.roll(raw, 1)
        + 0.19 * np.roll(raw, -1)
    )

    radii = 1.0 + smoothed

    if rng.random() < 0.72:
        count = int(rng.integers(1, 3))

        for _ in range(count):
            k = int(rng.integers(n))
            radii[k] *= rng.uniform(0.60, 0.83)

    return np.clip(radii, 0.46, 1.52)


def _particle_score(rng, ys, xs, center):
    """
    Construct an angularly irregular elliptical level-set score.

    The local score is radial and stochastic. The final selected set
    represents one digital inclusion, not an embedded reference raster.
    """
    cy, cx = center

    cy += rng.normal(0.0, 1.15)
    cx += rng.normal(0.0, 1.15)

    dy = ys.astype(float) - cy
    dx = xs.astype(float) - cx

    angle = rng.uniform(0.0, np.pi)

    co = np.cos(angle)
    si = np.sin(angle)

    u = co * dx + si * dy
    v = -si * dx + co * dy

    aspect = float(np.clip(
        rng.lognormal(np.log(1.48), 0.27),
        1.04,
        2.65,
    ))

    stretch = np.sqrt(aspect)

    u = u / stretch
    v = v * stretch

    radius = np.hypot(u, v)
    theta = np.arctan2(v, u)

    profile = _angular_profile(rng)
    n = len(profile)

    phase = rng.uniform(0.0, 2.0 * np.pi)

    coordinate = (
        ((theta + phase) % (2.0 * np.pi))
        * n / (2.0 * np.pi)
    )

    left = np.floor(coordinate).astype(int)
    right = (left + 1) % n

    fraction = coordinate - left

    local_radius = (
        profile[left] * (1.0 - fraction)
        + profile[right] * fraction
    )

    return radius / np.maximum(local_radius, 0.2)


def _connected_selection(ys, xs, scores, area):
    """
    Select an exact-area connected region from a local scalar field.

    A rare disconnected threshold fragment is replaced by connected
    growth within the same admissible domain. No pixels are exchanged
    between different inclusions.
    """
    if area <= 0 or area > len(ys):
        raise RuntimeError("Requested inclusion area is infeasible")

    y0 = int(ys.min())
    y1 = int(ys.max()) + 1
    x0 = int(xs.min())
    x1 = int(xs.max()) + 1

    shape = (y1 - y0, x1 - x0)

    ly = ys - y0
    lx = xs - x0

    allowed = np.zeros(shape, dtype=bool)
    allowed[ly, lx] = True

    score_map = np.full(shape, np.inf)
    score_map[ly, lx] = scores

    selection = np.zeros(shape, dtype=bool)

    order = np.argsort(scores, kind="stable")
    chosen = order[:area]

    selection[ly[chosen], lx[chosen]] = True

    labels, n = ndi.label(selection)

    if n > 1:
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0

        keep = int(np.argmax(sizes))
        selection = labels == keep

        remaining = area - int(selection.sum())

        structure = ndi.generate_binary_structure(2, 1)

        for _ in range(remaining):
            frontier = (
                ndi.binary_dilation(
                    selection,
                    structure=structure,
                )
                & allowed
                & ~selection
            )

            fy, fx = np.nonzero(frontier)

            if not len(fy):
                raise RuntimeError("Connected inclusion growth exhausted")

            k = int(np.argmin(score_map[fy, fx]))
            selection[fy[k], fx[k]] = True

    if int(selection.sum()) != area:
        raise RuntimeError("Connected inclusion area mismatch")

    result_y, result_x = np.nonzero(selection)

    return result_y + y0, result_x + x0


def _generate_candidate(rng):
    """
    Independent stochastic realization with exact global composition.

    Every region is constructed from local geometry. Boundary sites
    permit naturally clipped features within the finite observation
    window.
    """
    sites, boundary = _site_configuration(rng)

    ownership = _nearest_site_cells(sites)

    regions, capacities = _admissible_regions(
        ownership,
        len(sites),
    )

    areas = _allocate_areas(
        rng,
        boundary,
        capacities,
    )

    reinforcement = np.zeros((SIZE, SIZE), dtype=bool)

    for k, (ys, xs) in enumerate(regions):
        scores = _particle_score(
            rng,
            ys,
            xs,
            sites[k],
        )

        py, px = _connected_selection(
            ys,
            xs,
            scores,
            int(areas[k]),
        )

        if reinforcement[py, px].any():
            raise RuntimeError("Overlapping inclusion domains")

        reinforcement[py, px] = True

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Candidate reinforcement count mismatch")

    return np.where(reinforcement, 5, 1).astype(np.uint8)


def _spans(labeled, axis):
    if axis == 1:
        first = labeled[:, 0]
        last = labeled[:, -1]
    else:
        first = labeled[0, :]
        last = labeled[-1, :]

    a = set(np.unique(first))
    b = set(np.unique(last))

    return bool((a & b) - {0})


def _topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(2, connectivity)

    labels, count = ndi.label(
        mask,
        structure=structure,
    )

    sizes = np.bincount(labels.ravel())[1:]
    total = int(np.count_nonzero(mask))

    if total == 0:
        return {
            "regions": 0,
            "largest_fraction": 0.0,
            "singleton_fraction": 0.0,
            "spans_x": False,
            "spans_y": False,
        }

    return {
        "regions": int(count),
        "largest_fraction": float(sizes.max() / total),
        "singleton_fraction": float(
            sizes[sizes == 1].sum() / total
        ),
        "spans_x": _spans(labels, 1),
        "spans_y": _spans(labels, 0),
    }


def _weighted_quantile(values, weights, q):
    if not len(values):
        return None

    order = np.argsort(values, kind="stable")

    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]

    if w.sum() <= 0:
        return None

    index = np.searchsorted(
        np.cumsum(w),
        q * w.sum(),
        side="left",
    )

    return float(v[min(index, len(v) - 1)])


def _region_shapes(regions):
    total = sum(r.area for r in regions)

    aspects = []
    areas = []
    angles = []
    anisotropies = []

    for region in regions:
        xy = region.coords[:, [1, 0]].astype(float)

        # Image convention: +x right, +y up.
        xy[:, 1] *= -1.0
        xy -= xy.mean(axis=0)

        covariance = xy.T @ xy / len(xy)

        values, vectors = np.linalg.eigh(covariance)

        if values[0] <= 1e-12:
            continue

        aspect = float(np.sqrt(values[1] / values[0]))

        principal = vectors[:, 1]

        angle = float(
            np.arctan2(principal[1], principal[0]) % np.pi
        )

        anisotropy = float(
            (values[1] - values[0])
            / max(values.sum(), 1e-12)
        )

        aspects.append(aspect)
        areas.append(float(region.area))
        angles.append(angle)
        anisotropies.append(anisotropy)

    aspects = np.asarray(aspects)
    areas = np.asarray(areas)
    angles = np.asarray(angles)
    anisotropies = np.asarray(anisotropies)

    if total <= 0 or not len(aspects):
        return None

    weights = (
        areas
        * anisotropies
        * (anisotropies >= 0.05)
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
        "defined_aspect_area_fraction": float(
            areas.sum() / total
        ),
        "unweighted_aspect_mean": float(
            aspects.mean()
        ),
        "area_weighted_aspect": float(
            np.average(aspects, weights=areas)
        ),
        "area_weighted_aspect_p95": _weighted_quantile(
            aspects,
            areas,
            0.95,
        ),
        "area_fraction_aspect_gt3": float(
            areas[aspects > 3.0].sum() / total
        ),
        "area_fraction_aspect_gt4": float(
            areas[aspects > 4.0].sum() / total
        ),
        "axial_order": axial_order,
    }


def _directional_s2(mask, lag, axis):
    if lag == 0:
        return float(mask.mean())

    if not 0 < lag < mask.shape[axis]:
        raise ValueError("Invalid finite correlation lag")

    lower = [slice(None), slice(None)]
    upper = [slice(None), slice(None)]

    lower[axis] = slice(None, -lag)
    upper[axis] = slice(lag, None)

    return float(np.mean(
        mask[tuple(lower)] & mask[tuple(upper)]
    ))


def _limited_gap_run(line, maxgap=2):
    positions = np.flatnonzero(line)

    if not len(positions):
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


def _descriptor_values(mask, regions, complete):
    """
    Evaluate hard morphology definitions on all observed regions.

    Complete-region descriptors are retained separately. Every spatial
    correlation, rolling strip, and dilation uses finite image support.
    """
    out = {}

    observed = _region_shapes(regions)
    complete_shapes = _region_shapes(complete)

    if observed is None or complete_shapes is None:
        return None

    for name, values in (
        ("all_observed", observed),
        ("complete", complete_shapes),
    ):
        for key, value in values.items():
            out[name + "." + key] = value

    centers = np.asarray(
        [r.centroid for r in complete],
        dtype=float,
    )

    if len(centers) < 2:
        return None

    distances = cdist(centers, centers)
    np.fill_diagonal(distances, np.inf)

    nearest = distances.min(axis=1)

    if nearest.mean() <= 0:
        return None

    out["nearest_neighbor_cv"] = float(
        nearest.std() / nearest.mean()
    )

    differences = []

    for lag in LAGS:
        sx = _directional_s2(mask, lag, axis=1)
        sy = _directional_s2(mask, lag, axis=0)

        if lag >= 16:
            differences.append(abs(sy - sx))

    out["long_range_abs_S2_difference"] = float(
        np.mean(differences)
    )

    column_fraction = mask.mean(axis=0)
    row_fraction = mask.mean(axis=1)

    for width in WIDTHS:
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

        out[prefix + "column_max"] = float(columns.max())
        out[prefix + "column_std"] = float(columns.std())
        out[prefix + "row_max"] = float(rows.max())
        out[prefix + "row_std"] = float(rows.std())

    yy, xx = np.mgrid[-2:3, -2:3]
    disk = xx * xx + yy * yy <= 4

    dilated = ndi.binary_dilation(
        mask,
        structure=disk,
        border_value=0,
    )

    dilation_topology = _topology(dilated, connectivity=2)

    for key, value in dilation_topology.items():
        out["gap_dilation.2." + key] = value

    out["limited_gap_run_x"] = (
        max(_limited_gap_run(mask[y, :]) for y in range(SIZE))
        / SIZE
    )

    out["limited_gap_run_y"] = (
        max(_limited_gap_run(mask[:, x]) for x in range(SIZE))
        / SIZE
    )

    return out


def _structural_ok(array):
    """
    Internal feasibility check only.

    No estimated mechanical response, external simulator, experimental
    calibration, reference pixels, or learned solver is used.
    """
    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if int(np.count_nonzero(array == 5)) != TARGET_REINFORCEMENT:
        return False

    if int(np.count_nonzero(array == 1)) != TARGET_MATRIX:
        return False

    if not np.all((array == 1) | (array == 5)):
        return False

    rein = array == 5
    matrix = ~rein

    matrix_topology = _topology(matrix, connectivity=1)

    if matrix_topology["largest_fraction"] < 0.95:
        return False

    if not (
        matrix_topology["spans_x"]
        and matrix_topology["spans_y"]
    ):
        return False

    for connectivity in (1, 2):
        result = _topology(rein, connectivity)

        if result["spans_x"] or result["spans_y"]:
            return False

        if result["largest_fraction"] > 0.15:
            return False

        if connectivity == 1:
            if result["singleton_fraction"] > 0.001:
                return False

            if not 50 <= result["regions"] <= 125:
                return False

    labels, count = ndi.label(rein)
    regions = regionprops(labels)

    edge_labels = set(np.unique(np.r_[
        labels[0, :],
        labels[-1, :],
        labels[:, 0],
        labels[:, -1],
    ])) - {0}

    complete = [
        r for r in regions
        if r.label not in edge_labels
    ]

    if not 5 <= len(edge_labels) <= 50:
        return False

    if not 40 <= len(complete) <= 75:
        return False

    if len(regions) != count:
        return False

    diameters = [
        r.equivalent_diameter_area
        for r in complete
    ]

    if not diameters:
        return False

    if not 12.0 <= np.mean(diameters) <= 20.0:
        return False

    aspects = [
        r.axis_major_length / r.axis_minor_length
        for r in complete
        if r.axis_minor_length > 0
    ]

    if not aspects:
        return False

    if not 1.2 <= np.mean(aspects) <= 3.0:
        return False

    descriptors = _descriptor_values(
        rein,
        regions,
        complete,
    )

    if descriptors is None:
        return False

    for key, (lower, upper) in MORPHOLOGY_BOUNDS.items():
        value = descriptors.get(key)

        if value is None or not np.isfinite(value):
            return False

        if not lower <= value <= upper:
            return False

    if descriptors["gap_dilation.2.spans_x"]:
        return False

    if descriptors["gap_dilation.2.spans_y"]:
        return False

    return True


def generate_microstructure(seed, parameters={}):
    """
    Generate one finite 256 x 256 categorical P3 microstructure.

    Labels:
        1 : matrix-like solid
        5 : provisional reinforcement-like solid

    The label-5 population is exactly 20,731 pixels.

    A local random generator makes results deterministic for a fixed
    seed. Each independent seed changes inclusion locations, sizes,
    contours, and orientations.

    At most eight complete candidate geometries are constructed.
    Infeasibility is reported explicitly rather than repaired by an
    external evaluator.

    The generator does not predict or optimize apparent modulus.
    """
    if parameters is not None:
        if not isinstance(parameters, dict):
            raise TypeError("parameters must be a dictionary")

        if parameters:
            raise ValueError(
                "This registered generator uses empty parameters"
            )

    rng = np.random.default_rng(seed)

    for attempt in range(MAX_CANDIDATES):
        try:
            candidate = _generate_candidate(rng)
        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "No structurally feasible P3 microstructure "
        "within eight registered geometry candidates"
    )
