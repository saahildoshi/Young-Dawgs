import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.distance import cdist
from scipy.special import ndtri
from skimage.draw import polygon
from skimage.measure import regionprops


SIZE = 256
TARGET_REINFORCEMENT = 20731
N_COMPLETE = 57
N_BOUNDARY = 22
COMPLETE_AREA_TARGET = 14500
MAX_CANDIDATES = 8

# Physics-informed geometric revision, not a mechanically calibrated fit.
#
# The initial generator produced feasible, isolated reinforcement regions.
# With no measured modulus supplied, the revision introduces a moderate
# horizontal orientation preference and modest additional elongation.
# For vertical compression, transverse reinforcement elongation is a
# plausible means of reducing effective vertical reinforcement efficiency
# without changing phase fractions, forming artificial matrix lanes, or
# introducing reinforcement percolation.
#
# These choices are hypotheses, not ANSYS-derived sensitivities.
# The target is 1640 MPa, not maximum effective stiffness.

ORIENTATION_KAPPA = 0.72
ORIENTATION_RANDOM_FRACTION = 0.12
ASPECT_SCALE = 1.14
TARGET_MODULUS_MPA = 1640.0

STRIP_LIMITS = {
    1: (0.79, 0.18, 0.78, 0.20),
    8: (0.74, 0.17, 0.75, 0.19),
    16: (0.71, 0.16, 0.69, 0.17),
    32: (0.64, 0.14, 0.63, 0.16),
}


def _disk(radius):
    yy, xx = np.ogrid[-radius:radius + 1, -radius:radius + 1]
    return xx * xx + yy * yy <= radius * radius


def _particle(rng, area):
    """
    Construct a stochastic irregular inclusion.

    A weak horizontal axial texture replaces the initial uniform
    orientation distribution. Particle shape and placement remain
    independent stochastic constructions.

    Axial angles are modulo pi. The preferred major-axis direction is
    horizontal, perpendicular to the prescribed vertical compression.
    """
    n = int(rng.integers(12, 21))

    theta = (
        np.arange(n) + rng.uniform(-0.24, 0.24, n)
    ) * (2.0 * np.pi / n)

    rough = rng.normal(0.0, 0.17, n)

    radial = 1.0 + rough + 0.20 * np.roll(rough, 1)
    radial = np.clip(radial, 0.64, 1.38)

    if area > 110 and rng.random() < 0.68:
        for _ in range(int(rng.integers(1, 4))):
            j = int(rng.integers(n))
            radial[j] *= rng.uniform(0.69, 0.91)

    aspect = float(
        np.clip(
            rng.lognormal(np.log(1.55), 0.245) * ASPECT_SCALE,
            1.04,
            2.95
        )
    )

    x = radial * np.cos(theta) * np.sqrt(aspect)
    y = radial * np.sin(theta) / np.sqrt(aspect)

    # Axial von Mises distribution, using doubled angles.
    # The isotropic component prevents deterministic alignment.
    if rng.random() < ORIENTATION_RANDOM_FRACTION:
        angle = rng.uniform(0.0, np.pi)
    else:
        angle = (
            0.5 * rng.vonmises(0.0, ORIENTATION_KAPPA)
        ) % np.pi

    ca = np.cos(angle)
    sa = np.sin(angle)

    x, y = ca * x - sa * y, sa * x + ca * y

    signed_area = 0.5 * np.sum(
        x * np.roll(y, -1) - y * np.roll(x, -1)
    )

    scale = np.sqrt(
        float(area) / max(abs(signed_area), 0.01)
    )

    mask = None

    for _ in range(5):
        xx = x * scale
        yy = y * scale

        xx = xx - xx.min() + 2.0
        yy = yy - yy.min() + 2.0

        h = int(np.ceil(yy.max())) + 4
        w = int(np.ceil(xx.max())) + 4

        mask = np.zeros((h, w), dtype=bool)

        rr, cc = polygon(yy, xx, shape=mask.shape)
        mask[rr, cc] = True

        if not mask.any():
            raise RuntimeError("Empty polygon rasterization")

        scale *= np.sqrt(
            float(area) / float(mask.sum())
        )

    labels, count = ndi.label(mask)

    if count != 1:
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        mask = labels == np.argmax(sizes)

    rows, cols = np.where(mask)

    if not len(rows):
        raise RuntimeError("Degenerate generated inclusion")

    return mask[
        rows.min():rows.max() + 1,
        cols.min():cols.max() + 1
    ]


