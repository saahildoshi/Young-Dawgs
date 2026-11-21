import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage.measure import regionprops


# ============================================================
# P3 REVISION 1
# Fixed composition, finite dispersed inclusions, moderate
# horizontal reinforcement anisotropy.
# ============================================================

SIZE = 256
NPIX = SIZE * SIZE

TARGET_REINFORCEMENT = 20731
TARGET_MATRIX = 44805

N_BOUNDARY = 20
N_COMPLETE = 60
N_PARTICLES = N_BOUNDARY + N_COMPLETE

MAX_CANDIDATES = 8

# Spatial construction.
MIN_CENTER_SEPARATION = 18.5
CELL_GAP = 6.5
INTERIOR_LOW = 27.0
INTERIOR_HIGH = 229.0

# Area allocation.
COMPLETE_AREA_FRACTION = 0.70
COMPLETE_AREA_LOG_SIGMA = 0.18
BOUNDARY_AREA_LOG_SIGMA = 0.15

# Geometry-only response-direction adjustment.
# Loading is applied vertically (image y). A moderate horizontal
# bias in elongated inclusions provides a controlled anisotropic
# geometry without creating continuous reinforcement pathways.
COMPLETE_ASPECT_MEDIAN = 1.85
COMPLETE_ASPECT_SIGMA = 0.17
BOUNDARY_ASPECT_MEDIAN = 1.60
BOUNDARY_ASPECT_SIGMA = 0.15

HORIZONTAL_ALIGNMENT_FRACTION = 0.60
HORIZONTAL_ALIGNMENT_KAPPA = 1.0

# Irregular radial boundary amplitudes.
RADIAL_AMPLITUDE_LOW = (0.055, 0.035, 0.020, 0.010)
RADIAL_AMPLITUDE_HIGH = (0.095, 0.065, 0.040, 0.025)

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


# ============================================================
# AREA ALLOCATION
# ============================================================

def _allocate_areas(total, count, rng, sigma):
    """
    Allocate an exact integer area budget among independent
    inclusions while retaining a stochastic size distribution.
    """
    weights = rng.lognormal(0.0, sigma, count)
    raw = total * weights / weights.sum()

    areas = np.floor(raw).astype(np.int64)
    remainder = int(total - areas.sum())

    if remainder:
        fractions = raw - areas
        order = np.argsort(fractions, kind="stable")[::-1]
        areas[order[:remainder]] += 1

    if int(areas.sum()) != total or np.any(areas <= 0):
        raise RuntimeError("Particle area allocation failed")

    return areas


def _particle_areas(rng):
    """
    Use 60 complete and 20 boundary-censored populations.

    The complete-region equivalent diameter is centered near
    the approximately 17.5 px development geometry. Boundary
    regions receive a separate observed-area allocation.
    """
    complete_total = int(
        round(TARGET_REINFORCEMENT * COMPLETE_AREA_FRACTION)
    )
    boundary_total = TARGET_REINFORCEMENT - complete_total

    boundary = _allocate_areas(
        boundary_total,
        N_BOUNDARY,
        rng,
        BOUNDARY_AREA_LOG_SIGMA,
    )

    complete = _allocate_areas(
        complete_total,
        N_COMPLETE,
        rng,
        COMPLETE_AREA_LOG_SIGMA,
    )

    return np.concatenate((boundary, complete))


# ============================================================
# CENTER PROCESS
# ============================================================

def _make_centers(rng):
    """
    Generate a finite, nonperiodic dispersed point configuration.

    Twenty independently positioned centers establish the
    boundary-censored population. Sixty additional centers are
    sampled through random sequential hard-core placement.

    No rows, columns, periodic wrapping, or continuous lanes
    are prescribed.
    """
    centers = []

    base_positions = np.linspace(25.0, 231.0, 5)

    for side in range(4):
        for base in base_positions:
            position = base + rng.uniform(-4.0, 4.0)
            offset = rng.uniform(4.8, 5.3)

            if side == 0:
                point = (position, offset)

            elif side == 1:
                point = (position, SIZE - 1.0 - offset)

            elif side == 2:
                point = (offset, position)

            else:
                point = (SIZE - 1.0 - offset, position)

            centers.append(point)

    centers = np.asarray(centers, dtype=float)
    minimum_squared = MIN_CENTER_SEPARATION ** 2

    for _ in range(N_COMPLETE):
        accepted = False

        for _attempt in range(2000):
            point = rng.uniform(
                INTERIOR_LOW,
                INTERIOR_HIGH,
                size=2,
            )

            difference = centers - point
            squared_distances = np.einsum(
                "ij,ij->i",
                difference,
                difference,
            )

            if np.all(squared_distances >= minimum_squared):
                centers = np.vstack((centers, point))
                accepted = True
                break

        if not accepted:
            raise RuntimeError(
                "Interior center placement exhausted"
            )

    if centers.shape != (N_PARTICLES, 2):
        raise RuntimeError("Incorrect particle center population")

    return centers


