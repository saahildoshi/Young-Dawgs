import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.distance import cdist
from skimage.draw import polygon
from skimage.measure import regionprops


SIZE = 256
TARGET_REINFORCEMENT = 20731
TARGET_MATRIX = 44805
TARGET_MODULUS_MPA = 1640.0

N_COMPLETE = 64
N_BOUNDARY_PER_SIDE = 5
MAX_CANDIDATES = 8

# Axial orientation hypothesis informed by the supplied controlled
# horizontal-orientation ANSYS measurements.
# Angles are sampled modulo pi, with image +x as the preferred axis.
ORIENTATION_MEAN = 0.0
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

FOUR_CONNECTED = ndi.generate_binary_structure(2, 1)
EIGHT_CONNECTED = ndi.generate_binary_structure(2, 2)


def _largest_component(mask):
    labels, n = ndi.label(mask, structure=FOUR_CONNECTED)

    if n == 0:
        return np.zeros_like(mask, dtype=bool)

    sizes = np.bincount(labels.ravel())
    sizes[0] = 0

    return labels == int(np.argmax(sizes))


def _particle(rng, area):
    """
    Generate an irregular angular inclusion.

    Radial perturbations and occasional concavities preserve dispersed,
    noncircular morphology. The axial orientation distribution is the
    principal geometric revision relative to the initial generator.
    """
    n = int(rng.integers(12, 22))

    theta = (
        np.arange(n)
        + rng.uniform(-0.23, 0.23, n)
    ) * (2.0 * np.pi / n)

    noise = rng.normal(0.0, 1.0, n)

    radial = (
        1.0
        + 0.19 * noise
        + 0.10 * np.roll(noise, 1)
    )

    radial = np.clip(radial, 0.58, 1.46)

    if area > 180 and rng.random() < 0.64:
        for _ in range(int(rng.integers(1, 3))):
            radial[int(rng.integers(n))] *= rng.uniform(
                0.59, 0.84
            )

    aspect = float(
        np.clip(
            rng.lognormal(np.log(1.48), 0.27),
            1.02,
            2.75,
        )
    )

    x = radial * np.cos(theta) * np.sqrt(aspect)
    y = radial * np.sin(theta) / np.sqrt(aspect)

    # Axial von Mises distribution: horizontal preference, with
    # substantial independent angular variation between inclusions.
    angle = float(
        rng.vonmises(
            ORIENTATION_MEAN,
            ORIENTATION_KAPPA,
        ) % np.pi
    )

    ca = np.cos(angle)
    sa = np.sin(angle)

    xr = x * ca - y * sa
    yr = x * sa + y * ca

    base_area = 0.5 * abs(
        np.sum(
            xr * np.roll(yr, -1)
            - yr * np.roll(xr, -1)
        )
    )

    scale = np.sqrt(float(area) / max(base_area, 0.01))

    mask = None

    for _ in range(3):
        xx = xr * scale
        yy = yr * scale

        xx = xx - xx.min() + 2.0
        yy = yy - yy.min() + 2.0

        height = int(np.ceil(yy.max())) + 3
        width = int(np.ceil(xx.max())) + 3

        mask = np.zeros(
            (height, width),
            dtype=bool,
        )

        rr, cc = polygon(
            yy,
            xx,
            shape=mask.shape,
        )

        mask[rr, cc] = True

        mask = _largest_component(mask)
        mask = ndi.binary_fill_holes(mask)

        scale *= np.sqrt(
            float(area) / max(int(mask.sum()), 1)
        )

    rows, cols = np.where(mask)

    if not len(rows):
        raise RuntimeError("Empty inclusion construction")

    return mask[
        rows.min():rows.max() + 1,
        cols.min():cols.max() + 1,
    ]