def _complete_areas(rng):
    """
    Stratified stochastic inclusion-area distribution.

    The distribution retains the initial generator's region population
    and broad equivalent-diameter variability.
    """
    q = (
        np.arange(N_COMPLETE)
        + rng.uniform(0.18, 0.82, N_COMPLETE)
    ) / N_COMPLETE

    rng.shuffle(q)

    diameters = np.exp(
        np.log(14.0) + 0.48 * ndtri(q)
    )

    diameters = np.clip(diameters, 5.5, 39.0)

    weights = diameters ** 2

    areas = np.maximum(
        30.0,
        np.rint(
            COMPLETE_AREA_TARGET * weights / weights.sum()
        )
    ).astype(int)

    return sorted(areas.tolist(), reverse=True)


def _boundary_targets(rng):
    """
    Allocate observed area among independently clipped inclusions.

    All four edges receive clipped regions. These are ordinary particles
    sampled beyond the finite image, not replicated periodic features.
    """
    weights = rng.lognormal(
        0.0, 0.44, N_BOUNDARY
    )

    available = (
        TARGET_REINFORCEMENT - COMPLETE_AREA_TARGET
    )

    targets = np.maximum(
        65.0,
        np.rint(
            available * weights / weights.sum()
        )
    ).astype(int)

    edges = np.repeat(
        np.arange(4),
        (6, 6, 5, 5)
    )

    rng.shuffle(edges)

    items = list(
        zip(targets.tolist(), edges.tolist())
    )

    items.sort(
        key=lambda item: item[0],
        reverse=True
    )

    return items


def _field(rng):
    """
    Isotropic correlated placement intensity.

    No straight lanes, stripe masks, periodic templates, or load-aligned
    exclusion bands are imposed.
    """
    coarse = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=20.0,
        mode="reflect"
    )

    coarse /= max(
        float(coarse.std()), 1e-9
    )

    fine = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=7.0,
        mode="reflect"
    )

    fine /= max(
        float(fine.std()), 1e-9
    )

    return (
        0.75 * coarse
        + 0.25 * fine
    )


def _position(rng, h, w, edge):
    """Select an interior or finite-boundary-clipped placement."""
    if edge is None:
        if h >= SIZE - 4 or w >= SIZE - 4:
            return None

        y = int(
            rng.integers(2, SIZE - h - 1)
        )

        x = int(
            rng.integers(2, SIZE - w - 1)
        )

    elif edge == 0:
        if w >= SIZE - 4:
            return None

        cut = int(
            rng.integers(
                max(1, int(0.07 * h)),
                max(2, int(0.35 * h) + 1)
            )
        )

        y = -cut
        x = int(
            rng.integers(2, SIZE - w - 1)
        )

    elif edge == 1:
        if w >= SIZE - 4:
            return None

        cut = int(
            rng.integers(
                max(1, int(0.07 * h)),
                max(2, int(0.35 * h) + 1)
            )
        )

        y = SIZE - h + cut
        x = int(
            rng.integers(2, SIZE - w - 1)
        )

    elif edge == 2:
        if h >= SIZE - 4:
            return None

        cut = int(
            rng.integers(
                max(1, int(0.07 * w)),
                max(2, int(0.35 * w) + 1)
            )
        )

        x = -cut
        y = int(
            rng.integers(2, SIZE - h - 1)
        )

    else:
        if h >= SIZE - 4:
            return None

        cut = int(
            rng.integers(
                max(1, int(0.07 * w)),
                max(2, int(0.35 * w) + 1)
            )
        )

        x = SIZE - w + cut
        y = int(
            rng.integers(2, SIZE - h - 1)
        )

    return y, x