# ============================================================
# PARTICLE GEOMETRY
# ============================================================

def _particle_parameters(rng):
    """
    Generate particle aspect ratios, axial orientations, and
    independent multiscale radial irregularities.

    Coordinates use x right and y up.

    A modest horizontal orientation preference is used rather
    than the stronger fully aligned horizontal development
    geometry. The orientation distribution remains stochastic.
    """
    boundary_aspect = np.clip(
        rng.lognormal(
            np.log(BOUNDARY_ASPECT_MEDIAN),
            BOUNDARY_ASPECT_SIGMA,
            N_BOUNDARY,
        ),
        1.20,
        2.20,
    )

    complete_aspect = np.clip(
        rng.lognormal(
            np.log(COMPLETE_ASPECT_MEDIAN),
            COMPLETE_ASPECT_SIGMA,
            N_COMPLETE,
        ),
        1.25,
        2.65,
    )

    aspects = np.concatenate(
        (boundary_aspect, complete_aspect)
    )

    angles = rng.uniform(
        0.0,
        np.pi,
        N_PARTICLES,
    )

    aligned = (
        rng.random(N_PARTICLES)
        < HORIZONTAL_ALIGNMENT_FRACTION
    )

    n_aligned = int(aligned.sum())

    if n_aligned:
        axial_angles = rng.vonmises(
            0.0,
            HORIZONTAL_ALIGNMENT_KAPPA,
            n_aligned,
        )

        angles[aligned] = (
            0.5 * axial_angles
        ) % np.pi

    phases = rng.uniform(
        0.0,
        2.0 * np.pi,
        size=(N_PARTICLES, 4),
    )

    amplitudes = rng.uniform(
        RADIAL_AMPLITUDE_LOW,
        RADIAL_AMPLITUDE_HIGH,
        size=(N_PARTICLES, 4),
    )

    return aspects, angles, phases, amplitudes


def _radial_score(y, x, center, area, aspect, angle, phase, amplitude):
    """
    Continuous irregular elliptical radial score.

    The equivalent-area radius sets the nominal feature scale.
    Angular harmonics introduce irregular boundaries and
    multiscale lobes without creating artificial branches.
    """
    dx = x - center[1]
    dy = center[0] - y

    ca = np.cos(angle)
    sa = np.sin(angle)

    u = ca * dx + sa * dy
    v = -sa * dx + ca * dy

    radial_distance = np.sqrt(
        u * u / aspect + v * v * aspect
    )

    theta = np.arctan2(v, u)

    wave = (
        1.0
        + amplitude[0] * np.sin(3.0 * theta + phase[0])
        + amplitude[1] * np.sin(5.0 * theta + phase[1])
        + amplitude[2] * np.cos(8.0 * theta + phase[2])
        + amplitude[3] * np.sin(11.0 * theta + phase[3])
    )

    equivalent_radius = np.sqrt(area / np.pi)

    return equivalent_radius * wave - radial_distance


# ============================================================
# GEOMETRY CONSTRUCTION
# ============================================================

