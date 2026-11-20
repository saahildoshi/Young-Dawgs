import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from skimage.measure import regionprops


SIZE = 256
TARGET_REINFORCEMENT = 20731
TARGET_MATRIX = 44805

N_INTERIOR = 57
N_BOUNDARY = 24
MAX_CANDIDATES = 8

LAGS = (8, 16, 32, 64)
WIDTHS = (1, 8, 16, 32)

# Conservative orientation adjustment.
# The registered initial cohort averaged 1642.348 MPa across
# three independent development seeds. A weak horizontal axial
# preference is introduced to make a small downward adjustment,
# rather than applying the much stronger historical horizontal
# orientation variant. No mechanical response is predicted here.
AXIAL_ORIENTATION_KAPPA = 0.025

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


def _sample_centers(rng):
    """Generate dispersed interior and boundary-censored centers."""
    centers = []

    # Boundary populations are sampled independently along all
    # four finite image boundaries.
    per_side = N_BOUNDARY // 4

    for side in range(4):
        for i in range(per_side):
            t = (
                (i + 0.5) * SIZE / per_side
                + rng.uniform(-10.0, 10.0)
            )
            t = np.clip(t, 12.0, SIZE - 12.0)
            offset = rng.uniform(-2.5, 4.0)

            if side == 0:
                point = (t, offset)
            elif side == 1:
                point = (t, SIZE - 1 - offset)
            elif side == 2:
                point = (offset, t)
            else:
                point = (SIZE - 1 - offset, t)

            centers.append(point)

    # A stochastic matrix-rich exclusion zone avoids artificial
    # continuous bands and maintains dispersed inclusion populations.
    hole_center = rng.uniform(65.0, 191.0, size=2)
    hole_radius = rng.uniform(24.0, 36.0)

    interior = []
    attempts = 0

    while len(interior) < N_INTERIOR and attempts < 12000:
        attempts += 1
        point = rng.uniform(18.0, SIZE - 18.0, size=2)

        if np.linalg.norm(point - hole_center) < hole_radius:
            continue

        if centers:
            distances = np.linalg.norm(
                np.asarray(centers) - point,
                axis=1,
            )
            if distances.min() < 18.0:
                continue

        centers.append(tuple(point))
        interior.append(point)

    if len(interior) != N_INTERIOR:
        raise RuntimeError("Interior center placement exhausted")

    return np.asarray(centers, dtype=float)


def _region_parameters(rng):
    """Sample region areas, anisotropy, orientation, and contour variation."""
    n = N_BOUNDARY + N_INTERIOR

    areas = np.empty(n, dtype=float)

    areas[:N_BOUNDARY] = np.clip(
        rng.lognormal(np.log(600.0), 0.40, N_BOUNDARY),
        240.0,
        1300.0,
    )

    areas[N_BOUNDARY:] = np.clip(
        rng.lognormal(np.log(185.0), 0.52, N_INTERIOR),
        70.0,
        670.0,
    )

    aspects = np.clip(
        rng.lognormal(np.log(1.45), 0.21, n),
        1.08,
        2.10,
    )

    # Axial angles are modulo 180 degrees. The weak concentration
    # favors horizontal orientations without imposing alignment.
    angles = np.mod(
        0.5 * rng.vonmises(
            0.0,
            AXIAL_ORIENTATION_KAPPA,
            n,
        ),
        np.pi,
    )

    n_knots = 16

    roughness = rng.normal(
        0.0,
        0.19,
        (n, n_knots),
    )

    roughness = (
        0.60 * roughness
        + 0.20 * np.roll(roughness, 1, axis=1)
        + 0.20 * np.roll(roughness, -1, axis=1)
    )

    for i in range(n):
        for _ in range(int(rng.integers(1, 4))):
            j = int(rng.integers(n_knots))
            roughness[i, j] -= rng.uniform(0.12, 0.34)

    phase3 = rng.uniform(0.0, 2.0 * np.pi, n)
    phase7 = rng.uniform(0.0, 2.0 * np.pi, n)

    return (
        areas,
        aspects,
        angles,
        roughness,
        phase3,
        phase7,
    )


