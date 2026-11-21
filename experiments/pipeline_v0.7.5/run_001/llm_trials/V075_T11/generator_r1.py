import numpy as np
from scipy import ndimage as ndi
from scipy.special import ndtri
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from skimage.measure import regionprops


SIZE = 256
TARGET_PIXELS = 20731
MATRIX_PIXELS = 44805
N_COMPLETE = 57
D_MEAN = 15.706688295952011
D_STD = 8.893419110493891
MAX_CANDIDATES = 8

# Geometric hypotheses for the single registered revision.
# Moderate horizontal alignment is intended to reduce reinforcement
# efficiency under vertical loading without imposing artificial lanes.
# These parameters are not calibrated against mechanical measurements.
ORIENTATION_KAPPA = 0.65
ASPECT_MEDIAN = 1.65
ASPECT_LOG_STD = 0.26
CELL_CLEARANCE = 3.05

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


def _complete_diameters(rng):
    """Stratified stochastic sampling of complete-region size scales."""
    q = (
        np.arange(N_COMPLETE)
        + rng.uniform(0.15, 0.85, N_COMPLETE)
    ) / N_COMPLETE

    raw = np.exp(0.53 * ndtri(q))

    diameters = (
        D_MEAN
        + D_STD * (raw - raw.mean()) / max(raw.std(), 1e-8)
    )

    return np.clip(diameters, 5.8, 46.0)


def _sample_centers(rng, complete_d, boundary_d):
    """Disperse independent inclusion centers in a finite domain.

    Boundary centers are sampled on or just beyond the image edge.
    Interior centers use size-dependent stochastic exclusion distances.
    No regular lattice, periodic continuation or directional lane is used.
    """
    centers = []
    diameters = []
    boundary_flags = []

    n_boundary = len(boundary_d)

    sides = np.resize(np.arange(4), n_boundary)
    rng.shuffle(sides)

    for side, diameter in zip(sides, boundary_d):
        accepted = False

        for _ in range(1200):
            tangent = rng.uniform(12.0, SIZE - 12.0)
            normal = rng.uniform(-2.5, 2.5)

            if side == 0:
                x, y = tangent, normal
            elif side == 1:
                x, y = tangent, SIZE - 1 - normal
            elif side == 2:
                x, y = normal, tangent
            else:
                x, y = SIZE - 1 - normal, tangent

            point = np.array([x, y], dtype=float)

            if centers:
                distances = np.linalg.norm(
                    np.asarray(centers) - point,
                    axis=1
                )

                required = np.maximum(
                    18.0,
                    7.0 + 0.28 * (
                        diameter + np.asarray(diameters)
                    )
                )

                if np.any(distances < required):
                    continue

            centers.append(point)
            diameters.append(float(diameter))
            boundary_flags.append(True)
            accepted = True
            break

        if not accepted:
            raise RuntimeError(
                "Boundary-center placement exhausted"
            )

    # Place larger interior inclusion scales first to avoid systematically
    # truncating the largest objects by late spatial packing.
    for diameter in np.sort(complete_d)[::-1]:
        accepted = False

        padding = max(
            23.0,
            0.52 * float(diameter) + 7.0
        )

        for _ in range(2200):
            point = rng.uniform(
                padding,
                SIZE - 1 - padding,
                size=2
            )

            distances = np.linalg.norm(
                np.asarray(centers) - point,
                axis=1
            )

            required = np.maximum(
                13.0,
                7.0 + 0.29 * (
                    diameter + np.asarray(diameters)
                )
            )

            if np.any(distances < required):
                continue

            centers.append(point)
            diameters.append(float(diameter))
            boundary_flags.append(False)
            accepted = True
            break

        if not accepted:
            raise RuntimeError(
                "Complete-center placement exhausted"
            )

    return (
        np.asarray(centers, dtype=float),
        np.asarray(diameters, dtype=float),
        np.asarray(boundary_flags, dtype=bool)
    )


