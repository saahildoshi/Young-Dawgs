"""Registered structural-feedback revision of F1_EXT_04.

Development feedback:
    All four realizations were composition- and geometry-eligible.
    The dominant discrepancy was directional S2 at lag 8:
        observed = -0.005942067792338718
        target   =  0.022082913306451624

Revision:
    Retain the successful composition-conditioned packing and void
    representation. Introduce bounded, component-preserving stochastic
    rearrangement to directly improve directional S2 and centroid
    nearest-neighbor spacing without changing component areas,
    complete-component count, or phase composition.

    Slightly reduce initial fiber radius, size dispersion, and contact
    probability to address the remaining morphological discrepancies.

    The revised generator has not been externally evaluated.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_04_R1"

SIZE = 256
PAD = 16
N = 288
PATCH = 10
LAG = 8

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_PROPOSALS = 22000
MAX_REARRANGEMENT_PROPOSALS = 7000

PHASE_COUNTS = {
    "0": 34252,
    "1": 30692,
    "2": 592,
}

TARGETS = {
    "fiber.S2_x_minus_y_8": 0.022082913306451624,
    "fiber.centroid_nn_mean_px": 9.059487625284108,
    "fiber.complete": 372,
    "fiber.diameter_mean_px": 8.657335624168645,
    "fiber.diameter_sd_px": 3.2246955873593652,
    "void.count4": 1,
    "void.diameter_mean_px": 27.45465007031079,
}

SCALES = {
    "fiber.S2_x_minus_y_8": 0.025,
    "fiber.centroid_nn_mean_px": 3.0,
    "fiber.complete": 80.0,
    "fiber.diameter_mean_px": 2.0,
    "fiber.diameter_sd_px": 1.5,
    "void.count4": 3.0,
    "void.diameter_mean_px": 12.0,
}

DEFAULTS = {
    "fiber_size_spread": 1.0,
    "fiber_organization": "parent",
    "void_dispersion": 1.0,
    "fiber_void_association": 0.0,
}

NUMERIC_BOUNDS = {
    "fiber_size_spread": (0.75, 1.30),
    "void_dispersion": (0.68, 1.44),
    "fiber_void_association": (-0.75, 0.75),
}

ORGANIZATION = {
    "parent": (0.38, (7, 19)),
    "dispersed": (0.14, (12, 12)),
    "clustered": (0.55, (8, 18)),
    "horizontal": (0.45, (6, 22)),
    "vertical": (0.45, (18, 8)),
}

# Radius mean, radius SD, contact probability, aspect ratio,
# density-field strength multiplier.
INITIAL_CANDIDATES = (
    (3.78, 0.65, 0.28, 1.30, 1.00),
    (3.88, 0.70, 0.28, 1.40, 1.10),
    (3.98, 0.60, 0.23, 1.35, 0.90),
    (3.70, 0.70, 0.33, 1.40, 1.15),
    (3.88, 0.78, 0.31, 1.20, 1.20),
    (4.02, 0.58, 0.26, 1.50, 1.00),
    (3.85, 0.65, 0.30, 1.15, 0.80),
    (3.80, 0.68, 0.29, 1.45, 1.35),
)

CANDIDATE_BOUNDS = (
    (3.35, 4.65),
    (0.45, 1.15),
    (0.12, 0.46),
    (1.00, 1.75),
    (0.45, 1.80),
)


def _core(array):
    return array[PAD:PAD + SIZE, PAD:PAD + SIZE]


def _component_information(mask):
    labels, count = ndi.label(mask)

    areas = np.bincount(
        labels.ravel(), minlength=count + 1
    )
    areas[0] = 0

    edge_ids = np.unique(np.concatenate((
        labels[0, :],
        labels[-1, :],
        labels[:, 0],
        labels[:, -1],
    )))

    complete = np.ones(count + 1, dtype=bool)
    complete[0] = False
    complete[edge_ids] = False

    return labels, count, areas, complete


def _spans(labels):
    left_right = np.intersect1d(
        labels[:, 0], labels[:, -1]
    )

    top_bottom = np.intersect1d(
        labels[0, :], labels[-1, :]
    )

    return bool(
        np.any(left_right > 0)
        or np.any(top_bottom > 0)
    )


def _phase_is_admissible(mask, max_extent, max_noise_fraction):
    labels, count = ndi.label(mask)

    if count == 0:
        return not mask.any()

    areas = np.bincount(labels.ravel())[1:]
    total_area = int(areas.sum())

    if total_area == 0:
        return False

    # Conservative noise criterion.
    if areas[areas < 4].sum() > max_noise_fraction * total_area:
        return False

    if _spans(labels):
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue

        height = extent[0].stop - extent[0].start
        width = extent[1].stop - extent[1].start

        if max(height, width) > max_extent:
            return False

    return True


def _solid_is_admissible(void):
    solid = ~void

    if ndi.label(solid)[1] != 1:
        return False

    return bool(
        solid[0, :].any()
        and solid[-1, :].any()
        and solid[:, 0].any()
        and solid[:, -1].any()
    )


def _void_is_admissible(void, target_void):
    if int(void.sum()) != target_void:
        return False

    if not _solid_is_admissible(void):
        return False

    if target_void == 0:
        return not void.any()

    labels, count, areas, complete = _component_information(void)

    if count != 1:
        return False

    if np.count_nonzero(complete) != 1:
        return False

    return _phase_is_admissible(void, 86, 0.03)


def _make_voids(rng, dispersion, target_void):
    """
    Single irregular, compact, complete void.

    The successful development void representation is retained.
    Ranking the continuous field provides exact void composition.
    """
    result = np.zeros((N, N), dtype=bool)

    if target_void == 0:
        return result

    radius = np.sqrt(target_void / np.pi)

    aspect = rng.uniform(1.05, 1.65)
    a = radius * np.sqrt(aspect)
    b = radius / np.sqrt(aspect)

    margin = int(np.ceil(1.6 * max(a, b))) + 5

    if 2 * margin >= SIZE:
        return result

    cx, cy = rng.uniform(
        margin, SIZE - 1 - margin, 2
    )

    angle = rng.uniform(0.0, 2.0 * np.pi)

    y, x = np.ogrid[:SIZE, :SIZE]

    xx = x - cx
    yy = y - cy

    u = xx * np.cos(angle) + yy * np.sin(angle)
    v = -xx * np.sin(angle) + yy * np.cos(angle)

    rho = np.sqrt((u / a)**2 + (v / b)**2)
    theta = np.arctan2(v / b, u / a)

    boundary = np.ones((SIZE, SIZE), dtype=float)

    for harmonic, amplitude in (
        (2, 0.035),
        (3, 0.100),
        (4, 0.065),
        (5, 0.035),
        (7, 0.020),
    ):
        boundary += (
            dispersion
            * amplitude
            * rng.uniform(0.6, 1.3)
            * np.cos(
                harmonic * theta
                + rng.uniform(0.0, 2.0 * np.pi)
            )
        )

    noise = ndi.gaussian_filter(
        rng.normal(size=(SIZE, SIZE)),
        sigma=rng.uniform(1.3, 2.3),
        mode="reflect",
    )

    noise /= noise.std() + 1e-12

    field = (
        1.0
        - rho / np.maximum(boundary, 0.50)
        + 0.018 * dispersion * noise
    )

    selected = np.argsort(
        -field.ravel(), kind="stable"
    )[:target_void]

    core = np.zeros((SIZE, SIZE), dtype=bool)
    core.flat[selected] = True

    _core(result)[:] = core

    return result


def _density_field(rng, void, options, strength):
    amplitude, sigma = ORGANIZATION[
        options["fiber_organization"]
    ]

    broad = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=sigma,
        mode="reflect",
    )

    fine = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=(3.0, 5.0),
        mode="reflect",
    )

    broad /= broad.std() + 1e-12
    fine /= fine.std() + 1e-12

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros((N, N), dtype=float)

    log_density = (
        strength * amplitude * broad
        + 0.10 * fine
        + options["fiber_void_association"] * near_void
    )

    return np.exp(
        np.clip(log_density, -4.0, 4.0)
    )


def _pack_fibers(rng, void, settings, options, target_area):
    """
    Sequential stochastic packing of approximately circular sections.

    Returns the packed field and the number of placement proposals
    consumed, so subsequent rearrangement shares the same hard budget.
    """
    radius_mean, radius_sd, contact_rate, aspect_mean, strength = settings

    fiber = np.zeros((N, N), dtype=bool)

    inner = np.zeros((N, N), dtype=bool)
    _core(inner)[:] = True

    dy, dx = np.mgrid[
        -PATCH:PATCH + 1,
        -PATCH:PATCH + 1,
    ]

    density = _density_field(
        rng, void, options, strength
    )

    width = N - 2 * PATCH

    weights = density[
        PATCH:N - PATCH,
        PATCH:N - PATCH,
    ].ravel()

    proposals = rng.choice(
        weights.size,
        size=MAX_PROPOSALS,
        replace=True,
        p=weights / weights.sum(),
    )

    radii = np.clip(
        rng.normal(
            radius_mean,
            radius_sd * options["fiber_size_spread"],
            MAX_PROPOSALS,
        ),
        2.15,
        6.15,
    )

    aspects = np.clip(
        np.exp(
            rng.normal(
                np.log(aspect_mean),
                0.10,
                MAX_PROPOSALS,
            )
        ),
        1.0,
        1.90,
    )

    preferred_angle = (
        np.pi / 2.0
        if options["fiber_organization"] == "vertical"
        else 0.0
    )

    angles = preferred_angle + rng.normal(
        0.0, 0.42, MAX_PROPOSALS
    )

    random_orientation = (
        rng.random(MAX_PROPOSALS) < 0.18
    )

    angles[random_orientation] = rng.uniform(
        0.0,
        np.pi,
        np.count_nonzero(random_orientation),
    )

    cosines = np.cos(angles)
    sines = np.sin(angles)

    offsets = rng.uniform(
        -0.5, 0.5,
        size=(MAX_PROPOSALS, 2),
    )

    area = 0
    misses = 0
    used = 0
    want_contact = False

    for k, index in enumerate(proposals):
        used = k + 1

        cy, cx = divmod(int(index), width)
        cy += PATCH
        cx += PATCH

        sl = np.s_[
            cy - PATCH:cy + PATCH + 1,
            cx - PATCH:cx + PATCH + 1,
        ]

        ox, oy = offsets[k]

        xx = dx - ox
        yy = dy - oy

        u = xx * cosines[k] + yy * sines[k]
        v = -xx * sines[k] + yy * cosines[k]

        a = radii[k] * np.sqrt(aspects[k])
        b = radii[k] / np.sqrt(aspects[k])

        distance = (u / a)**2 + (v / b)**2
        disk = distance <= 1.0

        local = fiber[sl]
        local_void = void[sl]

        disk_area = np.count_nonzero(disk)
        misses += 1

        if disk_area == 0:
            continue

        if np.count_nonzero(disk & local) > 0.10 * disk_area:
            continue

        if np.count_nonzero(disk & local_void) > 0.08 * disk_area:
            continue

        disk &= ~local_void

        fresh = disk & ~local & inner[sl]
        gain = np.count_nonzero(fresh)

        if gain == 0:
            continue

        contact = bool(
            np.any(disk & local)
            or np.any(disk[1:, :] & local[:-1, :])
            or np.any(disk[:-1, :] & local[1:, :])
            or np.any(disk[:, 1:] & local[:, :-1])
            or np.any(disk[:, :-1] & local[:, 1:])
        )

        remaining = target_area - area

        if gain < 4 and remaining >= 4 and not contact:
            continue

        if contact != want_contact and misses < 100:
            continue

        # Exact composition through terminal-section adjustment.
        if gain > remaining:
            indices = np.flatnonzero(fresh)

            order = np.argsort(
                distance.ravel()[indices],
                kind="stable",
            )

            disk.ravel()[
                indices[order[remaining:]]
            ] = False

            gain = remaining

        local |= disk
        area += gain
        misses = 0

        want_contact = rng.random() < contact_rate

        if area == target_area:
            break

    return _core(fiber).copy(), used


def _pair_difference(mask):
    """Unnormalized finite, unwrapped directional pair difference."""
    horizontal = np.count_nonzero(
        mask[:, :-LAG] & mask[:, LAG:]
    )

    vertical = np.count_nonzero(
        mask[:-LAG, :] & mask[LAG:, :]
    )

    return int(horizontal) - int(vertical)


def _fiber_descriptors(fiber):
    labels, count, areas, complete = _component_information(fiber)

    ids = np.flatnonzero(complete)
    complete_areas = areas[ids].astype(float)

    if ids.size == 0:
        return None

    diameters = 2.0 * np.sqrt(
        complete_areas / np.pi
    )

    if ids.size >= 2:
        yy, xx = np.nonzero(fiber)
        region_ids = labels[yy, xx]

        sum_x = np.bincount(
            region_ids,
            weights=xx.astype(float),
            minlength=count + 1,
        )

        sum_y = np.bincount(
            region_ids,
            weights=yy.astype(float),
            minlength=count + 1,
        )

        centroids = np.column_stack((
            sum_y[ids] / complete_areas,
            sum_x[ids] / complete_areas,
        ))

        distances, _ = cKDTree(centroids).query(
            centroids, k=2
        )

        nn_mean = float(distances[:, 1].mean())

    else:
        nn_mean = np.inf

    pair_denominator = SIZE * (SIZE - LAG)

    return {
        "fiber.S2_x_minus_y_8": (
            _pair_difference(fiber) / pair_denominator
        ),
        "fiber.centroid_nn_mean_px": nn_mean,
        "fiber.complete": int(ids.size),
        "fiber.diameter_mean_px": float(diameters.mean()),
        "fiber.diameter_sd_px": float(diameters.std()),
    }


def _void_descriptors(void):
    labels, count, areas, complete = _component_information(void)

    ids = np.flatnonzero(complete)

    if ids.size:
        diameter_mean = float(
            np.mean(
                2.0 * np.sqrt(areas[ids] / np.pi)
            )
        )
    else:
        diameter_mean = None

    return {
        "void.count4": int(count),
        "void.diameter_mean_px": diameter_mean,
    }


def _score(metrics):
    """Original mean absolute normalized structural loss."""
    errors = []

    for name, target in TARGETS.items():
        if target is None:
            continue

        observed = metrics.get(name)

        if observed is None or not np.isfinite(observed):
            return np.inf

        errors.append(
            abs(observed - target) / SCALES[name]
        )

    return float(np.mean(errors))


def _spatial_loss(pair_difference, nn_mean):
    """
    Terms affected by component-preserving rearrangement.

    Other visible descriptors remain invariant under the permitted
    translations and quarter-turn rotations.
    """
    s2 = pair_difference / (SIZE * (SIZE - LAG))

    return (
        abs(
            s2 - TARGETS["fiber.S2_x_minus_y_8"]
        ) / SCALES["fiber.S2_x_minus_y_8"]
        +
        abs(
            nn_mean - TARGETS["fiber.centroid_nn_mean_px"]
        ) / SCALES["fiber.centroid_nn_mean_px"]
    )


def _component_coordinates(labels, ids):
    objects = ndi.find_objects(labels)
    components = []

    for label_id in ids:
        sl = objects[int(label_id) - 1]

        yy, xx = np.nonzero(
            labels[sl] == label_id
        )

        yy = yy.astype(np.int32) + sl[0].start
        xx = xx.astype(np.int32) + sl[1].start

        components.append((yy, xx))

    return components


def _propose_component_move(rng, yy, xx, progress):
    """
    Integer translations and optional rigid quarter-turn rotations.

    No resampling or deformation is performed, so pixel area,
    four-connectivity, and component extent are preserved.
    """
    y0 = int(yy.min())
    x0 = int(xx.min())

    height = int(yy.max()) - y0 + 1
    width = int(xx.max()) - x0 + 1

    ry = yy - y0
    rx = xx - x0

    if rng.random() < 0.27:
        turns = int(rng.integers(1, 4))
    else:
        turns = 0

    if turns == 1:
        ty = rx
        tx = height - 1 - ry
        new_height, new_width = width, height

    elif turns == 2:
        ty = height - 1 - ry
        tx = width - 1 - rx
        new_height, new_width = height, width

    elif turns == 3:
        ty = width - 1 - rx
        tx = ry
        new_height, new_width = width, height

    else:
        ty = ry
        tx = rx
        new_height, new_width = height, width

    base_y = y0 + (height - new_height) // 2
    base_x = x0 + (width - new_width) // 2

    if rng.random() < 0.12 * (1.0 - progress):
        step = 5
    elif rng.random() < 0.35:
        step = 3
    else:
        step = 1

    shift_y, shift_x = rng.integers(
        -step, step + 1, size=2
    )

    if turns == 0 and shift_y == 0 and shift_x == 0:
        shift_x = 1 if rng.random() < 0.5 else -1

    ny = ty + base_y + shift_y
    nx = tx + base_x + shift_x

    return ny, nx


def _move_is_admissible(labels, void, label_id, ny, nx):
    """
    A moved complete component must remain strictly interior.

    Overlap and four-neighbor contact with other fiber components
    are prohibited, preventing all component mergers.
    """
    if (
        ny.min() < 1
        or nx.min() < 1
        or ny.max() >= SIZE - 1
        or nx.max() >= SIZE - 1
    ):
        return False

    if np.any(void[ny, nx]):
        return False

    for dy, dx in (
        (0, 0),
        (-1, 0),
        (1, 0),
        (0, -1),
        (0, 1),
    ):
        neighbors = labels[ny + dy, nx + dx]

        if np.any(
            (neighbors != 0)
            & (neighbors != label_id)
        ):
            return False

    return True


def _updated_nearest(
    centroids,
    distance_matrix,
    nearest_ids,
    nearest_sq,
    index,
    new_centroid,
):
    """
    Exact nearest-neighbor update for one moving centroid.

    Distances between every other pair of complete components
    remain unchanged.
    """
    difference = centroids - new_centroid

    new_distances = np.sum(
        difference * difference, axis=1
    )

    new_distances[index] = np.inf

    new_ids = nearest_ids.copy()
    new_sq = nearest_sq.copy()

    affected = np.flatnonzero(
        nearest_ids == index
    )

    if affected.size:
        alternatives = distance_matrix[affected].copy()
        alternatives[:, index] = np.inf

        alternative_ids = np.argmin(
            alternatives, axis=1
        )

        alternative_sq = alternatives[
            np.arange(affected.size),
            alternative_ids,
        ]

        new_ids[affected] = alternative_ids
        new_sq[affected] = alternative_sq

    improved = new_distances < new_sq

    new_sq[improved] = new_distances[improved]
    new_ids[improved] = index

    closest = int(np.argmin(new_distances))

    new_ids[index] = closest
    new_sq[index] = new_distances[closest]

    nn_mean = float(
        np.sqrt(new_sq).mean()
    )

    return new_distances, new_ids, new_sq, nn_mean


def _refine_spatial_structure(rng, fiber, void, budget):
    """
    Bounded stochastic rearrangement of complete fiber components.

    Invariant quantities:
        exact phase composition;
        all component pixel areas;
        complete and boundary-censored component counts;
        equivalent-diameter mean and standard deviation;
        maximum component extent;
        four-connected component topology.

    Variable quantities:
        finite directional S2;
        complete-component centroid nearest-neighbor spacing.

    Boundary-censored components and the void are not moved.
    """
    budget = min(
        int(budget),
        MAX_REARRANGEMENT_PROPOSALS,
    )

    if budget <= 0:
        return fiber.copy()

    labels, count, areas, complete = _component_information(fiber)
    ids = np.flatnonzero(complete)

    if ids.size < 2:
        return fiber.copy()

    components = _component_coordinates(
        labels, ids
    )

    centroids = np.array([
        (yy.mean(), xx.mean())
        for yy, xx in components
    ], dtype=float)

    differences = (
        centroids[:, None, :]
        - centroids[None, :, :]
    )

    distance_matrix = np.sum(
        differences * differences,
        axis=2,
    )

    np.fill_diagonal(
        distance_matrix, np.inf
    )

    nearest_ids = np.argmin(
        distance_matrix, axis=1
    )

    nearest_sq = distance_matrix[
        np.arange(ids.size),
        nearest_ids,
    ].copy()

    pair_difference = _pair_difference(fiber)
    nn_mean = float(np.sqrt(nearest_sq).mean())

    current_loss = _spatial_loss(
        pair_difference, nn_mean
    )

    best_loss = current_loss
    best = fiber.copy()

    for proposal in range(budget):
        progress = proposal / max(budget - 1, 1)

        s2 = pair_difference / (
            SIZE * (SIZE - LAG)
        )

        if (
            abs(s2 - TARGETS["fiber.S2_x_minus_y_8"]) < 0.00025
            and
            abs(nn_mean - TARGETS["fiber.centroid_nn_mean_px"]) < 0.025
        ):
            break

        index = int(rng.integers(ids.size))
        label_id = int(ids[index])

        yy, xx = components[index]

        ny, nx = _propose_component_move(
            rng, yy, xx, progress
        )

        if not _move_is_admissible(
            labels, void, label_id, ny, nx
        ):
            continue

        # Every changed lag-8 pair is contained within this
        # finite local region, including its eight-pixel margin.
        y0 = max(
            0,
            int(min(yy.min(), ny.min())) - LAG,
        )

        y1 = min(
            SIZE,
            int(max(yy.max(), ny.max())) + LAG + 1,
        )

        x0 = max(
            0,
            int(min(xx.min(), nx.min())) - LAG,
        )

        x1 = min(
            SIZE,
            int(max(xx.max(), nx.max())) + LAG + 1,
        )

        sl = np.s_[y0:y1, x0:x1]

        old_local = _pair_difference(
            labels[sl] > 0
        )

        # Tentative rigid relocation.
        labels[yy, xx] = 0
        labels[ny, nx] = label_id

        new_local = _pair_difference(
            labels[sl] > 0
        )

        proposed_pair_difference = (
            pair_difference + new_local - old_local
        )

        new_centroid = np.array(
            [ny.mean(), nx.mean()],
            dtype=float,
        )

        (
            new_distances,
            proposed_nearest_ids,
            proposed_nearest_sq,
            proposed_nn_mean,
        ) = _updated_nearest(
            centroids,
            distance_matrix,
            nearest_ids,
            nearest_sq,
            index,
            new_centroid,
        )

        proposed_loss = _spatial_loss(
            proposed_pair_difference,
            proposed_nn_mean,
        )

        delta = proposed_loss - current_loss

        # A small, decaying temperature permits escape from
        # local packing barriers. The best visited state is retained.
        temperature = (
            0.0025 * (1.0 - progress)**2
        )

        accept = delta <= 0.0

        if not accept and temperature > 1e-12:
            accept = (
                rng.random()
                < np.exp(-delta / temperature)
            )

        if accept:
            components[index] = (ny, nx)
            centroids[index] = new_centroid

            distance_matrix[index, :] = new_distances
            distance_matrix[:, index] = new_distances

            nearest_ids = proposed_nearest_ids
            nearest_sq = proposed_nearest_sq

            pair_difference = proposed_pair_difference
            nn_mean = proposed_nn_mean
            current_loss = proposed_loss

            if current_loss < best_loss:
                best_loss = current_loss
                best = labels > 0

        else:
            # Restore the original component exactly.
            labels[ny, nx] = 0
            labels[yy, xx] = label_id

    return best


def _adapt_candidate(rng, settings, metrics):
    """
    Adapt packing morphology using only the defined visible descriptors.

    Spatial rearrangement handles directional S2 and centroid spacing
    directly, reducing reliance on indirect aspect-ratio adjustments.
    """
    radius, spread, contact, aspect, strength = settings

    count_error = (
        metrics["fiber.complete"]
        - TARGETS["fiber.complete"]
    )

    mean_error = (
        TARGETS["fiber.diameter_mean_px"]
        - metrics["fiber.diameter_mean_px"]
    )

    spread_error = (
        TARGETS["fiber.diameter_sd_px"]
        - metrics["fiber.diameter_sd_px"]
    )

    anisotropy_error = (
        TARGETS["fiber.S2_x_minus_y_8"]
        - metrics["fiber.S2_x_minus_y_8"]
    )

    nn_error = (
        TARGETS["fiber.centroid_nn_mean_px"]
        - metrics["fiber.centroid_nn_mean_px"]
    )

    proposed = (
        radius
        + 0.0015 * count_error
        + 0.15 * mean_error
        + rng.normal(0.0, 0.055),

        spread
        + 0.12 * spread_error
        + rng.normal(0.0, 0.045),

        contact
        + 0.00070 * count_error
        + 0.040 * spread_error
        + rng.normal(0.0, 0.022),

        aspect
        + 2.0 * anisotropy_error
        + rng.normal(0.0, 0.070),

        strength
        + 0.10 * nn_error
        + rng.normal(0.0, 0.100),
    )

    return tuple(
        float(np.clip(value, lower, upper))
        for value, (lower, upper)
        in zip(proposed, CANDIDATE_BOUNDS)
    )


def generate_microstructure(seed, parameters):
    parameters = parameters.copy()

    counts = parameters.pop(
        "phase_counts", PHASE_COUNTS.copy()
    )

    if not isinstance(counts, dict):
        raise ValueError(
            "Expected native phase counts as a dictionary"
        )

    if set(counts) != {"0", "1", "2"}:
        raise ValueError(
            "Expected native string phase IDs '0', '1', and '2'"
        )

    if any(
        type(value) is not int or value <= 0
        for value in counts.values()
    ):
        raise ValueError(
            "Expected positive integer native phase counts"
        )

    if sum(counts.values()) != SIZE**2:
        raise ValueError(
            "Native phase counts must sum to 65536"
        )

    target_area = counts["1"]
    target_void = counts["2"]

    options = DEFAULTS | parameters

    if options.keys() != DEFAULTS.keys():
        raise ValueError(
            "Unknown F1 parameter"
        )

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError(
            "Unknown fiber organization"
        )

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if (
            type(value) not in (int, float)
            or not lower <= value <= upper
        ):
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    rng = np.random.default_rng(seed)

    void = None

    for _ in range(MAX_VOID_FIELDS):
        candidate_void = _make_voids(
            rng,
            options["void_dispersion"],
            target_void,
        )

        if _void_is_admissible(
            _core(candidate_void), target_void
        ):
            void = candidate_void
            break

    if void is None:
        raise RuntimeError(
            "F1_EXT_04_R1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED"
        )

    original_void_core = _core(void).copy()

    best_fiber = None
    best_void = None
    best_score = np.inf
    best_settings = None
    best_metrics = None

    for k in range(MAX_CANDIDATES):
        if k < len(INITIAL_CANDIDATES):
            settings = INITIAL_CANDIDATES[k]

        elif best_settings is None:
            settings = (
                rng.uniform(3.60, 4.20),
                rng.uniform(0.55, 0.90),
                rng.uniform(0.20, 0.36),
                rng.uniform(1.10, 1.65),
                rng.uniform(0.75, 1.40),
            )

        else:
            settings = _adapt_candidate(
                rng,
                best_settings,
                best_metrics,
            )

        fiber, proposals_used = _pack_fibers(
            rng,
            void,
            settings,
            options,
            target_area,
        )

        if int(fiber.sum()) != target_area:
            continue

        if np.any(fiber & original_void_core):
            continue

        if not _phase_is_admissible(
            fiber, 128, 0.03
        ):
            continue

        candidate_void_core = original_void_core.copy()

        # Axis exchange preserves composition, connectivity, region
        # areas, centroid distances, and diameter statistics.
        # It changes only the sign of the directional S2 difference
        # among the supplied visible descriptors.
        #
        # This is preferable to assuming that greater horizontal
        # particle elongation necessarily increases finite S2_x-S2_y.
        if _pair_difference(fiber) < 0:
            fiber = fiber.T.copy()
            candidate_void_core = candidate_void_core.T.copy()

        initial_metrics = _fiber_descriptors(fiber)

        if initial_metrics is None:
            continue

        # Preserve an admissible unrefined fallback.
        void_metrics = _void_descriptors(
            candidate_void_core
        )

        initial_full_metrics = initial_metrics | void_metrics
        initial_score = _score(initial_full_metrics)

        if initial_score < best_score:
            best_fiber = fiber.copy()
            best_void = candidate_void_core.copy()
            best_score = initial_score
            best_settings = settings
            best_metrics = initial_full_metrics

        # Packing and rearrangement together cannot exceed the
        # registered 22,000 placement-proposal limit.
        remaining_budget = (
            MAX_PROPOSALS - proposals_used
        )

        refinement_budget = min(
            remaining_budget,
            MAX_REARRANGEMENT_PROPOSALS,
        )

        refined = _refine_spatial_structure(
            rng,
            fiber,
            candidate_void_core,
            refinement_budget,
        )

        if int(refined.sum()) != target_area:
            continue

        if np.any(refined & candidate_void_core):
            continue

        if not _phase_is_admissible(
            refined, 128, 0.03
        ):
            continue

        refined_metrics = _fiber_descriptors(refined)

        if refined_metrics is None:
            continue

        # Explicitly verify the intended morphological invariants.
        if (
            refined_metrics["fiber.complete"]
            != initial_metrics["fiber.complete"]
        ):
            continue

        if not np.isclose(
            refined_metrics["fiber.diameter_mean_px"],
            initial_metrics["fiber.diameter_mean_px"],
            rtol=0.0,
            atol=1e-10,
        ):
            continue

        if not np.isclose(
            refined_metrics["fiber.diameter_sd_px"],
            initial_metrics["fiber.diameter_sd_px"],
            rtol=0.0,
            atol=1e-10,
        ):
            continue

        metrics = refined_metrics | void_metrics
        score = _score(metrics)

        if score < best_score:
            best_fiber = refined.copy()
            best_void = candidate_void_core.copy()
            best_score = score
            best_settings = settings
            best_metrics = metrics

    if best_fiber is None or best_void is None:
        raise RuntimeError(
            "F1_EXT_04_R1_BOUNDED_PACKING_EXHAUSTED"
        )

    result = np.zeros(
        (SIZE, SIZE), dtype=np.uint8
    )

    result[best_fiber] = 1
    result[best_void] = 2

    observed = np.bincount(
        result.ravel(), minlength=3
    )

    expected = np.array(
        [
            counts["0"],
            counts["1"],
            counts["2"],
        ],
        dtype=np.int64,
    )

    if not np.array_equal(observed, expected):
        raise RuntimeError(
            "F1_EXT_04_R1_EXACT_COMPOSITION_FAILURE"
        )

    if not _solid_is_admissible(result == 2):
        raise RuntimeError(
            "F1_EXT_04_R1_SOLID_CONNECTIVITY_FAILURE"
        )

    if not _phase_is_admissible(
        result == 1, 128, 0.03
    ):
        raise RuntimeError(
            "F1_EXT_04_R1_FIBER_TOPOLOGY_FAILURE"
        )

    if not _void_is_admissible(
        result == 2, target_void
    ):
        raise RuntimeError(
            "F1_EXT_04_R1_VOID_TOPOLOGY_FAILURE"
        )

    return result
