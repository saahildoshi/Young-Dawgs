import numpy as np
from scipy import ndimage as ndi
from scipy.special import ndtri
from scipy.spatial.distance import cdist
from skimage.draw import polygon
from skimage.measure import regionprops

SIZE = 256
TARGET_PIXELS = 20731
N_COMPLETE = 57
N_BOUNDARY = 22
MAX_CANDIDATES = 8

# Axial orientation modification informed by the registered
# mechanical development measurements.
# Angles are axial: theta and theta + pi are equivalent.
ORIENTATION_MEAN = 0.0
ORIENTATION_KAPPA = 0.85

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
    "limited_gap_run_x": (0, 0.60),
    "limited_gap_run_y": (0, 0.56),
    "long_range_abs_S2_difference": (0, 0.04),
    "nearest_neighbor_cv": (0.10, 0.69),
    "strips.1.column_max": (0, 0.79),
    "strips.1.column_std": (0, 0.18),
    "strips.1.row_max": (0, 0.78),
    "strips.1.row_std": (0, 0.20),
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


def _particle(rng, area):
    """Construct an irregular angular particle with controlled axial orientation."""
    n = int(rng.integers(14, 24))
    theta = (
        np.arange(n) + rng.uniform(-0.26, 0.26, n)
    ) * (2.0 * np.pi / n)

    noise = rng.normal(0.0, 0.20, n)
    radial = np.clip(
        1.0 + noise + 0.22 * np.roll(noise, 1),
        0.55, 1.52
    )

    if area > 110 and rng.random() < 0.43:
        for _ in range(int(rng.integers(1, 3))):
            j = int(rng.integers(n))
            radial[j] *= rng.uniform(0.52, 0.78)

    aspect = np.clip(
        rng.lognormal(np.log(1.48), 0.24),
        1.04, 2.70
    )

    x = radial * np.cos(theta) * np.sqrt(aspect)
    y = radial * np.sin(theta) / np.sqrt(aspect)

    # Von Mises sampling on doubled angles produces an axial
    # distribution concentrated toward the horizontal direction.
    angle = 0.5 * rng.vonmises(
        ORIENTATION_MEAN, ORIENTATION_KAPPA
    )
    angle %= np.pi

    ca, sa = np.cos(angle), np.sin(angle)
    x, y = ca * x - sa * y, sa * x + ca * y

    base = 0.5 * abs(
        np.sum(x * np.roll(y, -1) - y * np.roll(x, -1))
    )
    scale = np.sqrt(max(area, 8.0) / max(base, 0.01))
    mask = None

    for _ in range(4):
        xx = x * scale
        yy = y * scale
        xx = xx - xx.min() + 2.0
        yy = yy - yy.min() + 2.0

        h = int(np.ceil(yy.max())) + 3
        w = int(np.ceil(xx.max())) + 3
        mask = np.zeros((h, w), dtype=bool)

        rr, cc = polygon(yy, xx, shape=mask.shape)
        mask[rr, cc] = True

        labels, count = ndi.label(mask)
        if count == 0:
            raise RuntimeError("Particle rasterization failed")

        sizes = np.bincount(labels.ravel())[1:]
        mask = labels == (1 + np.argmax(sizes))

        scale *= np.sqrt(max(area, 8.0) / max(mask.sum(), 1))

    rows, cols = np.where(mask)
    if len(rows) == 0:
        raise RuntimeError("Empty particle")

    return mask[
        rows.min():rows.max() + 1,
        cols.min():cols.max() + 1
    ]


