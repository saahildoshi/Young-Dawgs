import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.distance import cdist
from skimage.measure import regionprops


SIZE = 256
TARGET_REINFORCEMENT = 20731
TARGET_MATRIX = 44805

N_COMPLETE = 60
N_BOUNDARY = 20
MAX_CANDIDATES = 8

# Mechanics-informed geometric revision.
# The loading direction is vertical (image y-axis).
# Axial angles are sampled modulo pi using a moderate von Mises bias.
# Aspect ratio is increased moderately rather than maximized.
ASPECT_MEDIAN = 1.82
ASPECT_LOG_SIGMA = 0.20
ASPECT_MIN = 1.10
ASPECT_MAX = 3.20

ORIENTATION_CENTER = 1.5707963267948966
ORIENTATION_KAPPA = 1.0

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


def _generate_centers(rng):
    """
    Generate dispersed inclusion centers with finite boundary populations.

    Randomized farthest-point sampling retains spatial dispersion without
    introducing periodicity, a regular lattice, or continuous lanes.
    """
    points = []
    sides = []

    positions = np.linspace(20.0, 236.0, 5)

    for side in range(4):
        edge_positions = positions + rng.uniform(-8.0, 8.0, 5)

        for t in edge_positions:
            if side == 0:
                point = (1.5, float(t))
            elif side == 1:
                point = (254.5, float(t))
            elif side == 2:
                point = (float(t), 1.5)
            else:
                point = (float(t), 254.5)

            points.append(point)
            sides.append(side)

    for _ in range(N_COMPLETE):
        pool = rng.uniform(16.0, 240.0, (128, 2))
        existing = np.asarray(points, dtype=float)

        delta = pool[:, None, :] - existing[None, :, :]
        distances = np.sqrt(
            np.sum(delta * delta, axis=2).min(axis=1)
        )

        scores = distances + rng.gumbel(0.0, 2.5, len(pool))
        points.append(tuple(pool[int(np.argmax(scores))]))
        sides.append(-1)

    return (
        np.asarray(points, dtype=float),
        np.asarray(sides, dtype=int),
    )


def _voronoi_owners(points):
    """Construct a finite, nonperiodic nearest-center partition."""
    yy, xx = np.indices((SIZE, SIZE))

    best_distance = np.full((SIZE, SIZE), np.inf)
    owners = np.zeros((SIZE, SIZE), dtype=np.int16)

    for i, (cy, cx) in enumerate(points):
        distance = (yy - cy) ** 2 + (xx - cx) ** 2
        better = distance < best_distance

        owners[better] = i
        best_distance[better] = distance[better]

    return owners


def _admissible_cells(owners, sides):
    """
    Reserve separated geometric domains for individual inclusions.

    Three-pixel erosion provides a matrix clearance between neighboring
    inclusion domains. Boundary clipping is retained at the actual image
    edges; no periodic continuation is used.
    """
    cells = []
    capacities = []

    structure = np.ones((3, 3), dtype=bool)

    for i, side in enumerate(sides):
        cell = owners == i

        allowed = ndi.binary_erosion(
            cell,
            structure=structure,
            iterations=3,
            border_value=1,
        )

        if side == -1:
            allowed[0, :] = False
            allowed[-1, :] = False
            allowed[:, 0] = False
            allowed[:, -1] = False

        capacity = int(allowed.sum())

        if capacity == 0:
            raise RuntimeError("Empty admissible inclusion domain")

        if side == 0 and not allowed[0, :].any():
            raise RuntimeError("Missing upper boundary support")

        if side == 1 and not allowed[-1, :].any():
            raise RuntimeError("Missing lower boundary support")

        if side == 2 and not allowed[:, 0].any():
            raise RuntimeError("Missing left boundary support")

        if side == 3 and not allowed[:, -1].any():
            raise RuntimeError("Missing right boundary support")

        cells.append(allowed)
        capacities.append(capacity)

    return cells, np.asarray(capacities, dtype=int)