def _fit_particle_area(rng, original, target):
    """
    Adjust an individual inclusion to its exact integer area.

    Signed-distance ranking preserves the original geometric character.
    A bounded connected-frontier adjustment handles small rasterization
    differences without detached correction pixels.
    """
    target = int(target)

    if target < 16:
        raise RuntimeError("Particle target area too small")

    mask = np.asarray(original, dtype=bool).copy()

    for _ in range(2):
        current = int(mask.sum())

        if current <= 0:
            raise RuntimeError("Empty particle during area fitting")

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

    padding = max(
        9,
        int(np.ceil(0.35 * np.sqrt(target))),
    )

    padded = np.pad(
        mask,
        padding,
        mode="constant",
    )

    inside = ndi.distance_transform_edt(padded)
    outside = ndi.distance_transform_edt(~padded)

    score = np.where(
        padded,
        inside,
        -outside,
    )

    score += rng.uniform(
        -0.075,
        0.075,
        score.shape,
    )

    if target >= score.size:
        raise RuntimeError("Insufficient area-fitting support")

    flat = score.ravel()

    selected = np.argpartition(
        flat,
        -target,
    )[-target:]

    result = np.zeros(
        score.shape,
        dtype=bool,
    )

    result.ravel()[selected] = True

    if ndi.label(result, structure=FOUR_CONNECTED)[1] != 1:
        result = _largest_component(result)

    remaining = target - int(result.sum())

    # Every added site belongs to the four-connected frontier.
    for _ in range(16):
        if remaining == 0:
            break

        frontier = (
            ndi.binary_dilation(
                result,
                structure=FOUR_CONNECTED,
            )
            & ~result
        )

        indices = np.flatnonzero(frontier.ravel())

        if not indices.size:
            break

        count = min(remaining, indices.size)

        ranks = score.ravel()[indices]

        chosen = indices[
            np.argpartition(
                ranks,
                -count,
            )[-count:]
        ]

        result.ravel()[chosen] = True
        remaining -= count

    if remaining:
        raise RuntimeError("Connected particle area adjustment exhausted")

    if int(result.sum()) != target:
        raise RuntimeError("Particle area mismatch")

    if ndi.label(result, structure=FOUR_CONNECTED)[1] != 1:
        raise RuntimeError("Particle connectivity failure")

    rows, cols = np.where(result)

    return result[
        rows.min():rows.max() + 1,
        cols.min():cols.max() + 1,
    ]


def _make_intensity_field(rng):
    """
    Weak correlated spatial preference without imposing artificial lanes.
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


def _place_boundary(rng, canvas, shape, side, centers, field):
    """
    Place an independently generated inclusion clipped by the finite
    observation boundary.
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

        if ndi.label(
            piece,
            structure=FOUR_CONNECTED,
        )[1] != 1:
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
                y0,
                y1,
                x0,
                x1,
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
    Stochastic sequential placement with local-density balancing.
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
            y, x = best
            canvas[y:y + h, x:x + w] |= shape
            return True

    return False


def _complete_area_targets(rng, remaining):
    """
    Allocate the exact residual reinforcement area among complete regions.
    """
    q = (
        np.arange(N_COMPLETE)
        + rng.uniform(0.12, 0.88, N_COMPLETE)
    ) / N_COMPLETE

    sampled = np.exp(0.48 * np.asarray(
        [
            -2.0,
            -1.5,
            -1.0,
            -0.5,
            0.0,
            0.5,
            1.0,
            1.5,
        ]
    ).mean()) if False else None

    from scipy.special import ndtri

    sampled = np.exp(0.48 * ndtri(q))

    sampled = (
        15.7
        + 7.1
        * (sampled - sampled.mean())
        / max(float(sampled.std()), 1e-9)
    )

    sampled = np.clip(
        sampled,
        6.5,
        37.0,
    )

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
        or int(counts.sum()) != int(remaining)
    ):
        raise RuntimeError("Invalid complete-particle allocation")

    return counts