def _place(rng, canvas, shape, field, edge=None, target=None):
    """Bounded hard-core placement on a finite, nonperiodic field."""
    h, w = shape.shape

    if h >= SIZE - 4 or w >= SIZE - 4:
        return 0

    for clearance in (4, 3):
        yy, xx = np.ogrid[
            -clearance:clearance + 1,
            -clearance:clearance + 1
        ]
        disk = xx * xx + yy * yy <= clearance * clearance
        blocked = ndi.binary_dilation(
            canvas, structure=disk, border_value=0
        )

        best = None
        best_score = -np.inf

        for _ in range(240):
            if edge is None:
                x = int(rng.integers(2, SIZE - w - 1))
                y = int(rng.integers(2, SIZE - h - 1))
            elif edge in (0, 1):
                x = int(rng.integers(
                    -(w // 4), SIZE - (3 * w // 4)
                ))
                cut = int(rng.uniform(0.08, 0.58) * h)
                y = -cut if edge == 0 else SIZE - h + cut
            else:
                y = int(rng.integers(
                    -(h // 4), SIZE - (3 * h // 4)
                ))
                cut = int(rng.uniform(0.08, 0.58) * w)
                x = -cut if edge == 2 else SIZE - w + cut

            x0, x1 = max(0, x), min(SIZE, x + w)
            y0, y1 = max(0, y), min(SIZE, y + h)

            if x0 >= x1 or y0 >= y1:
                continue

            part = shape[
                y0 - y:y1 - y,
                x0 - x:x1 - x
            ]

            if not part.any():
                continue

            if np.any(blocked[y0:y1, x0:x1] & part):
                continue

            if edge is not None:
                touches = (
                    (x0 == 0 and part[:, 0].any())
                    or (x1 == SIZE and part[:, -1].any())
                    or (y0 == 0 and part[0].any())
                    or (y1 == SIZE and part[-1].any())
                )

                if not touches:
                    continue

                if ndi.label(part)[1] != 1:
                    continue

                actual = int(part.sum())
                mismatch = abs(
                    np.log(actual / max(float(target), 1.0))
                )

                score = (
                    -7.5 * mismatch
                    + 0.15 * field[
                        (y0 + y1) // 2,
                        (x0 + x1) // 2
                    ]
                    + rng.gumbel(0.0, 0.45)
                )
            else:
                score = (
                    0.30 * field[
                        (y0 + y1) // 2,
                        (x0 + x1) // 2
                    ]
                    + rng.gumbel(0.0, 0.55)
                )

            if score > best_score:
                best_score = score
                best = (y0, y1, x0, x1, part)

        if best is not None:
            y0, y1, x0, x1, part = best
            canvas[y0:y1, x0:x1] |= part
            return int(part.sum())

    return 0


def _exact_count(canvas, rng):
    """Calibrate area through bounded local topology-preserving edits."""
    delta = TARGET_PIXELS - int(canvas.sum())

    if abs(delta) > 2048:
        raise RuntimeError("Count correction exceeds bound")

    if delta == 0:
        return canvas

    adding = delta > 0
    remaining = abs(delta)

    for _ in range(4):
        if adding:
            boundary = ndi.binary_dilation(canvas) & ~canvas
        else:
            boundary = canvas & ~ndi.binary_erosion(canvas)

        boundary[[0, -1], :] = False
        boundary[:, [0, -1]] = False

        sites = np.argwhere(boundary)
        rng.shuffle(sites)

        for y, x in sites:
            if bool(canvas[y, x]) == adding:
                continue

            patch = canvas[y - 1:y + 2, x - 1:x + 2].copy()
            patch[1, 1] = adding

            neighbors = (
                int(patch[0, 1])
                + int(patch[2, 1])
                + int(patch[1, 0])
                + int(patch[1, 2])
            )

            if not 1 <= neighbors <= 3:
                continue

            if ndi.label(patch)[1] != 1:
                continue

            if ndi.label(~patch)[1] != 1:
                continue

            canvas[y, x] = adding
            remaining -= 1

            if remaining == 0:
                return canvas

    raise RuntimeError("Topology-safe count calibration exhausted")


def _generate_candidate(seed):
    rng = np.random.default_rng(seed)
    canvas = np.zeros((SIZE, SIZE), dtype=bool)

    coarse = ndi.gaussian_filter(
        rng.normal(size=canvas.shape),
        19,
        mode="reflect"
    )
    coarse /= max(float(coarse.std()), 1e-8)

    fine = ndi.gaussian_filter(
        rng.normal(size=canvas.shape),
        7,
        mode="reflect"
    )
    fine /= max(float(fine.std()), 1e-8)

    field = coarse + 0.38 * fine

    # Distribute boundary particles across the four finite edges.
    edge_goal = float(
        rng.uniform(0.235, 0.275) * TARGET_PIXELS
    )

    weights = rng.lognormal(
        0.0, 0.40, size=N_BOUNDARY
    )
    targets = edge_goal * weights / weights.sum()

    edges = np.resize(np.arange(4), N_BOUNDARY)
    rng.shuffle(edges)

    order = np.argsort(targets)[::-1]

    for j in order:
        desired = float(targets[j])
        parent_area = desired * rng.uniform(1.50, 1.95)

        shape = _particle(rng, parent_area)

        placed = _place(
            rng,
            canvas,
            shape,
            field,
            edge=int(edges[j]),
            target=desired
        )

        if placed == 0:
            raise RuntimeError("Boundary placement exhausted")

    # Match remaining composition with complete particles.
    remaining_area = TARGET_PIXELS - int(canvas.sum())

    if not 11500 <= remaining_area <= 18000:
        raise RuntimeError("Infeasible interior area allocation")

    q = (
        np.arange(N_COMPLETE)
        + rng.uniform(0.15, 0.85, N_COMPLETE)
    ) / N_COMPLETE

    diameters = np.exp(0.42 * ndtri(q))
    diameters = np.clip(diameters, 0.48, 2.65)

    area_weights = diameters ** 2
    areas = remaining_area * area_weights / area_weights.sum()

    for j in np.argsort(areas)[::-1]:
        shape = _particle(rng, float(areas[j]))
        placed = _place(rng, canvas, shape, field)

        if placed == 0:
            raise RuntimeError("Interior placement exhausted")

    canvas = _exact_count(canvas, rng)

    return np.where(canvas, 5, 1).astype(np.uint8)


def directional_s2(a, r, axis):
    if not 0 <= r < a.shape[axis]:
        raise ValueError("Invalid finite-domain lag")

    if r == 0:
        return float(np.mean(a))

    lo = [slice(None)] * 2
    hi = lo.copy()

    lo[axis] = slice(None, -r)
    hi[axis] = slice(r, None)

    return float(np.mean(
        a[tuple(lo)].astype(float) * a[tuple(hi)]
    ))


def weighted_quantile(values, weights, q):
    values = np.asarray(values)
    weights = np.asarray(weights)

    if len(values) == 0 or weights.sum() <= 0:
        return None

    order = np.argsort(values, kind="stable")
    v = values[order]
    w = weights[order]

    index = np.searchsorted(
        np.cumsum(w),
        q * w.sum(),
        side="left"
    )

    return float(v[min(index, len(v) - 1)])


def region_shapes(regions):
    total = sum(r.area for r in regions)

    aspects = []
    areas = []
    angles = []
    anisotropies = []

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

        direction = eigenvectors[:, 1]

        aspects.append(aspect)
        areas.append(float(region.area))

        angles.append(float(
            np.arctan2(
                direction[1],
                direction[0]
            ) % np.pi
        ))

        anisotropies.append(float(
            (eigenvalues[1] - eigenvalues[0])
            / eigenvalues.sum()
        ))

    aspects = np.asarray(aspects)
    areas = np.asarray(areas)
    angles = np.asarray(angles)
    anisotropies = np.asarray(anisotropies)

    # Area multiplied by eigenvalue anisotropy.
    # Orientations with anisotropy below 0.05 are excluded.
    weights = areas * anisotropies * (anisotropies >= 0.05)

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

        "defined_aspect_area_fraction":
            float(areas.sum() / total) if total else None,

        "unweighted_aspect_mean":
            float(aspects.mean()) if len(aspects) else None,

        "area_weighted_aspect":
            float(np.average(aspects, weights=areas))
            if len(aspects) else None,

        "area_weighted_aspect_p95":
            weighted_quantile(aspects, areas, 0.95),

        "area_fraction_aspect_gt3":
            float(areas[aspects > 3].sum() / total)
            if total else None,

        "area_fraction_aspect_gt4":
            float(areas[aspects > 4].sum() / total)
            if total else None,

        "axial_order": axial_order,
    }


def topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(2, connectivity)
    labels, count = ndi.label(mask, structure)
    sizes = np.bincount(labels.ravel())[1:]

    def spans(a, b):
        return bool(
            (set(np.unique(a)) & set(np.unique(b))) - {0}
        )

    return {
        "regions": int(count),

        "largest_fraction":
            float(sizes.max() / mask.sum())
            if sizes.size else None,

        "spans_x": spans(labels[:, 0], labels[:, -1]),
        "spans_y": spans(labels[0], labels[-1]),

        "singleton_area_fraction":
            float(sizes[sizes == 1].sum() / mask.sum())
            if sizes.size else None,
    }


def limited_gap_run(line, maxgap=2):
    positions = np.flatnonzero(line)

    if len(positions) == 0:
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
        for a, b in zip(splits[:-1], splits[1:])
    )