def _generate_candidate(rng):
    """
    Construct one complete stochastic geometry candidate.

    Each inclusion receives an exact integer area budget.
    Pixels are assigned to their nearest center, with a finite
    Voronoi guard band separating neighboring inclusions.

    Exact composition is therefore part of native geometry
    construction. No isolated-pixel correction, post-generation
    repair, or evaluator modification is used.
    """
    centers = _make_centers(rng)
    areas = _particle_areas(rng)

    aspects, angles, phases, amplitudes = (
        _particle_parameters(rng)
    )

    yy, xx = np.indices((SIZE, SIZE))

    points = np.column_stack(
        (yy.ravel(), xx.ravel())
    )

    tree = cKDTree(centers)

    distances, owners = tree.query(
        points,
        k=2,
    )

    nearest = owners[:, 0]
    separation_margin = distances[:, 1] - distances[:, 0]

    eligible = separation_margin >= CELL_GAP

    mask_flat = np.zeros(NPIX, dtype=bool)
    selected_by_particle = []

    for i in range(N_PARTICLES):
        indices = np.flatnonzero(
            eligible & (nearest == i)
        )

        target_area = int(areas[i])

        if len(indices) < target_area:
            raise RuntimeError(
                "Insufficient available area in particle cell"
            )

        y = indices // SIZE
        x = indices % SIZE

        scores = _radial_score(
            y,
            x,
            centers[i],
            target_area,
            aspects[i],
            angles[i],
            phases[i],
            amplitudes[i],
        )

        if not np.all(np.isfinite(scores)):
            raise RuntimeError("Non-finite particle geometry")

        if scores.size < target_area:
            raise RuntimeError("Particle area exceeds cell capacity")

        chosen_local = np.argpartition(
            scores,
            scores.size - target_area,
        )[-target_area:]

        selected = indices[chosen_local]

        if len(selected) != target_area:
            raise RuntimeError("Particle pixel allocation failed")

        mask_flat[selected] = True
        selected_by_particle.append(selected)

    if int(mask_flat.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Exact reinforcement count failed")

    mask = mask_flat.reshape(SIZE, SIZE)

    # Verify that every intended particle remains one 4-connected
    # observed region. No merging or splitting is accepted.
    labels, count = ndi.label(mask)

    if count != N_PARTICLES:
        raise RuntimeError(
            "Particle construction produced merging or fragmentation"
        )

    label_flat = labels.ravel()

    for selected in selected_by_particle:
        component_ids = np.unique(label_flat[selected])

        if len(component_ids) != 1 or component_ids[0] == 0:
            raise RuntimeError(
                "A particle is not one connected region"
            )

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

    if len(edge_labels) != N_BOUNDARY:
        raise RuntimeError(
            "Boundary-censored population is incomplete"
        )

    if count - len(edge_labels) != N_COMPLETE:
        raise RuntimeError(
            "Complete-region population is incorrect"
        )

    return np.where(mask, 5, 1).astype(np.uint8)


# ============================================================
# TOPOLOGY
# ============================================================

def _topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(
        2,
        connectivity,
    )

    labels, count = ndi.label(
        mask,
        structure=structure,
    )

    sizes = np.bincount(labels.ravel())[1:]
    total = int(np.count_nonzero(mask))

    def spans(a, b):
        shared = (
            set(np.unique(a))
            & set(np.unique(b))
        ) - {0}

        return bool(shared)

    return {
        "regions": int(count),

        "largest_fraction": (
            float(sizes.max() / total)
            if sizes.size and total
            else None
        ),

        "spans_x": spans(
            labels[:, 0],
            labels[:, -1],
        ),

        "spans_y": spans(
            labels[0, :],
            labels[-1, :],
        ),

        "singleton_area_fraction": (
            float(sizes[sizes == 1].sum() / total)
            if sizes.size and total
            else None
        ),
    }


# ============================================================
# MORPHOLOGY DESCRIPTORS
# ============================================================

def _weighted_quantile(values, weights, q):
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)

    if not len(values) or weights.sum() <= 0:
        return None

    order = np.argsort(values, kind="stable")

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


