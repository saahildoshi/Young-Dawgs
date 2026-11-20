import numpy as np
from scipy import ndimage as ndi
from scipy.special import ndtri
from scipy.spatial.distance import cdist
from skimage.draw import polygon
from skimage.measure import regionprops

SIZE = 256
TARGET_REINFORCEMENT = 20731
N_COMPLETE = 64
N_BOUNDARY_PER_SIDE = 5
MAX_CANDIDATES = 8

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


def _largest_component(mask):
    labels, n = ndi.label(mask)
    if n == 0:
        return np.zeros_like(mask, dtype=bool)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return labels == np.argmax(sizes)


def _particle(rng, area):
    """
    Construct a stochastic angular inclusion from a perturbed radial polygon.

    Independent angular perturbations, concavities, eccentricities, and
    rotations produce nonidentical irregular shapes without raster templates.
    """
    n = int(rng.integers(12, 21))

    theta = (
        np.arange(n) + rng.uniform(-0.23, 0.23, n)
    ) * (2.0 * np.pi / n)

    perturbation = rng.normal(0.0, 1.0, n)

    radial = (
        1.0
        + 0.19 * perturbation
        + 0.10 * np.roll(perturbation, 1)
    )
    radial = np.clip(radial, 0.58, 1.46)

    if area > 180 and rng.random() < 0.64:
        for _ in range(int(rng.integers(1, 3))):
            j = int(rng.integers(n))
            radial[j] *= rng.uniform(0.59, 0.84)

    aspect = float(
        np.clip(
            rng.lognormal(np.log(1.48), 0.27),
            1.02,
            2.75,
        )
    )

    xx = radial * np.cos(theta) * np.sqrt(aspect)
    yy = radial * np.sin(theta) / np.sqrt(aspect)

    angle = rng.uniform(0.0, np.pi)
    ca, sa = np.cos(angle), np.sin(angle)

    x = xx * ca - yy * sa
    y = xx * sa + yy * ca

    polygon_area = 0.5 * abs(
        np.sum(x * np.roll(y, -1) - y * np.roll(x, -1))
    )

    scale = np.sqrt(float(area) / max(polygon_area, 0.01))

    x = x * scale
    y = y * scale

    x -= x.min() - 3.0
    y -= y.min() - 3.0

    height = int(np.ceil(y.max())) + 4
    width = int(np.ceil(x.max())) + 4

    mask = np.zeros((height, width), dtype=bool)

    rr, cc = polygon(y, x, shape=mask.shape)
    mask[rr, cc] = True

    mask = _largest_component(mask)
    mask = ndi.binary_fill_holes(mask)

    rows, cols = np.where(mask)

    if len(rows) == 0:
        raise RuntimeError("Empty polygon construction")

    return mask[
        rows.min():rows.max() + 1,
        cols.min():cols.max() + 1,
    ]


def _fit_particle_area(rng, original, target):
    """
    Match an individual complete inclusion to an exact integer area.

    Signed-distance ranking changes the contour rather than introducing
    detached correction pixels. A connected-frontier repair handles the
    uncommon case of an erosion separating a narrow polygonal neck.
    """
    target = int(target)

    if target < 16:
        raise RuntimeError("Inclusion area is too small")

    mask = np.asarray(original, dtype=bool).copy()

    for _ in range(2):
        current = int(mask.sum())

        if current <= 0:
            raise RuntimeError("Empty inclusion during area adjustment")

        ratio = target / current

        if 0.84 <= ratio <= 1.16:
            break

        factor = np.sqrt(ratio)

        mask = ndi.zoom(
            mask.astype(np.uint8),
            factor,
            order=0,
            mode="nearest",
        ).astype(bool)

        mask = _largest_component(mask)
        mask = ndi.binary_fill_holes(mask)

    padding = max(9, int(np.ceil(0.35 * np.sqrt(target))))

    padded = np.pad(mask, padding, mode="constant")

    inside = ndi.distance_transform_edt(padded)
    outside = ndi.distance_transform_edt(~padded)

    score = np.where(padded, inside, -outside)

    score = score + rng.uniform(
        -0.075, 0.075, score.shape
    )

    if target >= score.size:
        raise RuntimeError("Insufficient particle adjustment support")

    flat = score.ravel()

    selected = np.argpartition(flat, -target)[-target:]

    result = np.zeros(score.shape, dtype=bool)
    result.ravel()[selected] = True

    labels, n = ndi.label(result)

    if n != 1:
        result = _largest_component(result)

        remaining = target - int(result.sum())

        for _ in range(12):
            if remaining == 0:
                break

            frontier = (
                ndi.binary_dilation(result) & ~result
            )

            indices = np.flatnonzero(frontier.ravel())

            if indices.size == 0:
                break

            count = min(remaining, indices.size)

            ranks = score.ravel()[indices]

            chosen = indices[
                np.argpartition(ranks, -count)[-count:]
            ]

            result.ravel()[chosen] = True
            remaining -= count

        if remaining:
            raise RuntimeError("Connected area repair exhausted")

    if int(result.sum()) != target:
        raise RuntimeError("Particle count adjustment failed")

    if ndi.label(result)[1] != 1:
        raise RuntimeError("Particle is not 4-connected")

    rows, cols = np.where(result)

    return result[
        rows.min():rows.max() + 1,
        cols.min():cols.max() + 1,
    ]