def _generate_candidate(seed):
    """
    Generate one exact-composition stochastic geometry candidate.

    Individual inclusions are defined by irregular angular contours
    and anisotropic distance fields. Finite boundaries naturally clip
    regions. No periodic coordinates or reference pixels are used.
    """
    rng = np.random.default_rng(seed)

    centers = _sample_centers(rng)

    (
        areas,
        aspects,
        angles,
        roughness,
        phase3,
        phase7,
    ) = _region_parameters(rng)

    yy, xx = np.indices(
        (SIZE, SIZE),
        dtype=float,
    )

    coordinates = np.column_stack(
        (xx.ravel(), yy.ravel())
    )

    tree = cKDTree(centers)

    distances, nearest = tree.query(
        coordinates,
        k=2,
    )

    owner = nearest[:, 0]
    d1 = distances[:, 0]
    d2 = distances[:, 1]

    dx = coordinates[:, 0] - centers[owner, 0]
    dy = coordinates[:, 1] - centers[owner, 1]

    c = np.cos(angles[owner])
    s = np.sin(angles[owner])

    u = dx * c + dy * s
    v = -dx * s + dy * c

    root_aspect = np.sqrt(aspects[owner])

    radial_distance = np.hypot(
        u / root_aspect,
        v * root_aspect,
    )

    theta = np.mod(
        np.arctan2(dy, dx),
        2.0 * np.pi,
    )

    n_knots = roughness.shape[1]
    phase = theta * n_knots / (2.0 * np.pi)

    knot0 = (
        np.floor(phase).astype(np.int32) % n_knots
    )

    knot1 = (knot0 + 1) % n_knots

    blend = phase - np.floor(phase)

    angular_noise = (
        (1.0 - blend) * roughness[owner, knot0]
        + blend * roughness[owner, knot1]
    )

    angular_noise += (
        0.075 * np.sin(
            3.0 * theta + phase3[owner]
        )
        + 0.045 * np.sin(
            7.0 * theta + phase7[owner]
        )
    )

    contour = np.clip(
        1.0 + angular_noise,
        0.58,
        1.48,
    )

    nominal_radius = np.sqrt(
        areas[owner] / np.pi
    )

    score = (
        nominal_radius * contour
        / (radial_distance + 0.25)
    )

    # Preserve separation between neighboring inclusions.
    # This is a finite-domain geometric exclusion, not a periodic
    # Voronoi construction or a mechanical connectivity assumption.
    allowed = (d2 - d1) >= 5.7
    score[~allowed] = -np.inf

    eligible = int(np.count_nonzero(np.isfinite(score)))

    if eligible < TARGET_REINFORCEMENT:
        raise RuntimeError(
            "Insufficient feasible reinforcement sites"
        )

    # Exact global composition. No evaluator-side pixel correction.
    split = score.size - TARGET_REINFORCEMENT

    selected = np.argpartition(
        score,
        split,
    )[split:]

    reinforcement = np.zeros(
        SIZE * SIZE,
        dtype=bool,
    )

    reinforcement[selected] = True

    reinforcement = reinforcement.reshape(
        (SIZE, SIZE)
    )

    return np.where(
        reinforcement,
        5,
        1,
    ).astype(np.uint8)


def _spans(labels, first, second):
    a = np.unique(first)
    b = np.unique(second)

    return bool(
        np.intersect1d(
            a[a != 0],
            b[b != 0],
        ).size
    )


def topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(
        2,
        connectivity,
    )

    labels, n = ndi.label(
        mask,
        structure,
    )

    sizes = np.bincount(
        labels.ravel()
    )[1:]

    total = int(np.count_nonzero(mask))

    return {
        "regions": int(n),
        "largest_fraction": (
            float(sizes.max() / total)
            if sizes.size and total
            else None
        ),
        "spans_x": _spans(
            labels,
            labels[:, 0],
            labels[:, -1],
        ),
        "spans_y": _spans(
            labels,
            labels[0, :],
            labels[-1, :],
        ),
        "singleton_area_fraction": (
            float(
                sizes[sizes == 1].sum() / total
            )
            if sizes.size and total
            else None
        ),
    }