def _region_shapes(regions):
    """
    Calculate region-shape descriptors over the supplied
    population, including boundary-censored regions.

    Orientation:
      - x right, y up
      - axial angles modulo 180 degrees
      - weights = area * eigenvalue anisotropy
      - anisotropy below 0.05 contributes zero orientation weight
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

        direction = eigenvectors[:, 1]

        angle = float(
            np.arctan2(
                direction[1],
                direction[0],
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

    orientation_weights = (
        areas
        * anisotropies
        * (anisotropies >= 0.05)
    )

    if orientation_weights.sum() > 1e-12:
        z = np.sum(
            orientation_weights
            * np.exp(2j * angles)
        ) / orientation_weights.sum()

        axial_order = float(abs(z))
        vertical_alignment = float(-z.real)

        preferred_angle = float(
            np.degrees(np.angle(z)) / 2.0 % 180.0
        )

    else:
        z = None
        axial_order = None
        vertical_alignment = None
        preferred_angle = None

    largest = (
        max(regions, key=lambda r: r.area)
        if regions else None
    )

    largest_aspect = (
        float(
            largest.axis_major_length
            / largest.axis_minor_length
        )
        if largest is not None
        and largest.axis_minor_length > 0
        else None
    )

    return {
        "regions": len(regions),
        "area": int(total),

        "largest_region_area": (
            int(largest.area)
            if largest is not None
            else None
        ),

        "largest_region_aspect": largest_aspect,

        "defined_aspect_area_fraction": (
            float(areas.sum() / total)
            if total else None
        ),

        "unweighted_aspect_mean": (
            float(aspects.mean())
            if len(aspects) else None
        ),

        "area_weighted_aspect": (
            float(np.average(aspects, weights=areas))
            if len(aspects) else None
        ),

        "area_weighted_aspect_p95": (
            _weighted_quantile(
                aspects,
                areas,
                0.95,
            )
        ),

        "area_fraction_aspect_gt3": (
            float(
                areas[aspects > 3.0].sum() / total
            )
            if total else None
        ),

        "area_fraction_aspect_gt4": (
            float(
                areas[aspects > 4.0].sum() / total
            )
            if total else None
        ),

        "axial_order": axial_order,

        "preferred_axial_angle_deg": preferred_angle,

        "vertical_alignment": vertical_alignment,

        "orientation_weight_fraction": (
            float(orientation_weights.sum() / total)
            if total else None
        ),
    }


def _directional_s2(mask, lag, axis):
    """
    Finite-window directional two-point correlation.
    No periodic wrapping.
    """
    if not 0 <= lag < mask.shape[axis]:
        raise ValueError("Lag outside finite image")

    if lag == 0:
        return float(mask.mean())

    if axis == 0:
        a = mask[:-lag, :]
        b = mask[lag:, :]

    else:
        a = mask[:, :-lag]
        b = mask[:, lag:]

    return float(np.mean(a & b))


def _limited_gap_run(line, maxgap=2):
    """
    Longest occupied span connected by gaps of at most maxgap.

    Does not wrap or extend beyond the first and last occupied
    pixels.
    """
    positions = np.flatnonzero(line)

    if not len(positions):
        return 0

    breaks = (
        np.flatnonzero(
            np.diff(positions) > maxgap + 1
        ) + 1
    )

    starts = np.r_[0, breaks]
    ends = np.r_[breaks, len(positions)]

    return max(
        int(positions[b - 1] - positions[a] + 1)
        for a, b in zip(starts, ends)
    )


def _describe(mask):
    """
    Compute complete and all-observed morphology statistics,
    finite S2 and strip statistics, and diagnostic dilation.
    """
    a = np.asarray(mask, dtype=bool)

    if a.ndim != 2:
        raise ValueError("Expected a two-dimensional mask")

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
        region
        for region in regions
        if region.label not in edge_labels
    ]

    centers = np.asarray(
        [region.centroid for region in complete],
        dtype=float,
    )

    if len(centers) > 1:
        distances = cKDTree(centers).query(
            centers,
            k=2,
        )[0][:, 1]

        nearest_mean = float(distances.mean())

        nearest_cv = (
            float(distances.std() / nearest_mean)
            if nearest_mean > 0
            else None
        )

    else:
        nearest_mean = None
        nearest_cv = None

    out = {
        "complete": _region_shapes(complete),
        "all_observed": _region_shapes(regions),
        "boundary_censored_regions": len(edge_labels),
        "nearest_neighbor_mean_px": nearest_mean,
        "nearest_neighbor_cv": nearest_cv,
        "correlation": {},
        "strips": {},
        "gap_dilation": {},
    }

    # Finite directional S2.
    for lag in LAGS:
        if lag >= min(a.shape):
            continue

        sx = _directional_s2(a, lag, 1)
        sy = _directional_s2(a, lag, 0)

        out["correlation"][str(lag)] = {
            "x": sx,
            "y": sy,
            "y_minus_x": sy - sx,
        }

    long_range = [
        abs(value["y_minus_x"])
        for key, value in out["correlation"].items()
        if int(key) >= 16
    ]

    out["long_range_abs_S2_difference"] = (
        float(np.mean(long_range))
        if long_range else None
    )

    # Finite strip averages.
    column_fraction = a.mean(axis=0)
    row_fraction = a.mean(axis=1)

    for width in WIDTHS:
        if width > min(a.shape):
            continue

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

        out["strips"][str(width)] = {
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

    # Diagnostic-only Euclidean disk dilation.
    # The native specimen is never modified.
    yy, xx = np.mgrid[-2:3, -2:3]
    disk = xx * xx + yy * yy <= 4

    dilated = ndi.binary_dilation(
        a,
        structure=disk,
        border_value=0,
    )

    dilation_topology = _topology(
        dilated,
        connectivity=2,
    )

    out["gap_dilation"]["2"] = {
        **dilation_topology,
        "fraction": float(dilated.mean()),
    }

    # Longest limited-gap runs.
    out["limited_gap_run_x"] = (
        max(_limited_gap_run(row) for row in a)
        / a.shape[1]
    )

    out["limited_gap_run_y"] = (
        max(
            _limited_gap_run(a[:, column])
            for column in range(a.shape[1])
        )
        / a.shape[0]
    )

    out["interface_density"] = float(
        (
            np.count_nonzero(a[1:, :] != a[:-1, :])
            + np.count_nonzero(a[:, 1:] != a[:, :-1])
        )
        / a.size
    )

    # Flatten the population descriptors for hard-bound checking.
    for group in ("complete", "all_observed"):
        for key, value in out[group].items():
            out[f"{group}.{key}"] = value

    for width, values in out["strips"].items():
        for key, value in values.items():
            out[f"strips.{width}.{key}"] = value

    for radius, values in out["gap_dilation"].items():
        for key, value in values.items():
            out[f"gap_dilation.{radius}.{key}"] = value

    return out


# ============================================================
# STRUCTURAL ACCEPTANCE
# ============================================================

def _structural_ok(array):
    """
    Verify the unchanged full structural and morphology envelope.

    Mechanical response is not calculated, predicted, or used
    as a candidate acceptance criterion.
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

    # Matrix must form one dominant spanning network.
    matrix_topology = _topology(
        matrix,
        connectivity=1,
    )

    if matrix_topology["largest_fraction"] is None:
        return False

    if matrix_topology["largest_fraction"] < 0.95:
        return False

    if not (
        matrix_topology["spans_x"]
        and matrix_topology["spans_y"]
    ):
        return False

    # Reinforcement must not span under either connectivity.
    for connectivity in (1, 2):
        topology = _topology(
            reinforcement,
            connectivity=connectivity,
        )

        if topology["spans_x"] or topology["spans_y"]:
            return False

        if topology["largest_fraction"] is None:
            return False

        if topology["largest_fraction"] > 0.15:
            return False

        if connectivity == 1:
            if topology["singleton_area_fraction"] > 0.001:
                return False

    # All-observed and complete region populations.
    labels, n_regions = ndi.label(reinforcement)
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

    n_boundary = len(edge_labels)

    complete = [
        region
        for region in regions
        if region.label not in edge_labels
    ]

    if not 50 <= n_regions <= 125:
        return False

    if not 5 <= n_boundary <= 50:
        return False

    if not 40 <= len(complete) <= 75:
        return False

    # Complete-region equivalent diameter.
    diameters = np.asarray(
        [
            region.equivalent_diameter_area
            for region in complete
        ],
        dtype=float,
    )

    if not len(diameters):
        return False

    if not 12.0 <= float(diameters.mean()) <= 20.0:
        return False

    # Complete-region mean aspect ratio.
    aspects = np.asarray(
        [
            region.axis_major_length
            / region.axis_minor_length
            for region in complete
            if region.axis_minor_length > 0
        ],
        dtype=float,
    )

    if not len(aspects):
        return False

    if not 1.2 <= float(aspects.mean()) <= 3.0:
        return False

    # Full morphology envelope, including every observed region.
    descriptors = _describe(reinforcement)

    for key, bounds in MORPHOLOGY_BOUNDS.items():
        value = descriptors.get(key)

        if value is None:
            return False

        if not np.isfinite(value):
            return False

        lower, upper = bounds

        if not lower <= value <= upper:
            return False

    # Two-pixel diagnostic dilation must not span either axis.
    if descriptors["gap_dilation.2.spans_x"]:
        return False

    if descriptors["gap_dilation.2.spans_y"]:
        return False

    return True