def _make_intensity_field(rng):
    """
    Weak nonperiodic spatial variation in placement preference.

    The field does not define inclusions or impose connected reinforcement
    paths. Local occupancy repulsion counteracts large-scale clustering.
    """
    coarse = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=20.0,
        mode="reflect",
    )

    fine = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=8.0,
        mode="reflect",
    )

    coarse /= max(float(coarse.std()), 1e-9)
    fine /= max(float(fine.std()), 1e-9)

    return 0.65 * coarse + 0.35 * fine


def _insert(canvas, shape, y, x):
    h, w = shape.shape

    if (
        y < 0
        or x < 0
        or y + h > SIZE
        or x + w > SIZE
    ):
        raise RuntimeError("Invalid insertion bounds")

    canvas[y:y + h, x:x + w] |= shape


def _place_boundary(rng, canvas, shape, side, centers, field):
    """
    Place one genuinely boundary-clipped inclusion.

    The feature is constructed independently of the image boundary and
    subsequently cropped by the finite observation window.
    """
    h, w = shape.shape

    blocked = ndi.binary_dilation(
        canvas,
        structure=np.ones((3, 3), dtype=bool),
        iterations=2,
    )

    best = None
    best_score = -np.inf

    for _ in range(130):
        if side in (0, 1):
            low = w / 2.0 + 3.0
            high = SIZE - w / 2.0 - 3.0
            extent = h
        else:
            low = h / 2.0 + 3.0
            high = SIZE - h / 2.0 - 3.0
            extent = w

        if high <= low:
            continue

        center = float(rng.uniform(low, high))

        cut_low = max(1, int(np.floor(0.07 * extent)))
        cut_high = max(
            cut_low + 1,
            int(np.ceil(0.29 * extent)) + 1,
        )

        cut = int(rng.integers(cut_low, cut_high))

        if side == 0:
            x = int(round(center - w / 2.0))
            y = -cut

        elif side == 1:
            x = int(round(center - w / 2.0))
            y = SIZE - h + cut

        elif side == 2:
            x = -cut
            y = int(round(center - h / 2.0))

        else:
            x = SIZE - w + cut
            y = int(round(center - h / 2.0))

        x0 = max(0, x)
        x1 = min(SIZE, x + w)
        y0 = max(0, y)
        y1 = min(SIZE, y + h)

        if x0 >= x1 or y0 >= y1:
            continue

        piece = shape[
            y0 - y:y1 - y,
            x0 - x:x1 - x,
        ]

        observed_area = int(piece.sum())

        if observed_area < 55:
            continue

        if (
            piece.shape[0] < 4
            or piece.shape[1] < 4
        ):
            continue

        if ndi.label(piece)[1] != 1:
            continue

        if np.any(
            blocked[y0:y1, x0:x1] & piece
        ):
            continue

        if side == 0:
            touches = y0 == 0 and piece[0].any()
        elif side == 1:
            touches = y1 == SIZE and piece[-1].any()
        elif side == 2:
            touches = x0 == 0 and piece[:, 0].any()
        else:
            touches = x1 == SIZE and piece[:, -1].any()

        if not touches:
            continue

        if centers[side]:
            separation = min(
                abs(center - previous)
                for previous in centers[side]
            )
        else:
            separation = 55.0

        cy = (y0 + y1) // 2
        cx = (x0 + x1) // 2

        visible_fraction = (
            observed_area / max(int(shape.sum()), 1)
        )

        score = (
            0.025 * min(separation, 65.0)
            - 1.3 * abs(visible_fraction - 0.74)
            + 0.17 * field[cy, cx]
            + 0.45 * rng.normal()
        )

        if score > best_score:
            best_score = float(score)
            best = (
                y0, y1, x0, x1,
                piece.copy(),
                center,
            )

    if best is None:
        return 0

    y0, y1, x0, x1, piece, center = best

    canvas[y0:y1, x0:x1] |= piece
    centers[side].append(center)

    return int(piece.sum())