def directional_s2(mask, lag, axis):
    if not 0 <= lag < mask.shape[axis]:
        raise ValueError("Lag outside finite image")

    if lag == 0:
        return float(mask.mean())

    lo = [slice(None), slice(None)]
    hi = [slice(None), slice(None)]

    lo[axis] = slice(None, -lag)
    hi[axis] = slice(lag, None)

    return float(
        np.mean(
            mask[tuple(lo)] & mask[tuple(hi)]
        )
    )


def weighted_quantile(values, weights, q):
    values = np.asarray(values)
    weights = np.asarray(weights)

    if not len(values) or weights.sum() <= 0:
        return None

    order = np.argsort(
        values,
        kind="stable",
    )

    values = values[order]
    weights = weights[order]

    index = np.searchsorted(
        np.cumsum(weights),
        q * weights.sum(),
        side="left",
    )

    return float(
        values[min(index, len(values) - 1)]
    )


def region_shapes(regions):
    total = sum(r.area for r in regions)

    aspects = []
    areas = []
    angles = []
    anisotropies = []

    for region in regions:
        xy = region.coords[:, [1, 0]].astype(float)

        # Physical coordinate convention: x right, y up.
        xy[:, 1] *= -1.0
        xy -= xy.mean(axis=0)

        covariance = xy.T @ xy / len(xy)

        eigenvalues, eigenvectors = np.linalg.eigh(
            covariance
        )

        if eigenvalues[0] <= 1e-12:
            continue

        aspect = float(
            np.sqrt(
                eigenvalues[1] / eigenvalues[0]
            )
        )

        principal_axis = eigenvectors[:, 1]

        angle = float(
            np.arctan2(
                principal_axis[1],
                principal_axis[0],
            ) % np.pi
        )

        anisotropy = float(
            (eigenvalues[1] - eigenvalues[0])
            / eigenvalues.sum()
        )

        aspects.append(aspect)
        areas.append(float(region.area))
        angles.append(angle)
        anisotropies.append(anisotropy)

    aspects = np.asarray(aspects, dtype=float)
    areas = np.asarray(areas, dtype=float)
    angles = np.asarray(angles, dtype=float)
    anisotropies = np.asarray(
        anisotropies,
        dtype=float,
    )

    # Area multiplied by eigenvalue anisotropy. Near-circular
    # regions with anisotropy below 0.05 do not define orientation.
    weights = (
        areas
        * anisotropies
        * (anisotropies >= 0.05)
    )

    if weights.sum() > 1e-12:
        z = (
            np.sum(
                weights * np.exp(2j * angles)
            )
            / weights.sum()
        )

        axial_order = float(abs(z))
    else:
        z = None
        axial_order = None

    largest = (
        max(regions, key=lambda r: r.area)
        if regions
        else None
    )

    largest_aspect = None

    if (
        largest is not None
        and largest.axis_minor_length > 0
    ):
        largest_aspect = float(
            largest.axis_major_length
            / largest.axis_minor_length
        )

    return {
        "regions": len(regions),
        "area": int(total),
        "largest_region_area": (
            int(largest.area)
            if largest
            else None
        ),
        "largest_region_aspect": largest_aspect,
        "defined_aspect_area_fraction": (
            float(areas.sum() / total)
            if total
            else None
        ),
        "unweighted_aspect_mean": (
            float(aspects.mean())
            if len(aspects)
            else None
        ),
        "area_weighted_aspect": (
            float(
                np.average(
                    aspects,
                    weights=areas,
                )
            )
            if len(aspects)
            else None
        ),
        "area_weighted_aspect_p90": weighted_quantile(
            aspects,
            areas,
            0.90,
        ),
        "area_weighted_aspect_p95": weighted_quantile(
            aspects,
            areas,
            0.95,
        ),
        "area_fraction_aspect_gt3": (
            float(
                areas[aspects > 3].sum() / total
            )
            if total
            else None
        ),
        "area_fraction_aspect_gt4": (
            float(
                areas[aspects > 4].sum() / total
            )
            if total
            else None
        ),
        "axial_order": axial_order,
        "preferred_axial_angle_deg": (
            float(
                np.degrees(np.angle(z)) / 2.0 % 180.0
            )
            if z is not None and abs(z) > 1e-8
            else None
        ),
        "vertical_alignment": (
            float(-z.real)
            if z is not None
            else None
        ),
        "orientation_weight_fraction": (
            float(weights.sum() / total)
            if total
            else None
        ),
    }