def _shape_parameters(rng, diameters, boundary_flags):
    """Sample anisotropic, irregular star-convex inclusion geometries."""
    shapes = []

    for diameter, boundary in zip(diameters, boundary_flags):
        aspect = np.clip(
            rng.lognormal(
                np.log(ASPECT_MEDIAN),
                ASPECT_LOG_STD
            ),
            1.08,
            2.85
        )

        # Axial von Mises sampling, with angles modulo pi.
        # The weak horizontal preference remains stochastic.
        if boundary:
            theta = rng.uniform(-np.pi / 2, np.pi / 2)
        else:
            theta = 0.5 * rng.vonmises(
                0.0,
                ORIENTATION_KAPPA
            )

        a = 0.5 * diameter * np.sqrt(aspect)
        b = 0.5 * diameter / np.sqrt(aspect)

        n_vertices = int(rng.integers(12, 21))

        radii = np.clip(
            1.0 + rng.normal(0.0, 0.17, n_vertices),
            0.62,
            1.42
        )

        # Occasional angular indentations reproduce irregular
        # dispersed-inclusion outlines without coordinate tracing.
        if diameter > 13 and rng.random() < 0.48:
            count = int(rng.integers(1, 3))

            for _ in range(count):
                j = int(rng.integers(n_vertices))
                radii[j] *= rng.uniform(0.68, 0.88)

        shapes.append(
            (
                float(a),
                float(b),
                float(theta),
                float(rng.uniform(-np.pi, np.pi)),
                radii
            )
        )

    return shapes


def _candidate(rng):
    """Construct an exact-composition stochastic inclusion realization.

    Each inclusion has an independently sampled location, size, aspect,
    orientation and angular outline. Finite Voronoi ownership prevents
    overlapping regions. A local inset near neighboring ownership
    boundaries maintains matrix passages without prescribed lanes.

    The exact pixel count is selected from continuous procedural
    inclusion scores, rather than repaired after rasterization.
    """
    n_boundary = int(rng.integers(19, 22))

    complete_d = _complete_diameters(rng)

    boundary_d = np.clip(
        rng.lognormal(
            np.log(25.5),
            0.22,
            n_boundary
        ),
        14.0,
        37.0
    )

    centers, diameters, boundary_flags = _sample_centers(
        rng,
        complete_d,
        boundary_d
    )

    shapes = _shape_parameters(
        rng,
        diameters,
        boundary_flags
    )

    yy, xx = np.indices((SIZE, SIZE))

    points = np.column_stack(
        (xx.ravel(), yy.ravel())
    ).astype(float)

    tree = cKDTree(centers)

    owners = tree.query(points, k=1)[1]

    scores = np.full(
        SIZE * SIZE,
        -np.inf,
        dtype=float
    )

    n_sites = len(centers)

    for i in range(n_sites):
        indices = np.flatnonzero(owners == i)

        if indices.size == 0:
            raise RuntimeError(
                "An inclusion has an empty spatial cell"
            )

        p = points[indices]
        center = centers[i]

        others = np.arange(n_sites) != i
        other_centers = centers[others]

        vectors = other_centers - center
        lengths = np.linalg.norm(vectors, axis=1)

        normals = vectors / lengths[:, None]

        midpoints = 0.5 * (
            other_centers + center
        )

        offsets = np.sum(
            midpoints * normals,
            axis=1
        )

        # Exact distances to all competing-site bisectors,
        # rather than a fixed raster corridor or a periodic metric.
        margins = np.min(
            offsets[None, :] - p @ normals.T,
            axis=1
        )

        eligible = margins >= CELL_CLEARANCE

        if not np.any(eligible):
            raise RuntimeError(
                "An inclusion has no admissible interior pixels"
            )

        indices = indices[eligible]
        p = p[eligible]

        a, b, theta, phase, radii = shapes[i]

        dx = p[:, 0] - center[0]
        dy = p[:, 1] - center[1]

        ct = np.cos(theta)
        st = np.sin(theta)

        u = dx * ct + dy * st
        v = -dx * st + dy * ct

        phi = (
            (np.arctan2(v, u) - phase + np.pi)
            % (2 * np.pi)
        ) - np.pi

        n_vertices = len(radii)

        angular_nodes = np.linspace(
            -np.pi,
            np.pi,
            n_vertices,
            endpoint=False
        )

        radial_profile = np.interp(
            phi,
            np.r_[angular_nodes, np.pi],
            np.r_[radii, radii[0]]
        )

        radial_distance = np.hypot(
            u / a,
            v / b
        )

        # A monotone radial score yields irregular, approximately
        # star-convex objects at a shared area-selection threshold.
        scores[indices] = (
            -radial_distance / radial_profile
        )

    valid_count = int(np.isfinite(scores).sum())

    if valid_count < TARGET_PIXELS:
        raise RuntimeError(
            "Insufficient admissible pixels for exact composition"
        )

    # Selecting exactly K highest-ranked procedural scores produces
    # precisely K reinforcement pixels without morphology-damaging
    # random pixel repair, tracing, or post-evaluator intervention.
    selected = np.argpartition(
        scores,
        scores.size - TARGET_PIXELS
    )[-TARGET_PIXELS:]

    output = np.ones(
        SIZE * SIZE,
        dtype=np.uint8
    )

    output[selected] = 5

    return output.reshape(SIZE, SIZE)


