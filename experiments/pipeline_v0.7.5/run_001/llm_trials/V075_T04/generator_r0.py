import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.distance import cdist
from skimage.measure import regionprops

SIZE = 256
TARGET_REINFORCEMENT = 20731
N_INTERIOR = 58
N_PER_EDGE = 6
MIN_SITE_DISTANCE = 20.0
VORONOI_CLEARANCE = 6.2
MAX_CANDIDATES = 8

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


def _sample_sites(rng):
    """
    Stochastic hard-core point process with independently censored edge
    populations. No lattice, prescribed reinforcement paths, or lanes.
    Coordinates are continuous and boundaries are nonperiodic.

    Side identifiers:
        0: top
        1: bottom
        2: left
        3: right
       -1: interior
    """
    sites = []
    sides = []

    for side in range(4):
        spacing = (SIZE - 20.0) / N_PER_EDGE
        positions = 10.0 + (np.arange(N_PER_EDGE) + 0.5) * spacing
        positions += rng.uniform(-9.0, 9.0, N_PER_EDGE)
        positions = np.clip(positions, 12.0, SIZE - 13.0)

        depths = rng.uniform(2.5, 5.5, N_PER_EDGE)

        for t, depth in zip(positions, depths):
            if side == 0:
                x, y = t, depth
            elif side == 1:
                x, y = t, SIZE - 1.0 - depth
            elif side == 2:
                x, y = depth, t
            else:
                x, y = SIZE - 1.0 - depth, t

            sites.append((float(y), float(x)))
            sides.append(side)

    for _ in range(N_INTERIOR):
        accepted = False

        for _ in range(3500):
            y, x = rng.uniform(18.0, SIZE - 18.0, 2)
            p = np.array([y, x])

            existing = np.asarray(sites)
            distances = np.sqrt(np.sum((existing - p) ** 2, axis=1))

            if distances.min() < MIN_SITE_DISTANCE:
                continue

            sites.append((float(y), float(x)))
            sides.append(-1)
            accepted = True
            break

        if not accepted:
            raise RuntimeError("Hard-core site construction exhausted")

    return np.asarray(sites, dtype=float), np.asarray(sides, dtype=int)


def _voronoi_cores(sites):
    """
    Determine the nearest and second-nearest stochastic particle centers.

    A clearance around competing Voronoi domains prevents unintended
    coalescence, including under the diagnostic two-pixel dilation.

    No periodic distances, coordinate wrapping, or raster references.
    """
    yy, xx = np.indices((SIZE, SIZE), dtype=np.float64)

    nearest = np.full((SIZE, SIZE), np.inf)
    second = np.full((SIZE, SIZE), np.inf)
    owner = np.zeros((SIZE, SIZE), dtype=np.int16)

    for i, (cy, cx) in enumerate(sites):
        distance_squared = (yy - cy) ** 2 + (xx - cx) ** 2

        closer = distance_squared < nearest

        second = np.where(
            closer,
            nearest,
            np.minimum(second, distance_squared),
        )

        nearest = np.minimum(nearest, distance_squared)
        owner[closer] = i

    clearance = np.sqrt(second) - np.sqrt(nearest)
    available = clearance >= VORONOI_CLEARANCE

    return owner, available