def limited_gap_run(line, maxgap=2):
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
        int(
            positions[b - 1] - positions[a] + 1
        )
        for a, b in zip(
            splits[:-1],
            splits[1:],
        )
    )


def describe(mask):
    a = np.asarray(mask, dtype=bool)

    if a.ndim != 2:
        raise ValueError(
            "Expected a two-dimensional finite mask"
        )

    labels, n = ndi.label(a)
    regions = regionprops(labels)

    edge = (
        set(
            np.unique(
                np.r_[
                    labels[0],
                    labels[-1],
                    labels[:, 0],
                    labels[:, -1],
                ]
            )
        )
        - {0}
    )

    complete = [
        region
        for region in regions
        if region.label not in edge
    ]

    centers = np.asarray(
        [r.centroid for r in complete],
        dtype=float,
    )

    nearest_neighbors = []

    if len(centers) > 1:
        distances = cdist(
            centers,
            centers,
        )

        np.fill_diagonal(
            distances,
            np.inf,
        )

        nearest_neighbors = distances.min(
            axis=1
        )

    output = {
        "complete": region_shapes(complete),
        "all_observed": region_shapes(regions),
        "boundary_censored_regions": len(edge),
        "correlation": {},
        "strips": {},
        "gap_dilation": {},
        "nearest_neighbor_mean_px": (
            float(np.mean(nearest_neighbors))
            if len(nearest_neighbors)
            else None
        ),
        "nearest_neighbor_cv": (
            float(
                np.std(nearest_neighbors)
                / np.mean(nearest_neighbors)
            )
            if len(nearest_neighbors)
            and np.mean(nearest_neighbors) > 0
            else None
        ),
        "interface_density": float(
            (
                np.count_nonzero(
                    a[1:] != a[:-1]
                )
                + np.count_nonzero(
                    a[:, 1:] != a[:, :-1]
                )
            )
            / a.size
        ),
    }

    for lag in LAGS:
        if lag >= min(a.shape):
            continue

        sx = directional_s2(a, lag, 1)
        sy = directional_s2(a, lag, 0)

        output["correlation"][str(lag)] = {
            "x": sx,
            "y": sy,
            "y_minus_x": sy - sx,
        }

    differences = [
        abs(value["y_minus_x"])
        for lag, value in output["correlation"].items()
        if int(lag) >= 16
    ]

    output["long_range_abs_S2_difference"] = (
        float(np.mean(differences))
        if differences
        else None
    )

    for width in WIDTHS:
        if width > min(a.shape):
            continue

        kernel = np.ones(width) / width

        columns = np.convolve(
            a.mean(axis=0),
            kernel,
            mode="valid",
        )

        rows = np.convolve(
            a.mean(axis=1),
            kernel,
            mode="valid",
        )

        output["strips"][str(width)] = {
            "column_std": float(columns.std()),
            "row_std": float(rows.std()),
            "column_max": float(columns.max()),
            "row_max": float(rows.max()),
            "column_fraction_ge08": float(
                np.mean(columns >= 0.8)
            ),
            "row_fraction_ge08": float(
                np.mean(rows >= 0.8)
            ),
        }

    # Diagnostic dilation only. The native reinforcement mask
    # is never modified by these operations.
    for radius in (1, 2):
        yy, xx = np.mgrid[
            -radius:radius + 1,
            -radius:radius + 1,
        ]

        disk = (
            xx * xx + yy * yy
            <= radius * radius
        )

        dilated = ndi.binary_dilation(
            a,
            structure=disk,
            border_value=0,
        )

        output["gap_dilation"][str(radius)] = {
            **topology(dilated, 2),
            "fraction": float(dilated.mean()),
        }

    output["limited_gap_run_y"] = (
        max(
            limited_gap_run(a[:, i])
            for i in range(a.shape[1])
        )
        / a.shape[0]
    )

    output["limited_gap_run_x"] = (
        max(
            limited_gap_run(a[i])
            for i in range(a.shape[0])
        )
        / a.shape[1]
    )

    return output