def _place(rng, canvas, shape, field, edge=None, target=None):
    """
    Select a particle placement with finite-domain exclusion.

    Four-pixel disk exclusion helps retain disconnected reinforcement
    populations under radius-two diagnostic dilation.

    The exclusion is imposed during geometric placement; the generated
    specimen itself is never dilated.
    """
    h, w = shape.shape

    blocked = ndi.binary_dilation(
        canvas,
        structure=_disk(4),
        border_value=0
    )

    crowding = ndi.uniform_filter(
        canvas.astype(float),
        size=47,
        mode="constant"
    )

    best = None
    best_score = -np.inf

    trials = (
        190 if edge is None else 150
    )

    for _ in range(trials):
        position = _position(
            rng, h, w, edge
        )

        if position is None:
            break

        y, x = position

        y0 = max(0, y)
        x0 = max(0, x)
        y1 = min(SIZE, y + h)
        x1 = min(SIZE, x + w)

        if y0 >= y1 or x0 >= x1:
            continue

        piece = shape[
            y0 - y:y1 - y,
            x0 - x:x1 - x
        ]

        observed_area = int(
            piece.sum()
        )

        if observed_area == 0:
            continue

        if np.any(
            blocked[y0:y1, x0:x1] & piece
        ):
            continue

        if edge is not None:
            if edge == 0:
                touches = (
                    y0 == 0
                    and bool(piece[0].any())
                )

            elif edge == 1:
                touches = (
                    y1 == SIZE
                    and bool(piece[-1].any())
                )

            elif edge == 2:
                touches = (
                    x0 == 0
                    and bool(piece[:, 0].any())
                )

            else:
                touches = (
                    x1 == SIZE
                    and bool(piece[:, -1].any())
                )

            if not touches:
                continue

            if observed_area < max(
                16, 0.48 * target
            ):
                continue

            if observed_area > 1.65 * target:
                continue

            if ndi.label(piece)[1] != 1:
                continue

        cy = (y0 + y1) // 2
        cx = (x0 + x1) // 2

        score = (
            0.30 * field[cy, cx]
            - 1.45 * crowding[cy, cx]
            + rng.gumbel(0.0, 0.43)
        )

        if edge is not None:
            score -= 3.8 * abs(
                np.log(
                    observed_area / float(target)
                )
            )

        if score > best_score:
            best_score = score

            best = (
                y0, y1, x0, x1,
                piece.copy()
            )

    if best is None:
        return 0

    y0, y1, x0, x1, piece = best

    canvas[y0:y1, x0:x1] |= piece

    return int(
        piece.sum()
    )


def _count_calibration(canvas, rng):
    """
    Enforce the registered exact reinforcement-pixel count.

    All modifications occur at existing inclusion interfaces.
    Additions must remain associated with exactly one inclusion and
    cannot bridge distinct nearby inclusion labels.

    Deletions preserve local foreground connectivity.

    This bounded operation is part of the generator, not an external
    evaluator correction.
    """
    canvas = canvas.copy()

    delta = (
        TARGET_REINFORCEMENT
        - int(canvas.sum())
    )

    if delta == 0:
        return canvas

    if abs(delta) > 3500:
        raise RuntimeError(
            "Initial area exceeds count adjustment capacity"
        )

    connectivity = ndi.generate_binary_structure(
        2, 1
    )

    exclusion = _disk(4)

    labels, n = ndi.label(
        canvas,
        structure=connectivity
    )

    if n < 50 or n > 125:
        raise RuntimeError(
            "Invalid inclusion population before calibration"
        )

    for _ in range(6):
        if delta == 0:
            return canvas

        adding = delta > 0

        if adding:
            frontier = (
                ndi.binary_dilation(
                    canvas,
                    structure=connectivity
                )
                & ~canvas
            )

        else:
            frontier = (
                canvas
                & ~ndi.binary_erosion(
                    canvas,
                    structure=connectivity,
                    border_value=0
                )
            )

        frontier[0, :] = False
        frontier[-1, :] = False
        frontier[:, 0] = False
        frontier[:, -1] = False

        ys, xs = np.where(frontier)

        if not len(ys):
            break

        cardinal = (
            canvas[:-2, 1:-1].astype(np.uint8)
            + canvas[2:, 1:-1].astype(np.uint8)
            + canvas[1:-1, :-2].astype(np.uint8)
            + canvas[1:-1, 2:].astype(np.uint8)
        )

        neighbors = cardinal[
            ys - 1, xs - 1
        ]

        if adding:
            preferred = neighbors >= 2
        else:
            preferred = neighbors <= 2

        order = np.concatenate((
            rng.permutation(
                np.flatnonzero(preferred)
            ),
            rng.permutation(
                np.flatnonzero(~preferred)
            )
        ))

        changed = 0

        for index in order:
            if delta == 0:
                return canvas

            y = int(ys[index])
            x = int(xs[index])

            if adding:
                if canvas[y, x]:
                    continue

                adjacent = (
                    labels[y - 1, x],
                    labels[y + 1, x],
                    labels[y, x - 1],
                    labels[y, x + 1]
                )

                adjacent = {
                    int(v)
                    for v in adjacent
                    if v != 0
                }

                if len(adjacent) != 1:
                    continue

                region_id = next(
                    iter(adjacent)
                )

                y0 = max(0, y - 4)
                y1 = min(SIZE, y + 5)
                x0 = max(0, x - 4)
                x1 = min(SIZE, x + 5)

                nearby = labels[
                    y0:y1, x0:x1
                ]

                disk_piece = exclusion[
                    y0 - y + 4:y1 - y + 4,
                    x0 - x + 4:x1 - x + 4
                ]

                foreign = (
                    (nearby != 0)
                    & (nearby != region_id)
                    & disk_piece
                )

                if np.any(foreign):
                    continue

                patch = canvas[
                    y - 1:y + 2,
                    x - 1:x + 2
                ].copy()

                patch[1, 1] = True

                if ndi.label(
                    ~patch,
                    structure=connectivity
                )[1] > 1:
                    continue

                canvas[y, x] = True
                labels[y, x] = region_id

                delta -= 1
                changed += 1

            else:
                if not canvas[y, x]:
                    continue

                patch = canvas[
                    y - 1:y + 2,
                    x - 1:x + 2
                ].copy()

                patch[1, 1] = False

                if ndi.label(
                    patch,
                    structure=connectivity
                )[1] != 1:
                    continue

                canvas[y, x] = False
                labels[y, x] = 0

                delta += 1
                changed += 1

        if changed == 0:
            break

    if delta != 0:
        raise RuntimeError(
            "Bounded topology-preserving count calibration exhausted"
        )

    return canvas