def _topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(
        2,
        connectivity
    )

    labels, n = ndi.label(
        mask,
        structure=structure
    )

    sizes = np.bincount(labels.ravel())[1:]

    if not sizes.size:
        return {
            "regions": 0,
            "largest_fraction": 0.0,
            "spans_x": False,
            "spans_y": False,
            "singleton_fraction": 0.0
        }

    def spanning(first, last):
        shared = np.intersect1d(
            np.unique(first),
            np.unique(last)
        )
        return bool(np.any(shared != 0))

    return {
        "regions": int(n),
        "largest_fraction": float(
            sizes.max() / mask.sum()
        ),
        "spans_x": spanning(
            labels[:, 0],
            labels[:, -1]
        ),
        "spans_y": spanning(
            labels[0],
            labels[-1]
        ),
        "singleton_fraction": float(
            sizes[sizes == 1].sum() / mask.sum()
        )
    }


def _weighted_quantile(values, weights, q):
    order = np.argsort(
        values,
        kind="stable"
    )

    v = values[order]
    w = weights[order]

    index = np.searchsorted(
        np.cumsum(w),
        q * np.sum(w),
        side="left"
    )

    return float(v[min(index, len(v) - 1)])


def _shape_descriptors(regions):
    """Area-weighted geometry of all observed four-connected regions.

    Coordinates use x right and y up. Orientations are axial,
    modulo 180 degrees, with area times eigenvalue anisotropy
    weights and a minimum anisotropy of 0.05.
    """
    total_area = float(sum(r.area for r in regions))

    aspects = []
    areas = []
    angles = []
    anisotropies = []

    for region in regions:
        xy = region.coords[:, [1, 0]].astype(float)

        xy[:, 1] *= -1
        xy -= xy.mean(axis=0)

        covariance = xy.T @ xy / len(xy)

        eigenvalues, eigenvectors = np.linalg.eigh(
            covariance
        )

        if eigenvalues[0] <= 1e-12:
            continue

        aspect = np.sqrt(
            eigenvalues[1] / eigenvalues[0]
        )

        direction = eigenvectors[:, 1]

        angle = (
            np.arctan2(
                direction[1],
                direction[0]
            ) % np.pi
        )

        anisotropy = (
            (eigenvalues[1] - eigenvalues[0])
            / max(eigenvalues.sum(), 1e-12)
        )

        aspects.append(float(aspect))
        areas.append(float(region.area))
        angles.append(float(angle))
        anisotropies.append(float(anisotropy))

    if not aspects or total_area <= 0:
        return None

    aspects = np.asarray(aspects)
    areas = np.asarray(areas)
    angles = np.asarray(angles)
    anisotropies = np.asarray(anisotropies)

    weights = (
        areas
        * anisotropies
        * (anisotropies >= 0.05)
    )

    if weights.sum() <= 1e-12:
        return None

    axial_vector = (
        np.sum(
            weights * np.exp(2j * angles)
        ) / weights.sum()
    )

    return {
        "area_fraction_aspect_gt3": float(
            areas[aspects > 3].sum() / total_area
        ),
        "area_fraction_aspect_gt4": float(
            areas[aspects > 4].sum() / total_area
        ),
        "area_weighted_aspect": float(
            np.average(aspects, weights=areas)
        ),
        "area_weighted_aspect_p95": _weighted_quantile(
            aspects,
            areas,
            0.95
        ),
        "axial_order": float(abs(axial_vector)),
        "defined_aspect_area_fraction": float(
            areas.sum() / total_area
        )
    }