def _generate_candidate(seed):
    rng = np.random.default_rng(seed)

    canvas = np.zeros(
        (SIZE, SIZE),
        dtype=bool,
    )

    field = _make_intensity_field(rng)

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

        shape = _particle(
            rng,
            full_area,
        )

        boundary_specs.append(
            (int(side), shape)
        )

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
        raise RuntimeError(
            "Boundary population exceeds reinforcement target"
        )

    counts = _complete_area_targets(
        rng,
        remaining,
    )

    particles = []

    for area in counts:
        raw = _particle(
            rng,
            float(area),
        )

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
        if not _place_complete(
            rng,
            canvas,
            shape,
            field,
        ):
            raise RuntimeError(
                "Complete-particle packing exhausted"
            )

    if int(canvas.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError(
            "Exact reinforcement composition failure"
        )

    result = np.where(
        canvas,
        np.uint8(5),
        np.uint8(1),
    )

    return result.astype(np.uint8)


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
    total = sum(
        int(region.area)
        for region in regions
    )

    aspects = []
    areas = []
    angles = []
    anisotropies = []

    for region in regions:
        xy = region.coords[:, [1, 0]].astype(float)

        # Image coordinates: x right, y up.
        xy[:, 1] *= -1.0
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
            "largest_region_area": None,
            "largest_region_aspect": None,
            "defined_aspect_area_fraction": 0.0,
            "unweighted_aspect_mean": None,
            "area_weighted_aspect": None,
            "area_weighted_aspect_p90": None,
            "area_weighted_aspect_p95": None,
            "area_fraction_aspect_gt3": None,
            "area_fraction_aspect_gt4": None,
            "axial_order": None,
            "preferred_axial_angle_deg": None,
            "vertical_alignment": None,
            "orientation_weight_fraction": None,
        }

    # Orientation weights use area times eigenvalue anisotropy.
    # Anisotropy below 0.05 is excluded from orientation statistics.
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

        preferred_angle = float(
            np.degrees(np.angle(z)) / 2.0 % 180.0
        )

        vertical_alignment = float(-z.real)
    else:
        z = None
        axial_order = None
        preferred_angle = None
        vertical_alignment = None

    largest = max(
        regions,
        key=lambda region: region.area,
    ) if regions else None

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
        "largest_region_area": (
            int(largest.area)
            if largest is not None
            else None
        ),
        "largest_region_aspect": largest_aspect,
        "defined_aspect_area_fraction": float(
            areas.sum() / total
        ),
        "unweighted_aspect_mean": float(
            aspects.mean()
        ),
        "area_weighted_aspect": float(
            np.average(
                aspects,
                weights=areas,
            )
        ),
        "area_weighted_aspect_p90": _weighted_quantile(
            aspects,
            areas,
            0.90,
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
        "preferred_axial_angle_deg": preferred_angle,
        "vertical_alignment": vertical_alignment,
        "orientation_weight_fraction": float(
            weight_sum / total
        ),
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
    """
    Maximum occupied run bridged only across gaps of at most maxgap zeros.
    No periodic wrapping or extension beyond occupied endpoints.
    """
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

    if a.ndim != 2:
        raise ValueError("Expected a two-dimensional mask")

    labels, n = ndi.label(
        a,
        structure=FOUR_CONNECTED,
    )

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

    centers = np.asarray(
        [region.centroid for region in complete],
        dtype=float,
    )

    nearest = np.asarray([])

    if len(centers) > 1:
        distances = cdist(
            centers,
            centers,
        )

        np.fill_diagonal(
            distances,
            np.inf,
        )

        nearest = distances.min(axis=1)

    output = {
        "complete": _region_shapes(complete),
        "all_observed": _region_shapes(regions),
        "boundary_censored_regions": len(edge_labels),
        "correlation": {},
        "strips": {},
        "gap_dilation": {},
        "nearest_neighbor_mean_px": (
            float(nearest.mean())
            if len(nearest)
            else None
        ),
        "nearest_neighbor_cv": (
            float(nearest.std() / nearest.mean())
            if len(nearest) and nearest.mean() > 0
            else None
        ),
        "interface_density": float(
            (
                np.count_nonzero(a[1:] != a[:-1])
                + np.count_nonzero(a[:, 1:] != a[:, :-1])
            ) / a.size
        ),
    }

    for lag in LAGS:
        sx = _directional_s2(a, lag, 1)
        sy = _directional_s2(a, lag, 0)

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

    output["limited_gap_run_x"] = (
        max(
            _limited_gap_run(a[i])
            for i in range(a.shape[0])
        ) / a.shape[1]
    )

    output["limited_gap_run_y"] = (
        max(
            _limited_gap_run(a[:, i])
            for i in range(a.shape[1])
        ) / a.shape[0]
    )

    for radius in (1, 2):
        yy, xx = np.mgrid[
            -radius:radius + 1,
            -radius:radius + 1,
        ]

        disk = (
            xx * xx + yy * yy
        ) <= radius * radius

        dilated = ndi.binary_dilation(
            a,
            structure=disk,
            border_value=0,
        )

        output["gap_dilation"][str(radius)] = {
            **_topology(dilated, connectivity=2),
            "fraction": float(dilated.mean()),
        }

    output["complete_regions"] = len(complete)
    output["all_regions"] = int(n)

    output["complete_diameter_mean"] = (
        float(
            np.mean(
                [
                    region.equivalent_diameter_area
                    for region in complete
                ]
            )
        )
        if complete
        else None
    )

    return output


def _flattened(descriptors):
    result = {}

    for group in ("complete", "all_observed"):
        for key, value in descriptors[group].items():
            result[f"{group}.{key}"] = value

    for key in (
        "long_range_abs_S2_difference",
        "limited_gap_run_x",
        "limited_gap_run_y",
        "nearest_neighbor_cv",
        "nearest_neighbor_mean_px",
        "interface_density",
    ):
        result[key] = descriptors[key]

    for width, values in descriptors["strips"].items():
        for key in (
            "column_std",
            "row_std",
            "column_max",
            "row_max",
        ):
            result[f"strips.{width}.{key}"] = values[key]

    for radius, values in descriptors["gap_dilation"].items():
        for key in (
            "largest_fraction",
            "spans_x",
            "spans_y",
        ):
            result[f"gap_dilation.{radius}.{key}"] = values[key]

    return result


def _structural_ok(array):
    if array.shape != (SIZE, SIZE):
        return False

    if array.dtype != np.uint8:
        return False

    if set(np.unique(array)) != {1, 5}:
        return False

    reinforcement = array == 5
    matrix = array == 1

    if int(reinforcement.sum()) != TARGET_REINFORCEMENT:
        return False

    if int(matrix.sum()) != TARGET_MATRIX:
        return False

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
        topology = _topology(
            reinforcement,
            connectivity=connectivity,
        )

        if topology["spans_x"] or topology["spans_y"]:
            return False

        if topology["largest_fraction"] > 0.15:
            return False

        if (
            connectivity == 1
            and topology["singleton_area_fraction"] > 0.001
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
        5 <= descriptors["boundary_censored_regions"] <= 50
    ):
        return False

    diameter = descriptors["complete_diameter_mean"]

    if diameter is None or not 12.0 <= diameter <= 20.0:
        return False

    aspect_mean = descriptors[
        "complete"
    ]["unweighted_aspect_mean"]

    if (
        aspect_mean is None
        or not 1.2 <= aspect_mean <= 3.0
    ):
        return False

    values = _flattened(descriptors)

    for key, (lower, upper) in MORPHOLOGY_BOUNDS.items():
        value = values.get(key)

        if value is None:
            return False

        if not np.isfinite(value):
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
    Generate one stochastic P3 categorical microstructure.

    Output:
        ndarray, uint8, shape (256, 256)
        Label 1: matrix-like solid, exactly 44,805 pixels
        Label 5: provisional reinforcement-like solid,
                 exactly 20,731 pixels

    Geometry:
        Irregular dispersed inclusions.
        64 intended complete inclusions.
        20 independently generated boundary-clipped inclusions.
        Horizontal axial orientation bias, kappa=1.0.
        Finite, nonperiodic support.

    Reproducibility:
        All randomness is local to the supplied seed.
        Identical seeds reproduce identical arrays.
        Different seeds produce independent arrangements.

    Feasibility:
        At most eight geometry candidates.
        Every returned array passes the full registered structural
        and morphology envelope.
        Exhaustion raises an explicit RuntimeError.

    Mechanical limitation:
        The generator does not execute a mechanical solver, predict
        an ANSYS result, or select candidates using simulated modulus.
        The orientation change is a fixed geometric hypothesis informed
        by the supplied controlled measurements, not a claimed
        mechanical calibration.
    """
    if parameters is not None and len(parameters) != 0:
        raise ValueError(
            "Only empty generator parameters are supported"
        )

    master_rng = np.random.default_rng(seed)

    for _ in range(MAX_CANDIDATES):
        candidate_seed = int(
            master_rng.integers(
                0,
                np.iinfo(np.int64).max,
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
        "No structurally feasible microstructure found "
        "within eight registered geometry candidates"
    )