def _topology(mask, connectivity=1):
    structure = ndi.generate_binary_structure(
        2, connectivity
    )

    labels, count = ndi.label(
        mask,
        structure=structure
    )

    sizes = np.bincount(
        labels.ravel()
    )[1:]

    if sizes.size:
        largest_fraction = float(
            sizes.max() / mask.sum()
        )

        single_fraction = float(
            sizes[sizes == 1].sum() / mask.sum()
        )

    else:
        largest_fraction = 0.0
        single_fraction = 0.0

    def spans(a, b):
        intersection = np.intersect1d(
            a, b
        )

        return bool(
            np.any(intersection != 0)
        )

    return {
        "regions": int(count),
        "largest_fraction": largest_fraction,
        "single_fraction": single_fraction,
        "spans_x": spans(
            labels[:, 0],
            labels[:, -1]
        ),
        "spans_y": spans(
            labels[0, :],
            labels[-1, :]
        ),
    }


def _limited_run(line, maxgap=2):
    positions = np.flatnonzero(
        line
    )

    if not len(positions):
        return 0

    breaks = np.flatnonzero(
        np.diff(positions) > maxgap + 1
    ) + 1

    starts = np.r_[0, breaks]
    stops = np.r_[breaks, len(positions)]

    return max(
        int(
            positions[b - 1]
            - positions[a] + 1
        )
        for a, b in zip(starts, stops)
    )


def _shape_metrics(regions):
    """
    All-observed region geometry.

    Uses covariance eigenvalues with x right and y up.
    Axial angles are modulo pi, weighted by observed area times
    eigenvalue anisotropy; anisotropy below 0.05 has zero weight.
    """
    areas = []
    aspects = []
    anisotropies = []
    angles = []

    total_area = float(
        sum(r.area for r in regions)
    )

    for region in regions:
        xy = region.coords[
            :, [1, 0]
        ].astype(float)

        xy[:, 1] *= -1.0
        xy -= xy.mean(axis=0)

        eigenvalues, eigenvectors = np.linalg.eigh(
            xy.T @ xy / len(xy)
        )

        if eigenvalues[0] <= 1e-12:
            continue

        aspect = np.sqrt(
            eigenvalues[1] / eigenvalues[0]
        )

        anisotropy = (
            (eigenvalues[1] - eigenvalues[0])
            / max(
                float(eigenvalues.sum()),
                1e-12
            )
        )

        axis = eigenvectors[:, 1]

        angle = np.arctan2(
            axis[1], axis[0]
        ) % np.pi

        areas.append(
            float(region.area)
        )

        aspects.append(
            float(aspect)
        )

        anisotropies.append(
            float(anisotropy)
        )

        angles.append(
            float(angle)
        )

    areas = np.asarray(
        areas, dtype=float
    )

    aspects = np.asarray(
        aspects, dtype=float
    )

    anisotropies = np.asarray(
        anisotropies, dtype=float
    )

    angles = np.asarray(
        angles, dtype=float
    )

    if not len(areas) or total_area == 0:
        return None

    order = np.argsort(
        aspects,
        kind="stable"
    )

    sorted_areas = areas[order]
    sorted_aspects = aspects[order]

    threshold = np.searchsorted(
        np.cumsum(sorted_areas),
        0.95 * sorted_areas.sum(),
        side="left"
    )

    threshold = min(
        threshold,
        len(sorted_aspects) - 1
    )

    weights = (
        areas
        * anisotropies
        * (anisotropies >= 0.05)
    )

    if weights.sum() > 1e-12:
        axial = abs(
            np.sum(
                weights
                * np.exp(2j * angles)
            )
            / weights.sum()
        )
    else:
        axial = 0.0

    return {
        "defined_fraction": float(
            areas.sum() / total_area
        ),
        "weighted_aspect": float(
            np.average(
                aspects,
                weights=areas
            )
        ),
        "weighted_p95": float(
            sorted_aspects[threshold]
        ),
        "fraction_gt3": float(
            areas[aspects > 3.0].sum()
            / total_area
        ),
        "fraction_gt4": float(
            areas[aspects > 4.0].sum()
            / total_area
        ),
        "axial_order": float(axial),
    }