def _prepare_cells(owner, available, sites, sides):
    """
    Extract the 4-connected usable component around each particle center.

    Boundary sites must have a connected path to the corresponding finite
    image boundary. Their growth seeds are selected on that boundary.
    """
    objects = ndi.find_objects(owner + 1)
    cells = []
    capacities = []

    for i, sl in enumerate(objects):
        if sl is None:
            raise RuntimeError("Missing Voronoi domain")

        y0, y1 = sl[0].start, sl[0].stop
        x0, x1 = sl[1].start, sl[1].stop

        eligible = (
            (owner[y0:y1, x0:x1] == i)
            & available[y0:y1, x0:x1]
        )

        cy, cx = sites[i]

        sy = int(np.clip(round(cy) - y0, 0, y1 - y0 - 1))
        sx = int(np.clip(round(cx) - x0, 0, x1 - x0 - 1))

        if not eligible[sy, sx]:
            coordinates = np.argwhere(eligible)

            if len(coordinates) == 0:
                raise RuntimeError("Empty particle domain")

            distance = (
                (coordinates[:, 0] + y0 - cy) ** 2
                + (coordinates[:, 1] + x0 - cx) ** 2
            )

            sy, sx = coordinates[np.argmin(distance)]

        labels, _ = ndi.label(eligible)
        center_label = labels[sy, sx]

        if center_label == 0:
            raise RuntimeError("Disconnected particle seed")

        eligible = labels == center_label

        side = int(sides[i])

        if side >= 0:
            if side == 0:
                edge_coordinates = np.argwhere(
                    eligible & (np.arange(y0, y1)[:, None] == 0)
                )
            elif side == 1:
                edge_coordinates = np.argwhere(
                    eligible & (np.arange(y0, y1)[:, None] == SIZE - 1)
                )
            elif side == 2:
                edge_coordinates = np.argwhere(
                    eligible & (np.arange(x0, x1)[None, :] == 0)
                )
            else:
                edge_coordinates = np.argwhere(
                    eligible & (np.arange(x0, x1)[None, :] == SIZE - 1)
                )

            if len(edge_coordinates) == 0:
                raise RuntimeError("Boundary cell cannot reach image edge")

            distances = (
                (edge_coordinates[:, 0] + y0 - cy) ** 2
                + (edge_coordinates[:, 1] + x0 - cx) ** 2
            )

            sy, sx = edge_coordinates[np.argmin(distances)]

        capacity = int(eligible.sum())

        if capacity < 70:
            raise RuntimeError("Insufficient connected particle capacity")

        cells.append(
            (y0, y1, x0, x1, eligible, (int(sy), int(sx)))
        )
        capacities.append(capacity)

    return cells, np.asarray(capacities, dtype=int)


def _allocate_areas(rng, capacities):
    """
    Allocate exactly 20,731 foreground sites among independent particles.

    Capacity-aware stochastic allocation avoids a post hoc phase-changing
    evaluator repair. Every allocated pixel is subsequently reached through
    connected local growth.

    The modest variation in region areas permits a broad irregular diameter
    distribution without creating one dominant reinforcement cluster.
    """
    factor = 0.84

    caps = np.minimum(
        np.floor(factor * capacities).astype(int),
        650,
    )

    if caps.sum() < TARGET_REINFORCEMENT + 1000:
        factor = 0.94
        caps = np.minimum(
            np.floor(factor * capacities).astype(int),
            650,
        )

    if caps.sum() < TARGET_REINFORCEMENT:
        raise RuntimeError("Insufficient total reinforcement capacity")

    weights = rng.lognormal(0.0, 0.34, len(capacities))
    weights = np.clip(weights, 0.50, 1.85)

    goals = np.zeros(len(capacities), dtype=int)
    remaining = TARGET_REINFORCEMENT

    for _ in range(64):
        if remaining == 0:
            return goals

        free = caps - goals
        active = free > 0

        if not np.any(active):
            break

        weighted = weights * active
        shares = remaining * weighted / weighted.sum()

        increments = np.minimum(
            free,
            np.floor(shares).astype(int),
        )

        allocated = int(increments.sum())

        if allocated:
            goals += increments
            remaining -= allocated
            continue

        fractional = shares - np.floor(shares)
        order = np.argsort(-fractional, kind="stable")

        for index in order:
            if remaining == 0:
                break

            if free[index] > 0:
                goals[index] += 1
                remaining -= 1

    if remaining:
        raise RuntimeError("Exact composition allocation exhausted")

    return goals