def describe(mask):
    a = np.asarray(mask, dtype=bool)

    labels, count = ndi.label(a)
    regions = regionprops(labels)

    edge_labels = set(np.unique(np.r_[
        labels[0],
        labels[-1],
        labels[:, 0],
        labels[:, -1]
    ])) - {0}

    complete = [
        r for r in regions
        if r.label not in edge_labels
    ]

    centers = np.asarray([
        r.centroid for r in complete
    ])

    nn = []

    if len(centers) > 1:
        distances = cdist(centers, centers)
        np.fill_diagonal(distances, np.inf)
        nn = distances.min(axis=1)

    out = {
        "complete": region_shapes(complete),
        "all_observed": region_shapes(regions),

        "boundary_censored_regions": len(edge_labels),

        "nearest_neighbor_cv":
            float(np.std(nn) / np.mean(nn))
            if len(nn) and np.mean(nn) > 0 else None,

        "strips": {},
        "gap_dilation": {},
    }

    differences = []

    for lag in LAGS:
        sx = directional_s2(a, lag, 1)
        sy = directional_s2(a, lag, 0)

        if lag >= 16:
            differences.append(abs(sy - sx))

    out["long_range_abs_S2_difference"] = float(
        np.mean(differences)
    )

    column_means = a.mean(axis=0)
    row_means = a.mean(axis=1)

    for width in WIDTHS:
        kernel = np.ones(width) / width

        x = np.convolve(
            column_means,
            kernel,
            mode="valid"
        )

        y = np.convolve(
            row_means,
            kernel,
            mode="valid"
        )

        out["strips"][str(width)] = {
            "column_std": float(x.std()),
            "row_std": float(y.std()),
            "column_max": float(x.max()),
            "row_max": float(y.max()),
        }

    # Diagnostic dilation only; the mechanical specimen is unchanged.
    for radius in (1, 2):
        yy, xx = np.mgrid[
            -radius:radius + 1,
            -radius:radius + 1
        ]

        disk = xx * xx + yy * yy <= radius * radius

        dilated = ndi.binary_dilation(
            a,
            structure=disk,
            border_value=0
        )

        out["gap_dilation"][str(radius)] = topology(
            dilated, 2
        )

    out["limited_gap_run_x"] = (
        max(limited_gap_run(row) for row in a) / SIZE
    )

    out["limited_gap_run_y"] = (
        max(limited_gap_run(col) for col in a.T) / SIZE
    )

    return out