def _spatial_metrics_ok(a):
    """
    Check finite, nonperiodic spatial descriptors.

    Diagnostic dilation is evaluated separately and never modifies
    the actual mechanical specimen.
    """
    for width, limits in STRIP_LIMITS.items():
        column = np.convolve(
            a.mean(axis=0),
            np.ones(width) / width,
            mode="valid"
        )

        row = np.convolve(
            a.mean(axis=1),
            np.ones(width) / width,
            mode="valid"
        )

        (
            column_max,
            column_std,
            row_max,
            row_std
        ) = limits

        if float(column.max()) > column_max:
            return False

        if float(column.std()) > column_std:
            return False

        if float(row.max()) > row_max:
            return False

        if float(row.std()) > row_std:
            return False

    differences = []

    for lag in (16, 32, 64):
        sx = float(
            np.mean(
                a[:, :-lag]
                & a[:, lag:]
            )
        )

        sy = float(
            np.mean(
                a[:-lag, :]
                & a[lag:, :]
            )
        )

        differences.append(
            abs(sy - sx)
        )

    if float(
        np.mean(differences)
    ) > 0.04:
        return False

    longest_x = max(
        _limited_run(a[y, :])
        for y in range(SIZE)
    ) / SIZE

    if longest_x > 0.60:
        return False

    longest_y = max(
        _limited_run(a[:, x])
        for x in range(SIZE)
    ) / SIZE

    if longest_y > 0.56:
        return False

    dilated = ndi.binary_dilation(
        a,
        structure=_disk(2),
        border_value=0
    )

    diagnostic = _topology(
        dilated, 2
    )

    if (
        diagnostic["spans_x"]
        or diagnostic["spans_y"]
    ):
        return False

    if diagnostic["largest_fraction"] > 0.59:
        return False

    return True