def _particle_energy(rng, shape, center, origin):
    """
    Random anisotropic radial potential with angular polygonal perturbations
    and short-range correlated boundary roughness.

    Growth follows this potential but retains four-connected topology.
    The resulting regions have variable polygonal outlines, blunt corners,
    indentations, and stochastic principal-axis orientations.
    """
    h, w = shape
    cy, cx = center
    y0, x0 = origin

    yy, xx = np.indices((h, w), dtype=float)
    dx = xx + x0 - cx
    dy = yy + y0 - cy

    theta = rng.uniform(0.0, np.pi)
    ct, st = np.cos(theta), np.sin(theta)

    u = ct * dx + st * dy
    v = -st * dx + ct * dy

    aspect = np.clip(
        rng.lognormal(np.log(1.52), 0.23),
        1.08,
        2.65,
    )

    radial = np.sqrt(
        u * u / aspect
        + v * v * aspect
    )

    angle = np.mod(np.arctan2(v, u), 2.0 * np.pi)

    n_vertices = int(rng.integers(9, 18))

    knots = np.linspace(
        0.0,
        2.0 * np.pi,
        n_vertices,
        endpoint=False,
    )

    perturbations = rng.normal(0.0, 0.14, n_vertices)

    if rng.random() < 0.65:
        for _ in range(int(rng.integers(1, 4))):
            j = int(rng.integers(n_vertices))
            perturbations[j] -= rng.uniform(0.12, 0.30)

    radii = np.clip(
        1.0 + perturbations,
        0.58,
        1.40,
    )

    angular_radius = np.interp(
        angle,
        np.r_[knots, 2.0 * np.pi],
        np.r_[radii, radii[0]],
    )

    radial = radial / angular_radius

    roughness = ndi.gaussian_filter(
        rng.normal(size=(h, w)),
        sigma=rng.uniform(0.85, 1.55),
        mode="reflect",
    )

    roughness /= max(float(roughness.std()), 1e-8)

    energy = (
        radial
        + rng.uniform(0.35, 0.85) * roughness
    )

    return energy


def _grow_particle(eligible, seed, target, energy):
    """
    Deterministic, energy-ordered, four-connected region growth.

    Each added pixel is adjacent by an edge to an existing particle pixel.
    Only pixels belonging to the assigned separated Voronoi core are eligible.
    The number of selected pixels is exact.
    """
    h, w = eligible.shape

    if target < 1 or target > int(eligible.sum()):
        raise RuntimeError("Invalid particle allocation")

    selected = np.zeros((h, w), dtype=bool)
    frontier = np.full((h, w), np.inf)

    sy, sx = seed

    if not eligible[sy, sx]:
        raise RuntimeError("Particle seed outside usable component")

    selected[sy, sx] = True

    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        ny, nx = sy + dy, sx + dx

        if 0 <= ny < h and 0 <= nx < w and eligible[ny, nx]:
            frontier[ny, nx] = energy[ny, nx]

    for _ in range(target - 1):
        index = int(np.argmin(frontier))

        if not np.isfinite(frontier.flat[index]):
            raise RuntimeError("Connected particle growth exhausted")

        y, x = divmod(index, w)

        frontier[y, x] = np.inf
        selected[y, x] = True

        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y + dy, x + dx

            if not (0 <= ny < h and 0 <= nx < w):
                continue

            if eligible[ny, nx] and not selected[ny, nx]:
                frontier[ny, nx] = energy[ny, nx]

    if int(selected.sum()) != target:
        raise RuntimeError("Particle growth failed exact-area condition")

    return selected


def _generate_candidate(seed):
    rng = np.random.default_rng(seed)

    sites, sides = _sample_sites(rng)

    owner, available = _voronoi_cores(sites)

    cells, capacities = _prepare_cells(
        owner,
        available,
        sites,
        sides,
    )

    areas = _allocate_areas(rng, capacities)

    reinforcement = np.zeros((SIZE, SIZE), dtype=bool)

    for i, cell in enumerate(cells):
        y0, y1, x0, x1, eligible, seed_local = cell

        energy = _particle_energy(
            rng,
            eligible.shape,
            sites[i],
            (y0, x0),
        )

        particle = _grow_particle(
            eligible,
            seed_local,
            int(areas[i]),
            energy,
        )

        region = reinforcement[y0:y1, x0:x1]

        if np.any(region & particle):
            raise RuntimeError("Unexpected particle overlap")

        region |= particle

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Candidate does not have exact composition")

    return np.where(reinforcement, 5, 1).astype(np.uint8)


def _topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(2, connectivity)
    labels, count = ndi.label(mask, structure=structure)

    sizes = np.bincount(labels.ravel())[1:]

    intersections_x = np.intersect1d(
        labels[:, 0],
        labels[:, -1],
    )

    intersections_y = np.intersect1d(
        labels[0, :],
        labels[-1, :],
    )

    return {
        "regions": int(count),
        "largest_fraction": (
            float(sizes.max() / mask.sum())
            if len(sizes) else 0.0
        ),
        "singleton_fraction": (
            float(sizes[sizes == 1].sum() / mask.sum())
            if len(sizes) else 0.0
        ),
        "spans_x": bool(np.any(intersections_x > 0)),
        "spans_y": bool(np.any(intersections_y > 0)),
    }