def _allocate_areas(rng, capacities, sides):
    """
    Allocate exactly 20,731 reinforcement pixels among 80 inclusions.

    Region sizes remain stochastic. Boundary-censored populations receive
    a slightly smaller expected allocation, while every inclusion retains
    a minimum area and a finite capacity limit.
    """
    boundary = sides >= 0

    minimum = np.where(boundary, 45, 75).astype(int)

    maximum = np.floor(0.88 * capacities).astype(int)
    maximum = np.minimum(
        maximum,
        np.where(boundary, 450, 600),
    )

    if np.any(maximum < minimum):
        raise RuntimeError("Insufficient inclusion capacity")

    if int(maximum.sum()) < TARGET_REINFORCEMENT:
        raise RuntimeError("Insufficient total placement capacity")

    weights = rng.lognormal(0.0, 0.25, len(sides))
    weights *= np.where(boundary, 0.78, 1.0)

    areas = minimum.copy()
    remaining = TARGET_REINFORCEMENT - int(areas.sum())

    if remaining < 0:
        raise RuntimeError("Infeasible minimum region allocation")

    for _ in range(256):
        if remaining == 0:
            break

        free = maximum - areas
        active = np.flatnonzero(free > 0)

        if len(active) == 0:
            raise RuntimeError("Exact area allocation exhausted")

        active_weights = weights[active]
        proposal = remaining * active_weights / active_weights.sum()

        increments = np.floor(proposal).astype(int)
        increments = np.minimum(increments, free[active])

        if not np.any(increments):
            probabilities = active_weights / active_weights.sum()
            chosen = int(rng.choice(active, p=probabilities))

            areas[chosen] += 1
            remaining -= 1
        else:
            areas[active] += increments
            remaining -= int(increments.sum())

    if remaining != 0:
        raise RuntimeError("Exact reinforcement allocation failed")

    if int(areas.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Incorrect allocated reinforcement count")

    return areas


def _particle_orientation(rng):
    """
    Sample a moderately vertical-biased axial orientation.

    Halving the von Mises angular deviation creates an axial distribution:
    angles differing by 180 degrees represent the same orientation.

    Kappa=1.0 retains substantial independent angular variation.
    """
    deviation = 0.5 * rng.vonmises(0.0, ORIENTATION_KAPPA)

    return ORIENTATION_CENTER + deviation


def _irregular_region(rng, allowed, center, area, side):
    """
    Construct one irregular, elongated, approximately equiaxed inclusion.

    The inclusion has a stochastic radial boundary with multiple angular
    harmonics. Its principal geometric direction is moderately biased
    toward the vertical loading direction.

    Exact pixel area is selected within its admissible domain. No
    post-generation specimen correction or external mechanics feedback
    is used.
    """
    ys, xs = np.nonzero(allowed)

    if len(ys) < area:
        raise RuntimeError("Region capacity below requested area")

    y0 = max(0, int(ys.min()) - 1)
    y1 = min(SIZE, int(ys.max()) + 2)
    x0 = max(0, int(xs.min()) - 1)
    x1 = min(SIZE, int(xs.max()) + 2)

    local_allowed = allowed[y0:y1, x0:x1]

    yy, xx = np.mgrid[y0:y1, x0:x1]

    cy, cx = center

    if side == -1:
        cy += rng.normal(0.0, 1.2)
        cx += rng.normal(0.0, 1.2)
    elif side in (0, 1):
        cx += rng.normal(0.0, 1.5)
    else:
        cy += rng.normal(0.0, 1.5)

    angle = _particle_orientation(rng)

    ca = np.cos(angle)
    sa = np.sin(angle)

    aspect = float(
        np.clip(
            rng.lognormal(
                np.log(ASPECT_MEDIAN),
                ASPECT_LOG_SIGMA,
            ),
            ASPECT_MIN,
            ASPECT_MAX,
        )
    )

    dx = xx - cx
    dy = yy - cy

    # The major geometric axis is the u-axis.
    # At angle pi/2, this axis is vertical.
    u = (dx * ca + dy * sa) / np.sqrt(aspect)
    v = (-dx * sa + dy * ca) * np.sqrt(aspect)

    radius = np.sqrt(u * u + v * v)
    theta = np.arctan2(v, u)

    phases = rng.uniform(0.0, 2.0 * np.pi, 4)

    amplitudes = np.array([
        rng.uniform(0.095, 0.165),
        rng.uniform(0.045, 0.095),
        rng.uniform(0.025, 0.060),
        rng.uniform(0.015, 0.035),
    ])

    radial_modulation = (
        1.0
        + amplitudes[0] * np.cos(3.0 * theta + phases[0])
        + amplitudes[1] * np.cos(5.0 * theta + phases[1])
        + amplitudes[2] * np.cos(7.0 * theta + phases[2])
        + amplitudes[3] * np.cos(11.0 * theta + phases[3])
    )

    radial_modulation = np.maximum(radial_modulation, 0.55)

    scores = radius / radial_modulation

    eligible = np.flatnonzero(local_allowed)
    eligible_scores = scores.ravel()[eligible]

    if len(eligible) < area:
        raise RuntimeError("Insufficient admissible pixels")

    selected_indices = np.argpartition(
        eligible_scores,
        area - 1,
    )[:area]

    selected = eligible[selected_indices]

    local_mask = np.zeros(local_allowed.shape, dtype=bool)
    local_mask.ravel()[selected] = True

    components = ndi.label(
        local_mask,
        structure=ndi.generate_binary_structure(2, 1),
    )[1]

    if components != 1:
        raise RuntimeError("Disconnected inclusion level set")

    if side == 0 and not (
        y0 == 0 and local_mask[0, :].any()
    ):
        raise RuntimeError("Upper feature not boundary censored")

    if side == 1 and not (
        y1 == SIZE and local_mask[-1, :].any()
    ):
        raise RuntimeError("Lower feature not boundary censored")

    if side == 2 and not (
        x0 == 0 and local_mask[:, 0].any()
    ):
        raise RuntimeError("Left feature not boundary censored")

    if side == 3 and not (
        x1 == SIZE and local_mask[:, -1].any()
    ):
        raise RuntimeError("Right feature not boundary censored")

    return y0, y1, x0, x1, local_mask


def _generate_candidate(seed):
    """
    Generate one complete stochastic geometry candidate.

    All reinforcement regions are constructed independently within
    separated finite domains. The final reinforcement count is exact
    by construction rather than through specimen-level repair.
    """
    rng = np.random.default_rng(seed)

    centers, sides = _generate_centers(rng)

    owners = _voronoi_owners(centers)

    cells, capacities = _admissible_cells(owners, sides)

    areas = _allocate_areas(rng, capacities, sides)

    reinforcement = np.zeros((SIZE, SIZE), dtype=bool)

    order = rng.permutation(len(centers))

    for i in order:
        y0, y1, x0, x1, region = _irregular_region(
            rng,
            cells[i],
            centers[i],
            int(areas[i]),
            int(sides[i]),
        )

        view = reinforcement[y0:y1, x0:x1]

        if np.any(view & region):
            raise RuntimeError("Overlapping reinforcement regions")

        view |= region

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Incorrect exact reinforcement count")

    if int((~reinforcement).sum()) != TARGET_MATRIX:
        raise RuntimeError("Incorrect exact matrix count")

    return np.where(reinforcement, 5, 1).astype(np.uint8)


def directional_s2(a, r, axis):
    """Finite-window directional two-point correlation."""
    if not 0 <= r < a.shape[axis]:
        raise ValueError("Lag outside finite image")

    if r == 0:
        return float(np.mean(a))

    lo = [slice(None)] * 2
    hi = lo.copy()

    lo[axis] = slice(None, -r)
    hi[axis] = slice(r, None)

    return float(
        np.mean(
            a[tuple(lo)].astype(float)
            * a[tuple(hi)]
        )
    )


def weighted_quantile(values, weights, q):
    if not len(values) or np.sum(weights) <= 0:
        return None

    order = np.argsort(values, kind="stable")

    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]

    index = np.searchsorted(
        np.cumsum(w),
        q * np.sum(w),
        side="left",
    )

    return float(v[index])