# ============================================================
# PUBLIC GENERATOR
# ============================================================

def generate_microstructure(seed, parameters={}):
    """
    Generate one revised stochastic P3 microstructure.

    Interface:
        generate_microstructure(seed, parameters={})

    Output:
        ndarray, shape (256, 256), dtype uint8

    Native labels:
        1 = matrix-like solid
        5 = provisional reinforcement-like solid

    Exact composition:
        44805 matrix pixels
        20731 reinforcement pixels

    Construction:
        - 60 complete and 20 boundary-censored inclusions
        - Irregular, moderately elongated particle geometry
        - Mild horizontal axial orientation preference
        - Finite nonperiodic spatial support
        - Explicit interparticle separation
        - Exact native particle-area allocation
        - Local seeded random number generation

    At most eight geometry candidates are constructed.

    No external solver, mechanical response, cached result,
    reference raster, or evaluator-side repair is used.
    """
    if parameters is None:
        parameters = {}

    if not isinstance(parameters, dict):
        raise TypeError("parameters must be a dictionary")

    if parameters:
        raise ValueError(
            "This registered revision uses fixed geometry parameters"
        )

    master_rng = np.random.default_rng(seed)

    for _attempt in range(MAX_CANDIDATES):
        candidate_seed = int(
            master_rng.integers(0, 2**63 - 1)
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
        "was found within eight geometry candidates"
    )