def _weighted_quantile(values, weights, q):
    order = np.argsort(values, kind="stable")
    values = np.asarray(values)[order]
    weights = np.asarray(weights)[order]

    if len(values) == 0 or weights.sum() <= 0:
        return None

    index = np.searchsorted(
        np.cumsum(weights),
        q * weights.sum(),
        side="left",
    )

    return float(values[min(index, len(values) - 1)])


def _all_region_shape_metrics(regions):
    aspects = []
    areas = []
    angles = []
    anisotropies = []

    total = sum(r.area for r in regions)

    if total == 0:
        return None

    for region in regions:
        xy = region.coords[:, [1, 0]].astype(float)
        xy[:, 1] *= -1.0
        xy -= xy.mean(axis=0)

        eigenvalues, eigenvectors = np.linalg.eigh(
            xy.T @ xy / len(xy)
        )

        if eigenvalues[0] <= 1e-12:
            continue

        aspect = float(
            np.sqrt(eigenvalues[1] / eigenvalues[0])
        )

        axis = eigenvectors[:, 1]

        angle = float(
            np.arctan2(axis[1], axis[0]) % np.pi
        )

        anisotropy = float(
            (eigenvalues[1] - eigenvalues[0])
            / max(eigenvalues.sum(), 1e-12)
        )

        aspects.append(aspect)
        areas.append(float(region.area))
        angles.append(angle)
        anisotropies.append(anisotropy)

    aspects = np.asarray(aspects)
    areas = np.asarray(areas)
    angles = np.asarray(angles)
    anisotropies = np.asarray(anisotropies)

    if not len(aspects):
        return None

    weights = areas * anisotropies * (anisotropies >= 0.05)

    if weights.sum() <= 1e-12:
        return None

    axial_complex = np.sum(
        weights * np.exp(2j * angles)
    ) / weights.sum()

    return {
        "defined_aspect_area_fraction": float(areas.sum() / total),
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
        "axial_order": float(abs(axial_complex)),
    }


def _limited_gap_run(line, maxgap=2):
    positions = np.flatnonzero(line)

    if not len(positions):
        return 0

    divisions = np.r_[
        0,
        np.flatnonzero(np.diff(positions) > maxgap + 1) + 1,
        len(positions),
    ]

    return max(
        int(positions[b - 1] - positions[a] + 1)
        for a, b in zip(divisions[:-1], divisions[1:])
    )


def _descriptor_metrics(mask, complete, regions):
    metrics = {}

    shape_metrics = _all_region_shape_metrics(regions)

    if shape_metrics is None:
        return None

    for key, value in shape_metrics.items():
        metrics["all_observed." + key] = value

    centers = np.asarray(
        [region.centroid for region in complete],
        dtype=float,
    )

    if len(centers) < 2:
        return None

    distances = cdist(centers, centers)
    np.fill_diagonal(distances, np.inf)

    nearest = distances.min(axis=1)

    if nearest.mean() <= 0:
        return None

    metrics["nearest_neighbor_cv"] = float(
        nearest.std() / nearest.mean()
    )

    differences = []

    for lag in (8, 16, 32, 64):
        sx = float(
            np.mean(mask[:, :-lag] & mask[:, lag:])
        )

        sy = float(
            np.mean(mask[:-lag, :] & mask[lag:, :])
        )

        if lag >= 16:
            differences.append(abs(sy - sx))

    metrics["long_range_abs_S2_difference"] = float(
        np.mean(differences)
    )

    column_fractions = mask.mean(axis=0)
    row_fractions = mask.mean(axis=1)

    for width in (1, 8, 16, 32):
        kernel = np.ones(width, dtype=float) / width

        columns = np.convolve(
            column_fractions,
            kernel,
            mode="valid",
        )

        rows = np.convolve(
            row_fractions,
            kernel,
            mode="valid",
        )

        prefix = "strips." + str(width) + "."

        metrics[prefix + "column_max"] = float(columns.max())
        metrics[prefix + "column_std"] = float(columns.std())
        metrics[prefix + "row_max"] = float(rows.max())
        metrics[prefix + "row_std"] = float(rows.std())

    metrics["limited_gap_run_x"] = (
        max(_limited_gap_run(row) for row in mask) / SIZE
    )

    metrics["limited_gap_run_y"] = (
        max(_limited_gap_run(mask[:, j]) for j in range(SIZE))
        / SIZE
    )

    yy, xx = np.mgrid[-2:3, -2:3]
    disk = xx * xx + yy * yy <= 4

    dilated = ndi.binary_dilation(
        mask,
        structure=disk,
        border_value=0,
    )

    dilation_topology = _topology(dilated, 2)

    metrics["gap_dilation.2.largest_fraction"] = (
        dilation_topology["largest_fraction"]
    )

    metrics["gap_dilation.2.spans_x"] = (
        dilation_topology["spans_x"]
    )

    metrics["gap_dilation.2.spans_y"] = (
        dilation_topology["spans_y"]
    )

    return metrics