def _place_complete(rng, canvas, shape, field):
    """
    Random sequential placement with local-density balancing.

    The exclusion buffer prevents foreground contacts, including diagonal
    contacts. Smaller buffer levels are attempted only when necessary.
    No periodic tiling, geometric lanes, or preassigned particle grid is used.
    """
    h, w = shape.shape

    if h >= SIZE - 2 or w >= SIZE - 2:
        return False

    density = ndi.uniform_filter(
        canvas.astype(float),
        size=45,
        mode="reflect",
    )

    for separation in (3, 2, 1):
        blocked = ndi.binary_dilation(
            canvas,
            structure=np.ones((3, 3), dtype=bool),
            iterations=separation,
        )

        best = None
        best_score = -np.inf

        for _ in range(180):
            y = int(rng.integers(1, SIZE - h))
            x = int(rng.integers(1, SIZE - w))

            if np.any(
                blocked[y:y + h, x:x + w] & shape
            ):
                continue

            cy = y + h // 2
            cx = x + w // 2

            score = (
                -3.8 * density[cy, cx]
                + 0.17 * field[cy, cx]
                + 0.48 * rng.normal()
            )

            if score > best_score:
                best = (y, x)
                best_score = float(score)

        if best is not None:
            _insert(
                canvas,
                shape,
                best[0],
                best[1],
            )
            return True

    return False


def _complete_area_targets(rng, remaining):
    """
    Allocate the entire remaining phase area to complete inclusions.

    A randomized quantile sample supplies a broad diameter distribution.
    The integer allocation is exact, eliminating global raster repairs.
    """
    q = (
        np.arange(N_COMPLETE)
        + rng.uniform(0.12, 0.88, N_COMPLETE)
    ) / N_COMPLETE

    sampled = np.exp(0.48 * ndtri(q))

    sampled = (
        15.7
        + 7.1
        * (sampled - sampled.mean())
        / max(float(sampled.std()), 1e-9)
    )

    sampled = np.clip(sampled, 6.5, 37.0)

    rng.shuffle(sampled)

    weights = sampled ** 2
    weights /= weights.sum()

    fractional = remaining * weights

    counts = np.floor(fractional).astype(int)

    deficit = int(remaining - counts.sum())

    if deficit:
        order = np.argsort(
            fractional - counts,
            kind="stable",
        )

        counts[order[-deficit:]] += 1

    if (
        counts.min() < 16
        or int(counts.sum()) != remaining
    ):
        raise RuntimeError("Invalid complete-particle allocation")

    return counts