def _limited_gap_run(line, maxgap=2):
    """Longest finite occupied run bridging gaps of at most two pixels."""
    positions = np.flatnonzero(line)

    if positions.size == 0:
        return 0

    splits = np.r_[
        0,
        np.flatnonzero(
            np.diff(positions) > maxgap + 1
        ) + 1,
        len(positions)
    ]

    return max(
        int(positions[b - 1] - positions[a] + 1)
        for a, b in zip(
            splits[:-1],
            splits[1:]
        )
    )


def _directional_s2(mask, lag, axis):
    """Finite-support two-point correlation, without periodic wrapping."""
    if lag == 0:
        return float(mask.mean())

    lo = [slice(None)] * 2
    hi = lo.copy()

    lo[axis] = slice(None, -lag)
    hi[axis] = slice(lag, None)

    return float(
        np.mean(
            mask[tuple(lo)]
            & mask[tuple(hi)]
        )
    )


def _descriptor_values(mask, regions, complete):
    """Calculate the complete frozen hard-descriptor set."""
    values = {}

    shapes = _shape_descriptors(regions)

    if shapes is None:
        return None

    for key, value in shapes.items():
        values[f"all_observed.{key}"] = value

    centers = np.asarray(
        [r.centroid for r in complete],
        dtype=float
    )

    if len(centers) < 2:
        return None

    distances = cdist(centers, centers)
    np.fill_diagonal(distances, np.inf)

    nn = distances.min(axis=1)

    if nn.mean() <= 0:
        return None

    values["nearest_neighbor_cv"] = float(
        nn.std() / nn.mean()
    )

    # The directional S2 difference is averaged over lags >= 16.
    differences = []

    for lag in (16, 32, 64):
        sx = _directional_s2(
            mask,
            lag,
            axis=1
        )

        sy = _directional_s2(
            mask,
            lag,
            axis=0
        )

        differences.append(abs(sy - sx))

    values["long_range_abs_S2_difference"] = float(
        np.mean(differences)
    )

    columns = mask.mean(axis=0)
    rows = mask.mean(axis=1)

    for width in (1, 8, 16, 32):
        kernel = np.ones(width) / width

        x = np.convolve(
            columns,
            kernel,
            mode="valid"
        )

        y = np.convolve(
            rows,
            kernel,
            mode="valid"
        )

        prefix = f"strips.{width}"

        values[f"{prefix}.column_max"] = float(x.max())
        values[f"{prefix}.column_std"] = float(x.std())
        values[f"{prefix}.row_max"] = float(y.max())
        values[f"{prefix}.row_std"] = float(y.std())

    values["limited_gap_run_x"] = (
        max(
            _limited_gap_run(mask[y])
            for y in range(SIZE)
        ) / SIZE
    )

    values["limited_gap_run_y"] = (
        max(
            _limited_gap_run(mask[:, x])
            for x in range(SIZE)
        ) / SIZE
    )

    yy, xx = np.mgrid[-2:3, -2:3]
    disk = xx * xx + yy * yy <= 4

    diagnostic = ndi.binary_dilation(
        mask,
        structure=disk,
        border_value=0
    )

    dilated_topology = _topology(
        diagnostic,
        connectivity=2
    )

    values["gap_dilation.2.largest_fraction"] = (
        dilated_topology["largest_fraction"]
    )

    values["gap_dilation.2.spans_x"] = (
        dilated_topology["spans_x"]
    )

    values["gap_dilation.2.spans_y"] = (
        dilated_topology["spans_y"]
    )

    return values