def _structural_ok(array):
    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if int(np.count_nonzero(array == 5)) != TARGET_REINFORCEMENT:
        return False

    if not np.all((array == 1) | (array == 5)):
        return False

    reinforcement = array == 5
    matrix = ~reinforcement

    matrix_topology = _topology(matrix, 1)

    if matrix_topology["largest_fraction"] < 0.95:
        return False

    if not (
        matrix_topology["spans_x"]
        and matrix_topology["spans_y"]
    ):
        return False

    for connectivity in (1, 2):
        result = _topology(reinforcement, connectivity)

        if result["spans_x"] or result["spans_y"]:
            return False

        if result["largest_fraction"] > 0.15:
            return False

        if connectivity == 1:
            if result["singleton_fraction"] > 0.001:
                return False

    labels, number = ndi.label(reinforcement)

    if not (50 <= number <= 125):
        return False

    boundary_labels = set(
        np.unique(
            np.r_[
                labels[0, :],
                labels[-1, :],
                labels[:, 0],
                labels[:, -1],
            ]
        )
    ) - {0}

    if not (5 <= len(boundary_labels) <= 50):
        return False

    regions = regionprops(labels)

    complete = [
        region
        for region in regions
        if region.label not in boundary_labels
    ]

    if not (40 <= len(complete) <= 75):
        return False

    diameters = np.asarray(
        [r.equivalent_diameter_area for r in complete]
    )

    if not (12.0 <= diameters.mean() <= 20.0):
        return False

    complete_aspects = [
        r.axis_major_length / r.axis_minor_length
        for r in complete
        if r.axis_minor_length > 0
    ]

    if not complete_aspects:
        return False

    if not (1.2 <= np.mean(complete_aspects) <= 3.0):
        return False

    metrics = _descriptor_metrics(
        reinforcement,
        complete,
        regions,
    )

    if metrics is None:
        return False

    for key, (lower, upper) in MORPHOLOGY_BOUNDS.items():
        value = metrics.get(key)

        if value is None:
            return False

        if not np.isfinite(value):
            return False

        if not (lower <= value <= upper):
            return False

    if metrics["gap_dilation.2.spans_x"]:
        return False

    if metrics["gap_dilation.2.spans_y"]:
        return False

    return True


def generate_microstructure(seed, parameters={}):
    """
    Generate one stochastic 256x256 categorical P3 microstructure.

    Native phase labels:
        1: matrix-like solid
        5: provisional reinforcement-like solid

    The construction uses:
        - A local seeded NumPy random generator.
        - A nonperiodic, hard-core stochastic center process.
        - Explicitly edge-censored particle populations.
        - Random anisotropic, angular particle-growth potentials.
        - Four-connected region growth.
        - Capacity-aware exact-area allocation.
        - Spatial clearance preserving matrix connectivity.
        - Full finite-window feasibility checks.

    No physical length calibration or measured mechanical response is
    assumed. Geometry selection does not use an elastic solver.

    At most eight independent geometry candidates are constructed.
    Failure to satisfy all registered structural requirements is explicit.
    """
    if parameters is None:
        parameters = {}

    if parameters:
        raise ValueError(
            "This registered generator has no adjustable parameters"
        )

    rng = np.random.default_rng(seed)

    for _ in range(MAX_CANDIDATES):
        candidate_seed = int(
            rng.integers(0, 2**63)
        )

        try:
            candidate = _generate_candidate(candidate_seed)
        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "No structurally feasible microstructure within "
        "eight registered geometry candidates"
    )