def _generate_candidate(seed):
    rng = np.random.default_rng(seed)

    canvas = np.zeros((SIZE, SIZE), dtype=bool)
    field = _make_intensity_field(rng)

    # Twenty independently generated features are clipped at finite edges.
    sides = np.repeat(
        np.arange(4),
        N_BOUNDARY_PER_SIDE,
    )

    rng.shuffle(sides)

    boundary_specs = []

    for side in sides:
        full_area = float(
            np.clip(
                rng.lognormal(np.log(390.0), 0.33),
                200.0,
                670.0,
            )
        )

        shape = _particle(rng, full_area)

        boundary_specs.append(
            (int(side), shape)
        )

    # Larger boundary features are considered first to reduce packing failures.
    boundary_specs.sort(
        key=lambda item: int(item[1].sum()),
        reverse=True,
    )

    centers = [[], [], [], []]

    for side, shape in boundary_specs:
        added = _place_boundary(
            rng,
            canvas,
            shape,
            side,
            centers,
            field,
        )

        if added == 0:
            raise RuntimeError(
                "Boundary population construction exhausted"
            )

    boundary_area = int(canvas.sum())

    remaining = TARGET_REINFORCEMENT - boundary_area

    if remaining <= 0:
        raise RuntimeError("Boundary population exceeds target area")

    counts = _complete_area_targets(
        rng,
        remaining,
    )

    particles = []

    for area in counts:
        raw = _particle(rng, float(area))

        fitted = _fit_particle_area(
            rng,
            raw,
            int(area),
        )

        particles.append(fitted)

    particles.sort(
        key=lambda mask: int(mask.sum()),
        reverse=True,
    )

    for shape in particles:
        success = _place_complete(
            rng,
            canvas,
            shape,
            field,
        )

        if not success:
            raise RuntimeError(
                "Complete-particle packing exhausted"
            )

    if int(canvas.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError(
            "Exact phase composition was not achieved"
        )

    return np.where(
        canvas,
        np.uint8(5),
        np.uint8(1),
    ).astype(np.uint8)


def _topology(mask, connectivity=1):
    mask = np.asarray(mask, dtype=bool)

    structure = ndi.generate_binary_structure(
        2,
        connectivity,
    )

    labels, n = ndi.label(
        mask,
        structure=structure,
    )

    sizes = np.bincount(labels.ravel())[1:]

    def spans(first, last):
        a = set(np.unique(first))
        b = set(np.unique(last))
        return bool((a & b) - {0})

    total = int(mask.sum())

    return {
        "regions": int(n),
        "largest_fraction": (
            float(sizes.max() / total)
            if sizes.size and total
            else 0.0
        ),
        "singleton_area_fraction": (
            float(sizes[sizes == 1].sum() / total)
            if sizes.size and total
            else 0.0
        ),
        "spans_x": spans(
            labels[:, 0],
            labels[:, -1],
        ),
        "spans_y": spans(
            labels[0],
            labels[-1],
        ),
    }


def _weighted_quantile(values, weights, q):
    values = np.asarray(values)
    weights = np.asarray(weights)

    if not values.size or weights.sum() <= 0:
        return None

    order = np.argsort(
        values,
        kind="stable",
    )

    v = values[order]
    w = weights[order]

    index = np.searchsorted(
        np.cumsum(w),
        q * w.sum(),
        side="left",
    )

    index = min(int(index), len(v) - 1)

    return float(v[index])


def _region_shapes(regions):
    total = sum(int(r.area) for r in regions)

    aspects = []
    areas = []
    angles = []
    anisotropies = []

    for region in regions:
        xy = region.coords[:, [1, 0]].astype(float)

        xy[:, 1] *= -1
        xy -= xy.mean(axis=0)

        covariance = (
            xy.T @ xy / len(xy)
        )

        values, vectors = np.linalg.eigh(covariance)

        if values[0] <= 1e-12:
            continue

        aspect = float(
            np.sqrt(values[1] / values[0])
        )

        vector = vectors[:, 1]

        angle = float(
            np.arctan2(
                vector[1],
                vector[0],
            ) % np.pi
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

    if not total or not len(aspects):
        return {
            "regions": len(regions),
            "defined_aspect_area_fraction": 0.0,
            "unweighted_aspect_mean": None,
            "area_weighted_aspect": None,
            "area_weighted_aspect_p95": None,
            "area_fraction_aspect_gt3": None,
            "area_fraction_aspect_gt4": None,
            "axial_order": None,
        }

    orientation_weights = (
        areas
        * anisotropies
        * (anisotropies >= 0.05)
    )

    weight_sum = float(orientation_weights.sum())

    if weight_sum > 1e-12:
        z = (
            np.sum(
                orientation_weights
                * np.exp(2j * angles)
            )
            / weight_sum
        )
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

    first = [slice(None), slice(None)]
    second = [slice(None), slice(None)]

    first[axis] = slice(None, -lag)
    second[axis] = slice(lag, None)

    return float(
        np.mean(
            mask[tuple(first)]
            & mask[tuple(second)]
        )
    )


def _limited_gap_run(line, maxgap=2):
    positions = np.flatnonzero(line)

    if positions.size == 0:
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
            positions[b - 1]
            - positions[a]
            + 1
        )
        for a, b in zip(
            splits[:-1],
            splits[1:],
        )
    )