def region_shapes(regions):
    """
    Calculate shape descriptors for all supplied observed regions.

    Orientation uses image x-right/y-up coordinates, axial angles modulo
    180 degrees, and area times eigenvalue-anisotropy weights.
    """
    total = sum(r.area for r in regions)

    aspects = []
    areas = []
    angles = []
    anisotropies = []

    for region in regions:
        xy = region.coords[:, [1, 0]].astype(float)
        xy[:, 1] *= -1.0
        xy -= xy.mean(axis=0)

        covariance = xy.T @ xy / len(xy)

        values, vectors = np.linalg.eigh(covariance)

        if values[0] <= 1e-12:
            continue

        aspect = float(np.sqrt(values[1] / values[0]))

        direction = vectors[:, 1]

        anisotropy = float(
            (values[1] - values[0]) / values.sum()
        )

        aspects.append(aspect)
        areas.append(float(region.area))

        angles.append(
            float(
                np.arctan2(direction[1], direction[0]) % np.pi
            )
        )

        anisotropies.append(anisotropy)

    aspects = np.asarray(aspects)
    areas = np.asarray(areas)
    angles = np.asarray(angles)
    anisotropies = np.asarray(anisotropies)

    weights = areas * anisotropies * (anisotropies >= 0.05)

    if weights.sum() > 1e-12:
        z = np.sum(weights * np.exp(2j * angles)) / weights.sum()
    else:
        z = None

    largest = max(regions, key=lambda r: r.area) if regions else None

    if largest is not None and largest.axis_minor_length > 0:
        largest_aspect = float(
            largest.axis_major_length / largest.axis_minor_length
        )
    else:
        largest_aspect = None

    return {
        "regions": len(regions),
        "area": int(total),
        "largest_region_area": (
            int(largest.area) if largest is not None else None
        ),
        "largest_region_aspect": largest_aspect,
        "defined_aspect_area_fraction": (
            float(areas.sum() / total) if total else None
        ),
        "unweighted_aspect_mean": (
            float(np.mean(aspects)) if len(aspects) else None
        ),
        "area_weighted_aspect": (
            float(np.average(aspects, weights=areas))
            if len(aspects) else None
        ),
        "area_weighted_aspect_p90": weighted_quantile(
            aspects, areas, 0.90
        ),
        "area_weighted_aspect_p95": weighted_quantile(
            aspects, areas, 0.95
        ),
        "area_fraction_aspect_gt3": (
            float(areas[aspects > 3].sum() / total)
            if total else None
        ),
        "area_fraction_aspect_gt4": (
            float(areas[aspects > 4].sum() / total)
            if total else None
        ),
        "axial_order": float(abs(z)) if z is not None else None,
        "preferred_axial_angle_deg": (
            float(np.degrees(np.angle(z)) / 2 % 180)
            if z is not None and abs(z) > 1e-8 else None
        ),
        "vertical_alignment": (
            float(-z.real) if z is not None else None
        ),
        "orientation_weight_fraction": (
            float(weights.sum() / total) if total else None
        ),
    }


def topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(2, connectivity)

    labels, count = ndi.label(mask, structure)

    sizes = np.bincount(labels.ravel())[1:]

    def spans(a, b):
        shared = set(np.unique(a)) & set(np.unique(b))
        return bool(shared - {0})

    return {
        "regions": int(count),
        "largest_fraction": (
            float(sizes.max() / mask.sum())
            if sizes.size else None
        ),
        "spans_x": spans(labels[:, 0], labels[:, -1]),
        "spans_y": spans(labels[0], labels[-1]),
        "singleton_area_fraction": (
            float(sizes[sizes == 1].sum() / mask.sum())
            if sizes.size else None
        ),
    }


def limited_gap_run(line, maxgap=2):
    """Longest observed run with internal gaps no larger than maxgap."""
    positions = np.flatnonzero(line)

    if not len(positions):
        return 0

    splits = np.r_[
        0,
        np.flatnonzero(np.diff(positions) > maxgap + 1) + 1,
        len(positions),
    ]

    return max(
        int(positions[b - 1] - positions[a] + 1)
        for a, b in zip(splits[:-1], splits[1:])
    )


def describe(mask):
    """Calculate finite-field morphology and topology diagnostics."""
    a = np.asarray(mask, dtype=bool)

    if a.ndim != 2:
        raise ValueError("Expected two-dimensional finite mask")

    labels, _ = ndi.label(a)
    regions = regionprops(labels)

    edge_labels = set(
        np.unique(
            np.r_[
                labels[0],
                labels[-1],
                labels[:, 0],
                labels[:, -1],
            ]
        )
    ) - {0}

    complete = [
        region for region in regions
        if region.label not in edge_labels
    ]

    centers = np.array([r.centroid for r in complete])
    nn = []

    if len(centers) > 1:
        distances = cdist(centers, centers)
        np.fill_diagonal(distances, np.inf)
        nn = distances.min(axis=1)

    result = {
        "complete": region_shapes(complete),
        "all_observed": region_shapes(regions),
        "boundary_censored_regions": len(edge_labels),
        "correlation": {},
        "strips": {},
        "gap_dilation": {},
        "nearest_neighbor_mean_px": (
            float(np.mean(nn)) if len(nn) else None
        ),
        "nearest_neighbor_cv": (
            float(np.std(nn) / np.mean(nn))
            if len(nn) else None
        ),
        "interface_density": float(
            (
                np.count_nonzero(a[1:] != a[:-1])
                + np.count_nonzero(a[:, 1:] != a[:, :-1])
            ) / a.size
        ),
    }

    for lag in LAGS:
        sx = directional_s2(a, lag, 1)
        sy = directional_s2(a, lag, 0)

        result["correlation"][str(lag)] = {
            "x": sx,
            "y": sy,
            "y_minus_x": sy - sx,
        }

    differences = [
        abs(value["y_minus_x"])
        for lag, value in result["correlation"].items()
        if int(lag) >= 16
    ]

    result["long_range_abs_S2_difference"] = (
        float(np.mean(differences)) if differences else None
    )

    for width in WIDTHS:
        kernel = np.ones(width) / width

        x = np.convolve(
            a.mean(axis=0),
            kernel,
            mode="valid",
        )

        y = np.convolve(
            a.mean(axis=1),
            kernel,
            mode="valid",
        )

        result["strips"][str(width)] = {
            "column_std": float(x.std()),
            "row_std": float(y.std()),
            "column_max": float(x.max()),
            "row_max": float(y.max()),
            "column_fraction_ge08": float(np.mean(x >= 0.8)),
            "row_fraction_ge08": float(np.mean(y >= 0.8)),
        }

    for radius in (1, 2):
        yy, xx = np.mgrid[
            -radius:radius + 1,
            -radius:radius + 1,
        ]

        disk = xx * xx + yy * yy <= radius * radius

        dilated = ndi.binary_dilation(
            a,
            structure=disk,
            border_value=0,
        )

        result["gap_dilation"][str(radius)] = {
            **topology(dilated, 2),
            "fraction": float(dilated.mean()),
        }

    result["limited_gap_run_y"] = (
        max(
            limited_gap_run(a[:, i])
            for i in range(a.shape[1])
        ) / a.shape[0]
    )

    result["limited_gap_run_x"] = (
        max(
            limited_gap_run(a[i])
            for i in range(a.shape[0])
        ) / a.shape[1]
    )

    return result


