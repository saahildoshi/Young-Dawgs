import numpy as np
from scipy import ndimage as ndi
from scipy.special import ndtri
from scipy.spatial.distance import cdist
from skimage.draw import polygon
from skimage.measure import regionprops


# ---------------------------------------------------------------------
# P3 stochastic microstructure generator
# ---------------------------------------------------------------------

SIZE = 256
TARGET_REINFORCEMENT = 20731
TARGET_MATRIX = 44805
FRACTION = 0.3163299560546875

N_COMPLETE = 57
D_MEAN = 15.706688295952011
D_STD = 8.893419110493891

MAX_CANDIDATES = 8
MAX_PLACEMENT_TRIALS = 220
MAX_COUNT_CORRECTION = 2048

LAGS = (8, 16, 32, 64)
WIDTHS = (1, 8, 16, 32)

MORPHOLOGY_BOUNDS = {
    'all_observed.area_fraction_aspect_gt3': (0.0, 0.27),
    'all_observed.area_fraction_aspect_gt4': (0.0, 0.16),
    'all_observed.area_weighted_aspect': (1.0, 2.59),
    'all_observed.area_weighted_aspect_p95': (1.0, 6.13),
    'all_observed.axial_order': (0.0, 0.59),
    'all_observed.defined_aspect_area_fraction': (0.995, 1.0),
    'gap_dilation.2.largest_fraction': (0.0, 0.59),
    'limited_gap_run_x': (0.0, 0.60),
    'limited_gap_run_y': (0.0, 0.56),
    'long_range_abs_S2_difference': (0.0, 0.04),
    'nearest_neighbor_cv': (0.10, 0.69),

    'strips.1.column_max': (0.0, 0.79),
    'strips.1.column_std': (0.0, 0.18),
    'strips.1.row_max': (0.0, 0.78),
    'strips.1.row_std': (0.0, 0.20),

    'strips.8.column_max': (0.0, 0.74),
    'strips.8.column_std': (0.0, 0.17),
    'strips.8.row_max': (0.0, 0.75),
    'strips.8.row_std': (0.0, 0.19),

    'strips.16.column_max': (0.0, 0.71),
    'strips.16.column_std': (0.0, 0.16),
    'strips.16.row_max': (0.0, 0.69),
    'strips.16.row_std': (0.0, 0.17),

    'strips.32.column_max': (0.0, 0.64),
    'strips.32.column_std': (0.0, 0.14),
    'strips.32.row_max': (0.0, 0.63),
    'strips.32.row_std': (0.0, 0.16),
}


# ---------------------------------------------------------------------
# Irregular angular particle construction
# ---------------------------------------------------------------------

def _particle(rng, area):
    """Construct one irregular, angular, approximately equiaxed or
    elongated reinforcement region with a specified raster area.
    """
    n = int(rng.integers(12, 23))

    t = (
        np.arange(n) + rng.uniform(-0.28, 0.28, n)
    ) * 2.0 * np.pi / n

    noise = rng.normal(0.0, 0.23, n)
    r = np.clip(
        1.0 + noise + 0.25 * np.roll(noise, 1),
        0.48,
        1.55
    )

    if area > 90 and rng.random() < 0.65:
        for _ in range(int(rng.integers(1, 4))):
            r[rng.integers(n)] *= rng.uniform(0.35, 0.72)

    aspect = np.clip(
        rng.lognormal(np.log(1.75), 0.34),
        1.05,
        3.8
    )

    x = r * np.cos(t) * np.sqrt(aspect)
    y = r * np.sin(t) / np.sqrt(aspect)

    angle = rng.uniform(0.0, np.pi)
    ca, sa = np.cos(angle), np.sin(angle)

    x, y = (
        x * ca - y * sa,
        x * sa + y * ca
    )

    base = abs(
        np.sum(x * np.roll(y, -1) - y * np.roll(x, -1))
    ) / 2.0

    scale = np.sqrt(area / max(base, 0.01))

    for _ in range(3):
        xx = x * scale
        yy = y * scale

        xx = xx - xx.min() + 2.0
        yy = yy - yy.min() + 2.0

        mask = np.zeros(
            (
                int(np.ceil(yy.max())) + 3,
                int(np.ceil(xx.max())) + 3
            ),
            dtype=bool
        )

        rr, cc = polygon(yy, xx, shape=mask.shape)
        mask[rr, cc] = True

        lab, count = ndi.label(mask)

        if count:
            sizes = np.bincount(lab.ravel())[1:]
            mask = lab == (1 + np.argmax(sizes))

        scale *= np.sqrt(area / max(int(mask.sum()), 1))

    rows, cols = np.where(mask)

    return mask[
        rows.min():rows.max() + 1,
        cols.min():cols.max() + 1
    ]