def _describe(mask):
    a = np.asarray(mask, dtype=bool)

    labels, n = ndi.label(a)
    regions = regionprops(labels)

    edge_labels = (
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
        if region.label not in edge_labels
    ]

    output = {}

    for name, population in (
        ("complete", complete),
        ("all_observed", regions),
    ):
        shapes = _region_shapes(population)

        for key, value in shapes.items():
            output[f"{name}.{key}"] = value

    centers = np.asarray(
        [r.centroid for r in complete],
        dtype=float,
    )

    if len(centers) > 1:
        distances = cdist(centers, centers)
        np.fill_diagonal(distances, np.inf)

        nearest = distances.min(axis=1)

        output["nearest_neighbor_cv"] = float(
            nearest.std() / nearest.mean()
        )
    else:
        output["nearest_neighbor_cv"] = None

    differences = []

    for lag in LAGS:
        sx = _directional_s2(a, lag, 1)
        sy = _directional_s2(a, lag, 0)

        if lag >= 16:
            differences.append(abs(sy - sx))

    output["long_range_abs_S2_difference"] = float(
        np.mean(differences)
    )

    column_fraction = a.mean(axis=0)
    row_fraction = a.mean(axis=1)

    for width in WIDTHS:
        kernel = np.ones(width) / width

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

        output[
            f"strips.{width}.column_std"
        ] = float(columns.std())

        output[
            f"strips.{width}.column_max"
        ] = float(columns.max())

        output[
            f"strips.{width}.row_std"
        ] = float(rows.std())

        output[
            f"strips.{width}.row_max"
        ] = float(rows.max())

    output["limited_gap_run_x"] = (
        max(
            _limited_gap_run(a[i])
            for i in range(SIZE)
        )
        / SIZE
    )

    output["limited_gap_run_y"] = (
        max(
            _limited_gap_run(a[:, i])
            for i in range(SIZE)
        )
        / SIZE
    )

    yy, xx = np.mgrid[-2:3, -2:3]

    disk = (xx * xx + yy * yy) <= 4

    dilated = ndi.binary_dilation(
        a,
        structure=disk,
        border_value=0,
    )

    dilation_topology = _topology(
        dilated,
        connectivity=2,
    )

    output["gap_dilation.2.largest_fraction"] = (
        dilation_topology["largest_fraction"]
    )

    output["gap_dilation.2.spans_x"] = (
        dilation_topology["spans_x"]
    )

    output["gap_dilation.2.spans_y"] = (
        dilation_topology["spans_y"]
    )

    output["complete_regions"] = len(complete)
    output["all_regions"] = int(n)
    output["boundary_regions"] = len(edge_labels)

    output["complete_diameter_mean"] = (
        float(
            np.mean(
                [
                    r.equivalent_diameter_area
                    for r in complete
                ]
            )
        )
        if complete
        else None
    )

    return output


def _structural_ok(array):
    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if int(np.count_nonzero(array == 5)) != TARGET_REINFORCEMENT:
        return False

    if int(np.count_nonzero(array == 1)) != (
        SIZE * SIZE - TARGET_REINFORCEMENT
    ):
        return False

    reinforcement = array == 5
    matrix = ~reinforcement

    matrix_topology = _topology(
        matrix,
        connectivity=1,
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
            connectivity=connectivity,
        )

        if (
            reinforcement_topology["spans_x"]
            or reinforcement_topology["spans_y"]
        ):
            return False

        if reinforcement_topology["largest_fraction"] > 0.15:
            return False

        if connectivity == 1:
            if (
                reinforcement_topology[
                    "singleton_area_fraction"
                ]
                > 0.001
            ):
                return False

    descriptors = _describe(reinforcement)

    if not (
        50 <= descriptors["all_regions"] <= 125
    ):
        return False

    if not (
        40 <= descriptors["complete_regions"] <= 75
    ):
        return False

    if not (
        5 <= descriptors["boundary_regions"] <= 50
    ):
        return False

    diameter_mean = descriptors[
        "complete_diameter_mean"
    ]

    if (
        diameter_mean is None
        or not 12.0 <= diameter_mean <= 20.0
    ):
        return False

    aspect_mean = descriptors[
        "complete.unweighted_aspect_mean"
    ]

    if (
        aspect_mean is None
        or not 1.2 <= aspect_mean <= 3.0
    ):
        return False

    for key, (lower, upper) in MORPHOLOGY_BOUNDS.items():
        value = descriptors.get(key)

        if value is None:
            return False

        if not np.isfinite(value):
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
    Generate a finite 256x256 categorical P3 microstructure.

    Labels:
        1: matrix-like solid
        5: provisional reinforcement-like solid

    Exactly 20,731 pixels receive label 5.

    The generator constructs independent irregular inclusions, explicitly
    clips boundary features, exactly allocates complete-inclusion areas,
    and rejects configurations violating the registered structural limits.

    All randomness is local to the supplied seed. No mechanical response
    is calculated, estimated from cached results, or used for selection.
    """
    if parameters is not None and len(parameters) != 0:
        raise ValueError(
            "This registered generator accepts empty parameters only"
        )

    master_rng = np.random.default_rng(seed)

    for _ in range(MAX_CANDIDATES):
        candidate_seed = int(
            master_rng.integers(0, 2**63)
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
        "No structurally feasible microstructure found "
        "within eight registered geometry candidates"
    )