def flattened(description):
    """Flatten hard morphology descriptors into a single dictionary."""
    result = {
        f"{group}.{key}": value
        for group in ("complete", "all_observed")
        for key, value in description[group].items()
        if key != "preferred_axial_angle_deg"
    }

    for key in (
        "long_range_abs_S2_difference",
        "limited_gap_run_y",
        "limited_gap_run_x",
        "nearest_neighbor_cv",
        "nearest_neighbor_mean_px",
        "interface_density",
    ):
        result[key] = description[key]

    for width, row in description["strips"].items():
        for key in (
            "column_std",
            "row_std",
            "column_max",
            "row_max",
        ):
            result[f"strips.{width}.{key}"] = row[key]

    for radius, row in description["gap_dilation"].items():
        for key in (
            "largest_fraction",
            "spans_x",
            "spans_y",
        ):
            result[f"gap_dilation.{radius}.{key}"] = row[key]

    return result


def _structural_ok(a):
    """
    Enforce the complete frozen structural acceptance envelope.

    The mechanical modulus is deliberately not estimated here. Candidate
    acceptance depends exclusively on composition, morphology, and topology.
    """
    if a.shape != (SIZE, SIZE):
        return False

    if a.dtype != np.uint8:
        return False

    if set(np.unique(a)) != {1, 5}:
        return False

    reinforcement = a == 5

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        return False

    if int((a == 1).sum()) != TARGET_MATRIX:
        return False

    # Matrix: four-connected spanning network.
    matrix = topology(~reinforcement, 1)

    if matrix["largest_fraction"] < 0.95:
        return False

    if not (matrix["spans_x"] and matrix["spans_y"]):
        return False

    # Reinforcement: no spanning under either connectivity convention.
    for connectivity in (1, 2):
        descriptor = topology(reinforcement, connectivity)

        if descriptor["spans_x"] or descriptor["spans_y"]:
            return False

        if descriptor["largest_fraction"] > 0.15:
            return False

        if connectivity == 1:
            if descriptor["singleton_area_fraction"] > 0.001:
                return False

    labels, count = ndi.label(reinforcement)
    regions = regionprops(labels)

    edge_labels = set(
        np.unique(
            np.r_[
                labels[0],
                labels[-1],
                labels[:, 0],
                labels[:, -1],
            ]
        )
    ) - {0}

    complete = [
        region for region in regions
        if region.label not in edge_labels
    ]

    # Complete, boundary-censored, and total observed populations.
    if not 50 <= count <= 125:
        return False

    if not 40 <= len(complete) <= 75:
        return False

    if not 5 <= len(edge_labels) <= 50:
        return False

    # Complete-region size and shape guardrails.
    diameters = [
        region.equivalent_diameter_area
        for region in complete
    ]

    if not diameters:
        return False

    mean_diameter = float(np.mean(diameters))

    if not 12 <= mean_diameter <= 20:
        return False

    aspects = [
        region.axis_major_length / region.axis_minor_length
        for region in complete
        if region.axis_minor_length > 0
    ]

    if not aspects:
        return False

    if not 1.2 <= float(np.mean(aspects)) <= 3.0:
        return False

    # New all-observed morphology constraints include clipped regions.
    descriptors = flattened(describe(reinforcement))

    for key, bounds in MORPHOLOGY_BOUNDS.items():
        value = descriptors.get(key)

        if value is None:
            return False

        if not np.isfinite(value):
            return False

        lower, upper = bounds

        if not lower <= value <= upper:
            return False

    # Two-pixel diagnostic dilation must not span either direction.
    if descriptors["gap_dilation.2.spans_x"]:
        return False

    if descriptors["gap_dilation.2.spans_y"]:
        return False

    return True