def _structural_ok(output):
    """Enforce the unchanged complete structural feasibility envelope."""
    if output.shape != (SIZE, SIZE):
        return False

    if output.dtype != np.uint8:
        return False

    reinforcement = output == 5

    if int(
        reinforcement.sum()
    ) != TARGET_REINFORCEMENT:
        return False

    if not np.all(
        output[~reinforcement] == 1
    ):
        return False

    matrix = _topology(
        ~reinforcement, 1
    )

    if matrix["largest_fraction"] < 0.95:
        return False

    if not (
        matrix["spans_x"]
        and matrix["spans_y"]
    ):
        return False

    for connectivity in (1, 2):
        result = _topology(
            reinforcement,
            connectivity
        )

        if (
            result["spans_x"]
            or result["spans_y"]
        ):
            return False

        if result["largest_fraction"] > 0.15:
            return False

        if connectivity == 1:
            if not 50 <= result["regions"] <= 125:
                return False

            if result["single_fraction"] > 0.001:
                return False

    labels, count = ndi.label(
        reinforcement
    )

    regions = regionprops(
        labels
    )

    edge_labels = set(
        np.unique(
            np.r_[
                labels[0, :],
                labels[-1, :],
                labels[:, 0],
                labels[:, -1]
            ]
        ).tolist()
    )

    edge_labels.discard(0)

    complete = [
        region
        for region in regions
        if region.label not in edge_labels
    ]

    if not 40 <= len(complete) <= 75:
        return False

    if not 5 <= len(edge_labels) <= 50:
        return False

    if not 50 <= count <= 125:
        return False

    diameters = np.array([
        region.equivalent_diameter_area
        for region in complete
    ])

    if not 12.0 <= float(
        diameters.mean()
    ) <= 20.0:
        return False

    complete_aspects = [
        region.axis_major_length
        / region.axis_minor_length
        for region in complete
        if region.axis_minor_length > 0
    ]

    if not complete_aspects:
        return False

    if not 1.2 <= float(
        np.mean(complete_aspects)
    ) <= 3.0:
        return False

    shapes = _shape_metrics(
        regions
    )

    if shapes is None:
        return False

    if shapes["defined_fraction"] < 0.995:
        return False

    if not 1.0 <= shapes["weighted_aspect"] <= 2.59:
        return False

    if not 1.0 <= shapes["weighted_p95"] <= 6.13:
        return False

    if shapes["fraction_gt3"] > 0.27:
        return False

    if shapes["fraction_gt4"] > 0.16:
        return False

    if shapes["axial_order"] > 0.59:
        return False

    centers = np.asarray([
        region.centroid
        for region in complete
    ])

    distances = cdist(
        centers, centers
    )

    np.fill_diagonal(
        distances, np.inf
    )

    nearest = distances.min(
        axis=1
    )

    if nearest.mean() <= 0:
        return False

    nearest_cv = float(
        nearest.std()
        / nearest.mean()
    )

    if not 0.10 <= nearest_cv <= 0.69:
        return False

    if not _spatial_metrics_ok(
        reinforcement
    ):
        return False

    return True


def _generate_candidate(rng):
    """
    Construct one finite, nonperiodic, dispersed-inclusion realization.

    No segmentation reference, predetermined coordinates, mechanical
    measurements, external solver, or target-modulus feedback is used.
    """
    canvas = np.zeros(
        (SIZE, SIZE),
        dtype=bool
    )

    field = _field(rng)

    # Preserve independently clipped inclusions along each edge.
    for observed_target, edge in _boundary_targets(rng):
        shape = _particle(
            rng,
            1.28 * observed_target
        )

        placed = _place(
            rng,
            canvas,
            shape,
            field,
            edge=edge,
            target=observed_target
        )

        if placed == 0:
            raise RuntimeError(
                "Boundary inclusion placement exhausted"
            )

    # The complete population remains dispersed and nonpercolating.
    for area in _complete_areas(rng):
        shape = _particle(
            rng, area
        )

        placed = _place(
            rng,
            canvas,
            shape,
            field
        )

        if placed == 0:
            raise RuntimeError(
                "Complete inclusion placement exhausted"
            )

    canvas = _count_calibration(
        canvas, rng
    )

    if int(
        canvas.sum()
    ) != TARGET_REINFORCEMENT:
        raise RuntimeError(
            "Exact reinforcement count not achieved"
        )

    return np.where(
        canvas, 5, 1
    ).astype(np.uint8)


def generate_microstructure(seed, parameters={}):
    """
    Generate a revised stochastic P3 microstructure.

    Returns
    -------
    numpy.ndarray
        Shape (256, 256), dtype uint8.

        Label 1: matrix-like solid.
        Label 5: provisional reinforcement-like solid.

        Exactly 44,805 label-1 pixels and 20,731 label-5 pixels.

    The revision applies a moderate stochastic horizontal texture,
    intended as a physics-informed hypothesis for vertical compression.

    The illustrative material assumptions remain:
        Matrix modulus: 1000 MPa
        Reinforcement modulus: 10000 MPa
        Poisson ratio: 0.30 for both phases
        Linear plane-stress elasticity
        Shared-node ideal bonding

    No apparent modulus is predicted or asserted by this generator.

    All randomness is local to the supplied seed. At most eight
    independently constructed geometries are considered.
    """
    rng = np.random.default_rng(seed)

    for attempt in range(MAX_CANDIDATES):
        candidate_seed = int(
            rng.integers(0, 2**63)
        )

        candidate_rng = np.random.default_rng(
            candidate_seed
        )

        try:
            output = _generate_candidate(
                candidate_rng
            )
        except (RuntimeError, ValueError):
            continue

        if _structural_ok(output):
            return output

    raise RuntimeError(
        "No structurally feasible revised P3 microstructure "
        "within eight registered geometry candidates"
    )