# ---------------------------------------------------------------------
# Finite-domain spatial placement
# ---------------------------------------------------------------------

def _place(rng, canvas, shape, field, boundary=False, target=0):
    """Place a complete or boundary-clipped particle.

    Existing reinforcement is excluded through one-pixel
    four-neighbor dilation. Diagonal contacts remain possible and
    are independently checked by the structural evaluator.
    """
    h, w = shape.shape

    blocked = ndi.binary_dilation(canvas)

    best = None
    best_score = -np.inf

    for _ in range(MAX_PLACEMENT_TRIALS):

        if boundary:
            edge = int(rng.integers(4))

            x = int(rng.integers(-w // 3, SIZE - 2 * w // 3))
            y = int(rng.integers(-h // 3, SIZE - 2 * h // 3))

            if edge < 2:
                cut = int(rng.uniform(0.0, 0.72) * h)
                y = -cut if edge == 0 else SIZE - h + cut
            else:
                cut = int(rng.uniform(0.0, 0.72) * w)
                x = -cut if edge == 2 else SIZE - w + cut

        else:
            if w >= SIZE - 1 or h >= SIZE - 1:
                continue

            x = int(rng.integers(1, SIZE - w))
            y = int(rng.integers(1, SIZE - h))

        x0 = max(0, x)
        x1 = min(SIZE, x + w)

        y0 = max(0, y)
        y1 = min(SIZE, y + h)

        if x0 >= x1 or y0 >= y1:
            continue

        p = shape[
            y0 - y:y1 - y,
            x0 - x:x1 - x
        ]

        if not p.any():
            continue

        if np.any(blocked[y0:y1, x0:x1] & p):
            continue

        cy = (y0 + y1) // 2
        cx = (x0 + x1) // 2

        score = field[cy, cx] + rng.gumbel()

        if boundary:
            touches = (
                (x0 == 0 and p[:, 0].any()) or
                (x1 == SIZE and p[:, -1].any()) or
                (y0 == 0 and p[0, :].any()) or
                (y1 == SIZE and p[-1, :].any())
            )

            if not touches:
                continue

            if target <= 0:
                continue

            score = (
                0.20 * score
                - 6.0 * abs(np.log(p.sum() / target))
            )

        if score > best_score:
            best_score = score
            best = (y0, y1, x0, x1, p)

    if best is None:
        return 0

    y0, y1, x0, x1, p = best
    canvas[y0:y1, x0:x1] |= p

    return int(p.sum())


# ---------------------------------------------------------------------
# Exact reinforcement-area calibration
# ---------------------------------------------------------------------

def _exact_count(canvas, rng):
    """Correct the reinforcement count without using global pixel
    replacement or unrestricted topology-changing operations.

    Corrections are restricted to interior boundary pixels. Local
    foreground and background connectivity are checked before
    accepting each modification.
    """
    delta = TARGET_REINFORCEMENT - int(canvas.sum())

    if abs(delta) > MAX_COUNT_CORRECTION:
        raise RuntimeError(
            "Count correction exceeds registered bound"
        )

    if delta == 0:
        return canvas

    adding = delta > 0
    remaining = abs(delta)

    if adding:
        boundary = ndi.binary_dilation(canvas) & ~canvas
    else:
        boundary = canvas & ~ndi.binary_erosion(canvas)

    boundary[[0, -1], :] = False
    boundary[:, [0, -1]] = False

    sites = np.argwhere(boundary)
    rng.shuffle(sites)

    structure8 = np.ones((3, 3), dtype=bool)

    for y, x in sites:

        if remaining == 0:
            break

        patch = canvas[y - 1:y + 2, x - 1:x + 2].copy()

        patch[1, 1] = False

        neighbors = (
            int(patch[0, 1])
            + int(patch[2, 1])
            + int(patch[1, 0])
            + int(patch[1, 2])
        )

        if not 2 <= neighbors <= 3:
            continue

        # Do not create or split a locally disconnected
        # reinforcement component.
        if ndi.label(patch)[1] != 1:
            continue

        if ndi.label(patch, structure=structure8)[1] != 1:
            continue

        if adding:
            patch[1, 1] = True

            if ndi.label(patch)[1] != 1:
                continue

            if ndi.label(patch, structure=structure8)[1] != 1:
                continue

        # Preserve local matrix connectivity as well.
        if ndi.label(~patch)[1] != 1:
            continue

        canvas[y, x] = adding
        remaining -= 1

    if remaining:
        raise RuntimeError(
            "Bounded topology-safe count calibration exhausted"
        )

    if int(canvas.sum()) != TARGET_REINFORCEMENT:
        raise RuntimeError("Exact reinforcement count not achieved")

    return canvas


# ---------------------------------------------------------------------
# Initial stochastic candidate
# ---------------------------------------------------------------------

def _generate_candidate(seed, parameters):
    """Generate one complete stochastic P3 geometry candidate."""

    rng = np.random.default_rng(seed)

    canvas = np.zeros((SIZE, SIZE), dtype=bool)

    # Isotropic correlated placement field.
    # Multiple correlation lengths create spatial clustering
    # without imposing continuous artificial lanes.
    coarse = ndi.gaussian_filter(
        rng.normal(size=canvas.shape),
        sigma=19,
        mode="reflect"
    )

    coarse /= max(float(coarse.std()), 1e-8)

    fine = ndi.gaussian_filter(
        rng.normal(size=canvas.shape),
        sigma=7,
        mode="reflect"
    )

    fine /= max(float(fine.std()), 1e-8)

    field = coarse + 0.45 * fine

    # Stratified sampling of the complete-particle size distribution.
    q = (
        np.arange(N_COMPLETE)
        + rng.uniform(0.15, 0.85, N_COMPLETE)
    ) / N_COMPLETE

    d = np.exp(0.53 * ndtri(q))

    d = np.maximum(
        3.5,
        D_MEAN + D_STD * (d - d.mean()) / d.std()
    )

    # Larger particles are attempted first to reduce placement
    # failures and preserve the intended size distribution.
    particles = [
        _particle(rng, np.pi * v * v / 4.0)
        for v in d[::-1]
    ]

    # Allocate remaining reinforcement area to clipped-edge
    # populations. The increased parent-particle area compensates
    # for finite-domain clipping.
    remaining = (
        TARGET_REINFORCEMENT
        - sum(int(p.sum()) for p in particles)
    )

    weights = rng.lognormal(
        mean=0.0,
        sigma=0.55,
        size=int(rng.integers(20, 25))
    )

    for i, weight in enumerate(weights):

        target = max(
            12.0,
            remaining * weight / weights[i:].sum()
        )

        shape = _particle(
            rng,
            target * rng.uniform(1.45, 1.95)
        )

        placed = _place(
            rng,
            canvas,
            shape,
            field,
            boundary=True,
            target=target
        )

        remaining -= placed

    # Add the interior complete-region population.
    for shape in particles:
        _place(
            rng,
            canvas,
            shape,
            field,
            boundary=False
        )

    if not canvas.any():
        raise RuntimeError("Empty reinforcement candidate")

    canvas = _exact_count(canvas, rng)

    return np.where(canvas, 5, 1).astype(np.uint8)


# ---------------------------------------------------------------------
# Finite-window spatial statistics
# ---------------------------------------------------------------------

def directional_s2(a, r, axis):
    """Directional two-point correlation with finite support."""
    if not 0 <= r < a.shape[axis]:
        raise ValueError("Lag outside finite image")

    if r == 0:
        return float(np.mean(a))

    lo = [slice(None)] * 2
    hi = [slice(None)] * 2

    lo[axis] = slice(None, -r)
    hi[axis] = slice(r, None)

    return float(
        np.mean(
            a[tuple(lo)].astype(float)
            * a[tuple(hi)].astype(float)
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
        side="left"
    )

    return float(v[min(index, len(v) - 1)])


# ---------------------------------------------------------------------
# Region geometry and orientation
# ---------------------------------------------------------------------

def region_shapes(regions):

    total = sum(r.area for r in regions)

    aspects = []
    areas = []
    angles = []
    anis = []

    for r in regions:

        # Image coordinates converted to x-right, y-up.
        xy = r.coords[:, [1, 0]].astype(float)
        xy[:, 1] *= -1.0
        xy -= xy.mean(axis=0)

        vals, vecs = np.linalg.eigh(
            xy.T @ xy / len(xy)
        )

        if vals[0] <= 1e-12:
            continue

        aspect = float(np.sqrt(vals[1] / vals[0]))

        v = vecs[:, 1]

        aspects.append(aspect)
        areas.append(float(r.area))

        angles.append(
            float(np.arctan2(v[1], v[0]) % np.pi)
        )

        anis.append(
            float((vals[1] - vals[0]) / sum(vals))
        )

    areas = np.asarray(areas, dtype=float)
    aspects = np.asarray(aspects, dtype=float)
    angles = np.asarray(angles, dtype=float)
    anis = np.asarray(anis, dtype=float)

    # Area multiplied by eigenvalue anisotropy.
    # Near-circular regions do not contribute orientation.
    weights = areas * anis * (anis >= 0.05)

    weight_sum = float(np.sum(weights))

    z = (
        np.sum(weights * np.exp(2j * angles)) / weight_sum
        if weight_sum > 1e-12
        else None
    )

    largest = max(
        regions,
        key=lambda r: r.area
    ) if regions else None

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
        'regions': len(regions),

        'area': int(total),

        'largest_region_area': (
            int(largest.area) if largest else None
        ),

        'largest_region_aspect': largest_aspect,

        'defined_aspect_area_fraction': (
            float(np.sum(areas) / total) if total else None
        ),

        'unweighted_aspect_mean': (
            float(np.mean(aspects)) if len(aspects) else None
        ),

        'area_weighted_aspect': (
            float(np.average(aspects, weights=areas))
            if len(aspects) else None
        ),

        'area_weighted_aspect_p90': weighted_quantile(
            aspects, areas, 0.90
        ),

        'area_weighted_aspect_p95': weighted_quantile(
            aspects, areas, 0.95
        ),

        'area_fraction_aspect_gt3': (
            float(areas[aspects > 3].sum() / total)
            if total else None
        ),

        'area_fraction_aspect_gt4': (
            float(areas[aspects > 4].sum() / total)
            if total else None
        ),

        'axial_order': (
            float(abs(z)) if z is not None else None
        ),

        'preferred_axial_angle_deg': (
            float(np.degrees(np.angle(z)) / 2.0 % 180.0)
            if z is not None and abs(z) > 1e-8
            else None
        ),

        'vertical_alignment': (
            float(-z.real) if z is not None else None
        ),

        'orientation_weight_fraction': (
            float(weight_sum / total) if total else None
        )
    }


# ---------------------------------------------------------------------
# Connected-component topology
# ---------------------------------------------------------------------

def topology(mask, connectivity=1):

    structure = ndi.generate_binary_structure(
        2, connectivity
    )

    lab, n = ndi.label(mask, structure=structure)

    sizes = np.bincount(lab.ravel())[1:]

    def spans(a, b):
        return bool(
            (set(np.unique(a)) & set(np.unique(b))) - {0}
        )

    return {
        'regions': int(n),

        'largest_fraction': (
            float(sizes.max() / mask.sum())
            if sizes.size else None
        ),

        'spans_x': spans(lab[:, 0], lab[:, -1]),

        'spans_y': spans(lab[0], lab[-1]),

        'singleton_area_fraction': (
            float(sizes[sizes == 1].sum() / mask.sum())
            if sizes.size else None
        )
    }


# ---------------------------------------------------------------------
# Limited-gap runs and complete/all-region descriptors
# ---------------------------------------------------------------------

def limited_gap_run(line, maxgap=2):
    """Longest observed occupied span with gaps no greater
    than maxgap. No periodic wrapping or endpoint extension.
    """
    pos = np.flatnonzero(line)

    if not len(pos):
        return 0

    splits = np.r_[
        0,
        np.flatnonzero(np.diff(pos) > maxgap + 1) + 1,
        len(pos)
    ]

    return max(
        int(pos[b - 1] - pos[a] + 1)
        for a, b in zip(splits[:-1], splits[1:])
    )


def describe(mask):

    a = np.asarray(mask, dtype=bool)

    if a.ndim != 2:
        raise ValueError("Expected two-dimensional finite mask")

    lab, n = ndi.label(a)
    props = regionprops(lab)

    edge = (
        set(
            np.unique(
                np.r_[
                    lab[0],
                    lab[-1],
                    lab[:, 0],
                    lab[:, -1]
                ]
            )
        ) - {0}
    )

    complete = [
        r for r in props
        if r.label not in edge
    ]

    centers = np.array(
        [r.centroid for r in complete],
        dtype=float
    )

    nn = []

    if len(centers) > 1:
        distances = cdist(centers, centers)
        np.fill_diagonal(distances, np.inf)
        nn = distances.min(axis=1)

    out = {
        'complete': region_shapes(complete),

        'all_observed': region_shapes(props),

        'boundary_censored_regions': len(edge),

        'correlation': {},

        'strips': {},

        'gap_dilation': {},

        'nearest_neighbor_mean_px': (
            float(np.mean(nn)) if len(nn) else None
        ),

        'nearest_neighbor_cv': (
            float(np.std(nn) / np.mean(nn))
            if len(nn) and np.mean(nn) > 0
            else None
        ),

        'interface_density': float(
            (
                np.count_nonzero(a[1:] != a[:-1])
                + np.count_nonzero(a[:, 1:] != a[:, :-1])
            ) / a.size
        )
    }

    # Finite-support two-point correlation.
    for lag in LAGS:

        if lag >= min(a.shape):
            continue

        sx = directional_s2(a, lag, 1)
        sy = directional_s2(a, lag, 0)

        out['correlation'][str(lag)] = {
            'x': sx,
            'y': sy,
            'y_minus_x': sy - sx
        }

    values = [
        abs(v['y_minus_x'])
        for k, v in out['correlation'].items()
        if int(k) >= 16
    ]

    out['long_range_abs_S2_difference'] = (
        float(np.mean(values)) if values else None
    )

    # Finite strip windows, without wrapping.
    for width in WIDTHS:

        if width > min(a.shape):
            continue

        x = np.convolve(
            a.mean(axis=0),
            np.ones(width) / width,
            mode='valid'
        )

        y = np.convolve(
            a.mean(axis=1),
            np.ones(width) / width,
            mode='valid'
        )

        out['strips'][str(width)] = {
            'column_std': float(x.std()),
            'row_std': float(y.std()),
            'column_max': float(x.max()),
            'row_max': float(y.max()),

            'column_fraction_ge08': float(
                np.mean(x >= 0.8)
            ),

            'row_fraction_ge08': float(
                np.mean(y >= 0.8)
            )
        }

    # Diagnostic dilation only; the mechanical specimen
    # remains the original, undilated binary geometry.
    for radius in (1, 2):

        yy, xx = np.mgrid[
            -radius:radius + 1,
            -radius:radius + 1
        ]

        disk = (
            xx * xx + yy * yy <= radius * radius
        )

        dil = ndi.binary_dilation(
            a,
            structure=disk,
            border_value=0
        )

        out['gap_dilation'][str(radius)] = {
            **topology(dil, 2),
            'fraction': float(dil.mean())
        }

    out['limited_gap_run_y'] = (
        max(
            limited_gap_run(a[:, i])
            for i in range(a.shape[1])
        ) / a.shape[0]
    )

    out['limited_gap_run_x'] = (
        max(
            limited_gap_run(a[i])
            for i in range(a.shape[0])
        ) / a.shape[1]
    )

    out['conventions'] = (
        'Observed 4-connected regions; complete/all separately; '
        'x right, y up; axial orientation modulo 180 degrees; '
        'area multiplied by eigenvalue anisotropy with anisotropy '
        '>= 0.05; finite pair and strip support; diagnostic dilation '
        'does not modify the mechanical specimen.'
    )

    return out


def flattened(d):

    result = {
        f'{group}.{key}': value
        for group in ('complete', 'all_observed')
        for key, value in d[group].items()
        if key != 'preferred_axial_angle_deg'
    }

    for key in (
        'long_range_abs_S2_difference',
        'limited_gap_run_y',
        'limited_gap_run_x',
        'nearest_neighbor_cv',
        'nearest_neighbor_mean_px',
        'interface_density'
    ):
        result[key] = d[key]

    for width, row in d['strips'].items():

        for key in (
            'column_std',
            'row_std',
            'column_max',
            'row_max'
        ):
            result[f'strips.{width}.{key}'] = row[key]

    for radius, row in d['gap_dilation'].items():

        for key in (
            'largest_fraction',
            'spans_x',
            'spans_y'
        ):
            result[f'gap_dilation.{radius}.{key}'] = row[key]

    return result


# ---------------------------------------------------------------------
# Structural and morphological feasibility
# ---------------------------------------------------------------------

def _structural_ok(a):

    # Exact interface and phase composition.
    if a.shape != (SIZE, SIZE):
        return False

    if a.dtype != np.uint8:
        return False

    if set(np.unique(a)) != {1, 5}:
        return False

    if int(np.count_nonzero(a == 5)) != TARGET_REINFORCEMENT:
        return False

    if int(np.count_nonzero(a == 1)) != TARGET_MATRIX:
        return False

    reinforcement = a == 5
    matrix = ~reinforcement

    # Matrix connectivity.
    matrix_topology = topology(matrix, 1)

    if matrix_topology['largest_fraction'] < 0.95:
        return False

    if not (
        matrix_topology['spans_x']
        and matrix_topology['spans_y']
    ):
        return False

    # Reinforcement topology under both connectivity conventions.
    for connectivity in (1, 2):

        t = topology(reinforcement, connectivity)

        if t['spans_x'] or t['spans_y']:
            return False

        if t['largest_fraction'] > 0.15:
            return False

        if (
            connectivity == 1
            and t['singleton_area_fraction'] > 0.001
        ):
            return False

    # Complete and boundary-censored region populations.
    lab, n = ndi.label(reinforcement)
    regions = regionprops(lab)

    edge = (
        set(
            np.unique(
                np.r_[
                    lab[0],
                    lab[-1],
                    lab[:, 0],
                    lab[:, -1]
                ]
            )
        ) - {0}
    )

    complete = [
        r for r in regions
        if r.label not in edge
    ]

    if not 40 <= len(complete) <= 75:
        return False

    if not 50 <= n <= 125:
        return False

    if not 5 <= len(edge) <= 50:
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

    if not (
        12.0 <= diameter <= 20.0
        and aspects
        and 1.2 <= np.mean(aspects) <= 3.0
    ):
        return False

    # Full descriptor evaluation includes every observed region.
    values = flattened(describe(reinforcement))

    for key, bounds in MORPHOLOGY_BOUNDS.items():

        value = values.get(key)

        if value is None:
            return False

        if not bounds[0] <= value <= bounds[1]:
            return False

    # Two-pixel diagnostic dilation must not span either axis.
    if values['gap_dilation.2.spans_x']:
        return False

    if values['gap_dilation.2.spans_y']:
        return False

    return True


# ---------------------------------------------------------------------
# Public generator interface
# ---------------------------------------------------------------------

def generate_microstructure(seed, parameters={}):
    """Generate a stochastic P3 binary microstructure.

    Parameters
    ----------
    seed : int
        Local reproducibility seed.

    parameters : dict
        Reserved generator-parameter interface. The registered
        initial configuration uses an empty dictionary.

    Returns
    -------
    numpy.ndarray
        uint8 array of shape (256, 256), containing exactly
        20,731 reinforcement pixels labelled 5 and 44,805
        matrix pixels labelled 1.

    Notes
    -----
    - Uses only local random-number generators.
    - Uses finite, nonperiodic geometry.
    - Allows naturally clipped boundary regions.
    - Does not read or reconstruct the reference raster.
    - Does not use mechanical-solver feedback.
    - Evaluates at most eight independent geometry candidates.
    - Raises an explicit error if no feasible candidate is found.
    """

    rng = np.random.default_rng(seed)

    for attempt in range(MAX_CANDIDATES):

        candidate_seed = int(
            rng.integers(
                0,
                np.iinfo(np.int64).max,
                dtype=np.int64
            )
        )

        try:
            candidate = _generate_candidate(
                candidate_seed,
                parameters
            )

        except RuntimeError:
            continue

        if _structural_ok(candidate):
            return candidate

    raise RuntimeError(
        "P3 generation failed: no structurally feasible "
        "candidate was found within eight geometry attempts."
    )