def generate_microstructure(seed, parameters={}):
    """
    Generate one revised stochastic P3 microstructure.

    Parameters
    ----------
    seed : int
        Local random generator seed. Identical seeds replay exactly.
        Different seeds generate independently varied configurations.

    parameters : dict
        Reserved interface; the registered generator uses fixed geometry
        settings so that the revision is reproducible.

    Returns
    -------
    numpy.ndarray
        uint8 array of shape (256, 256).

        Label 1: matrix-like solid, exactly 44,805 pixels.
        Label 5: provisional reinforcement-like solid, exactly 20,731 pixels.

    Geometry revision
    -----------------
    Relative to the initial generator, inclusion geometry has two
    mechanics-informed modifications:

    1. Moderately increased inclusion aspect ratios.
    2. Moderate axial orientation bias toward vertical compression.

    Spatial dispersion, irregular boundaries, independent region
    construction, boundary populations, exact phase composition, and
    finite nonperiodic geometry are retained.

    The orientation bias is a geometric hypothesis for improving
    vertical load transfer. It does not encode a predicted modulus,
    an ANSYS result, or a mechanical surrogate.

    Candidate policy
    ----------------
    At most eight complete geometry candidates are generated.
    Structural feasibility is checked before returning an output.
    No specimen repair, external cache, mechanical solver, or reference
    image access is performed.
    """
    rng = np.random.default_rng(seed)

    for _ in range(MAX_CANDIDATES):
        candidate_seed = int(rng.integers(0, 2**63))

        try:
            candidate = _generate_candidate(candidate_seed)
        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "No structurally feasible revised P3 microstructure "
        "within eight registered geometry candidates"
    )