def _structural_ok(array):
    """Evaluate exact composition and all frozen structural constraints."""
    if not isinstance(array, np.ndarray):
        return False

    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if int(np.count_nonzero(array == 5)) != TARGET_PIXELS:
        return False

    if int(np.count_nonzero(array == 1)) != MATRIX_PIXELS:
        return False

    if not np.all((array == 1) | (array == 5)):
        return False

    reinforcement = array == 5
    matrix = ~reinforcement

    matrix_topology = _topology(
        matrix,
        connectivity=1
    )

    if matrix_topology["largest_fraction"] < 0.95:
        return False

    if not (
        matrix_topology["spans_x"]
        and matrix_topology["spans_y"]
    ):
        return False

    for connectivity in (1, 2):
        reinforcement_topology = _topology(
            reinforcement,
            connectivity=connectivity
        )

        if reinforcement_topology["spans_x"]:
            return False

        if reinforcement_topology["spans_y"]:
            return False

        if reinforcement_topology["largest_fraction"] > 0.15:
            return False

        if (
            connectivity == 1
            and reinforcement_topology["singleton_fraction"] > 0.001
        ):
            return False

    labels, n_regions = ndi.label(reinforcement)
    regions = regionprops(labels)

    edge_labels = set(
        np.unique(
            np.r_[
                labels[0],
                labels[-1],
                labels[:, 0],
                labels[:, -1]
            ]
        )
    ) - {0}

    complete = [
        region
        for region in regions
        if region.label not in edge_labels
    ]

    n_complete = len(complete)
    n_boundary = len(edge_labels)

    if not 50 <= n_regions <= 125:
        return False

    if not 40 <= n_complete <= 75:
        return False

    if not 5 <= n_boundary <= 50:
        return False

    if n_complete == 0:
        return False

    mean_diameter = float(
        np.mean(
            [
                region.equivalent_diameter_area
                for region in complete
            ]
        )
    )

    if not 12.0 <= mean_diameter <= 20.0:
        return False

    complete_aspects = [
        region.axis_major_length / region.axis_minor_length
        for region in complete
        if region.axis_minor_length > 0
    ]

    if not complete_aspects:
        return False

    mean_aspect = float(np.mean(complete_aspects))

    if not 1.2 <= mean_aspect <= 3.0:
        return False

    values = _descriptor_values(
        reinforcement,
        regions,
        complete
    )

    if values is None:
        return False

    for key, (minimum, maximum) in MORPHOLOGY_BOUNDS.items():
        value = values.get(key)

        if value is None:
            return False

        if not np.isfinite(value):
            return False

        if not minimum <= value <= maximum:
            return False

    if values["gap_dilation.2.spans_x"]:
        return False

    if values["gap_dilation.2.spans_y"]:
        return False

    return True


def generate_microstructure(seed, parameters={}):
    """Generate one independent stochastic P3 microstructure.

    Returns
    -------
    numpy.ndarray
        uint8 array with shape (256, 256):
        1 = matrix-like solid
        5 = provisional reinforcement-like solid

    The reinforcement count is exactly 20,731 pixels, with 44,805
    matrix pixels. Boundary features are clipped by the finite domain.

    Generation uses a local random stream, at most eight geometry
    candidates, and the complete frozen structural feasibility checks.

    This generator performs no mechanical simulation or mechanical
    response fitting. Its horizontal orientation preference and
    dispersion constraints are geometric hypotheses, not validated
    estimates of apparent modulus.
    """
    if parameters is None:
        parameters = {}

    if parameters != {}:
        raise ValueError(
            "The registered generator requires parameters={}"
        )

    rng = np.random.default_rng(seed)

    for _ in range(MAX_CANDIDATES):
        candidate_seed = int(
            rng.integers(0, 2**63 - 1)
        )

        candidate_rng = np.random.default_rng(
            candidate_seed
        )

        try:
            candidate = _candidate(candidate_rng)
        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "No structurally feasible P3 microstructure within "
        "eight registered geometry candidates"
    )