def flattened(description):
    result = {}

    for group in (
        "complete",
        "all_observed",
    ):
        for key, value in description[group].items():
            if key != "preferred_axial_angle_deg":
                result[f"{group}.{key}"] = value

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


def _structural_ok(array):
    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if not (
        np.any(array == 1)
        and np.any(array == 5)
        and np.all(
            (array == 1) | (array == 5)
        )
    ):
        return False

    reinforcement = array == 5

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        return False

    if int((array == 1).sum()) != TARGET_MATRIX:
        return False

    # Matrix connectivity and spanning.
    matrix = topology(~reinforcement, 1)

    if (
        matrix["largest_fraction"] is None
        or matrix["largest_fraction"] < 0.95
        or not matrix["spans_x"]
        or not matrix["spans_y"]
    ):
        return False

    # Reinforcement must not span under either connectivity.
    for connectivity in (1, 2):
        result = topology(
            reinforcement,
            connectivity,
        )

        if result["spans_x"] or result["spans_y"]:
            return False

        if (
            result["largest_fraction"] is None
            or result["largest_fraction"] > 0.15
        ):
            return False

        if (
            connectivity == 1
            and result["singleton_area_fraction"] > 0.001
        ):
            return False

    labels, n = ndi.label(reinforcement)
    regions = regionprops(labels)

    edge = (
        set(
            np.unique(
                np.r_[
                    labels[0],
                    labels[-1],
                    labels[:, 0],
                    labels[:, -1],
                ]
            )
        )
        - {0}
    )

    complete = [
        region
        for region in regions
        if region.label not in edge
    ]

    if not (
        40 <= len(complete) <= 75
        and 50 <= n <= 125
        and 5 <= len(edge) <= 50
    ):
        return False

    diameters = [
        region.equivalent_diameter_area
        for region in complete
    ]

    if not diameters:
        return False

    if not 12.0 <= np.mean(diameters) <= 20.0:
        return False

    aspects = [
        region.axis_major_length
        / region.axis_minor_length
        for region in complete
        if region.axis_minor_length > 0
    ]

    if (
        not aspects
        or not 1.2 <= np.mean(aspects) <= 3.0
    ):
        return False

    values = flattened(
        describe(reinforcement)
    )

    for key, (low, high) in MORPHOLOGY_BOUNDS.items():
        value = values.get(key)

        if (
            value is None
            or not np.isfinite(value)
            or not low <= value <= high
        ):
            return False

    if (
        values["gap_dilation.2.spans_x"]
        or values["gap_dilation.2.spans_y"]
    ):
        return False

    return True


def generate_microstructure(seed, parameters={}):
    """
    Generate one revised P3 stochastic microstructure.

    Parameters
    ----------
    seed : int
        Local random seed. Identical seeds reproduce identical arrays.
        Different seeds produce independently arranged inclusions.

    parameters : dict
        Empty dictionary. No additional parameters are registered.

    Returns
    -------
    numpy.ndarray
        Shape (256, 256), dtype uint8.
        Label 1: matrix-like solid.
        Label 5: provisional reinforcement-like solid.

    The reinforcement population contains exactly 20,731 pixels.
    At most eight geometry candidates are evaluated.

    No mechanical solver, empirical modulus predictor, reference
    raster, external cache, or global random state is used.
    """
    if parameters is None:
        parameters = {}

    if not isinstance(parameters, dict):
        raise TypeError(
            "parameters must be a dictionary"
        )

    if parameters:
        raise ValueError(
            "No additional generator parameters are registered"
        )

    rng = np.random.default_rng(seed)

    for _ in range(MAX_CANDIDATES):
        candidate_seed = int(
            rng.integers(
                0,
                2**63 - 1,
                dtype=np.int64,
            )
        )

        try:
            candidate = _generate_candidate(
                candidate_seed
            )
        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "No structurally feasible P3 microstructure "
        "within eight registered geometry candidates"
    )