def flattened(description):
    result = {}

    for group in ("complete", "all_observed"):
        for key, value in description[group].items():
            result[f"{group}.{key}"] = value

    for key in (
        "long_range_abs_S2_difference",
        "limited_gap_run_x",
        "limited_gap_run_y",
        "nearest_neighbor_cv",
    ):
        result[key] = description[key]

    for width, row in description["strips"].items():
        for key, value in row.items():
            result[f"strips.{width}.{key}"] = value

    for radius, row in description["gap_dilation"].items():
        for key, value in row.items():
            result[f"gap_dilation.{radius}.{key}"] = value

    return result


def _structural_ok(a):
    if a.shape != (SIZE, SIZE) or a.dtype != np.uint8:
        return False

    if int(np.count_nonzero(a == 5)) != TARGET_PIXELS:
        return False

    if not np.all((a == 1) | (a == 5)):
        return False

    reinforcement = a == 5
    matrix = ~reinforcement

    # Matrix must remain a dominant 4-connected spanning phase.
    mt = topology(matrix, 1)

    if (
        mt["largest_fraction"] < 0.95
        or not mt["spans_x"]
        or not mt["spans_y"]
    ):
        return False

    # Reinforcement must not span under either connectivity.
    for connectivity in (1, 2):
        rt = topology(reinforcement, connectivity)

        if (
            rt["spans_x"]
            or rt["spans_y"]
            or rt["largest_fraction"] > 0.15
        ):
            return False

        if (
            connectivity == 1
            and rt["singleton_area_fraction"] > 0.001
        ):
            return False

    labels, count = ndi.label(reinforcement)

    if not 50 <= count <= 125:
        return False

    edge_labels = set(np.unique(np.r_[
        labels[0],
        labels[-1],
        labels[:, 0],
        labels[:, -1]
    ])) - {0}

    if not 5 <= len(edge_labels) <= 50:
        return False

    regions = regionprops(labels)

    complete = [
        r for r in regions
        if r.label not in edge_labels
    ]

    if not 40 <= len(complete) <= 75:
        return False

    diameter = np.mean([
        r.equivalent_diameter_area
        for r in complete
    ])

    aspects = [
        r.axis_major_length / r.axis_minor_length
        for r in complete
        if r.axis_minor_length > 0
    ]

    if not 12 <= diameter <= 20:
        return False

    if (
        not aspects
        or not 1.2 <= np.mean(aspects) <= 3.0
    ):
        return False

    values = flattened(describe(reinforcement))

    for key, (low, high) in MORPHOLOGY_BOUNDS.items():
        value = values.get(key)

        if value is None or not np.isfinite(value):
            return False

        if not low <= value <= high:
            return False

    if (
        values["gap_dilation.2.spans_x"]
        or values["gap_dilation.2.spans_y"]
    ):
        return False

    return True


def generate_microstructure(seed, parameters={}):
    """
    Generate a stochastic finite two-phase microstructure.

    Labels:
        1: matrix-like solid
        5: provisional reinforcement-like solid

    The revised geometry retains the original particle populations,
    boundary clipping, area fraction, spatial placement and morphology
    constraints while introducing a moderate horizontal axial
    orientation preference.

    No mechanical solver or cached mechanical response is used.

    Maximum complete geometry candidates: eight.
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
        "No structurally feasible microstructure "
        "within eight registered geometry candidates"
    )