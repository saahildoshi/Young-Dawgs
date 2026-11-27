"""Composition-conditioned stochastic reconstruction of F1_EXT_03.

Procedural polydisperse fiber packing with controlled horizontal
organization, limited fiber merging, and two independently generated voids.
Candidate selection uses only the supplied structural descriptors.
Runtime and reconstruction accuracy have not been empirically validated.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


IDENTITY = "F1_EXT_03_COMPOSITION_CONDITIONED_V1"

SIZE = 256
PAD = 12
N = 280
HALF = 8

MAX_CANDIDATES = 12
MAX_VOID_FIELDS = 24
MAX_DISK_PROPOSALS = 21500
MAX_REPAIR_PROPOSALS = 500

PHASE_COUNTS = {"0": 35023, "1": 30344, "2": 169}

TARGETS = {
    "fiber.S2_x_minus_y_8": 0.01740486391129034,
    "fiber.centroid_nn_mean_px": 8.388865775098694,
    "fiber.complete": 500,
    "fiber.diameter_mean_px": 7.9736596688218855,
    "fiber.diameter_sd_px": 2.547483093500079,
    "void.count4": 2,
    "void.diameter_mean_px": 10.322461633068222,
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

# The parent organization is adapted to the positive horizontal S2
# difference of this field, without imposing a periodic arrangement.
ORGANIZATION = {
    "parent": (0.60, (4.5, 15.0)),
    "dispersed": (0.18, (10.0, 10.0)),
    "clustered": (0.75, (8.0, 8.0)),
    "horizontal": (0.80, (4.0, 18.0)),
    "vertical": (0.65, (18.0, 4.0)),
}

# Radius mean, radius standard deviation, desired contact probability,
# area-preserving horizontal stretch, directional organization strength.
PACKING_SETTINGS = (
    (3.40, 0.64, 0.14, 1.10, 1.00),
    (3.45, 0.72, 0.12, 1.14, 1.15),
    (3.35, 0.58, 0.18, 1.12, 0.90),
    (3.50, 0.66, 0.10, 1.16, 1.25),
    (3.40, 0.80, 0.10, 1.08, 1.10),
    (3.30, 0.58, 0.20, 1.15, 1.00),
    (3.50, 0.75, 0.14, 1.12, 0.85),
    (3.40, 0.55, 0.16, 1.19, 1.30),
    (3.45, 0.85, 0.08, 1.06, 1.00),
)


def _component_data(mask):
    labels, count = ndi.label(mask)
    areas = np.bincount(labels.ravel(), minlength=count + 1)
    areas[0] = 0

    boundary = np.unique(np.concatenate((
        labels[0, :],
        labels[-1, :],
        labels[:, 0],
        labels[:, -1],
    )))

    complete = np.ones(count + 1, dtype=bool)
    complete[0] = False
    complete[boundary] = False

    return labels, count, areas, complete


def _spans(labels):
    left = np.unique(labels[:, 0])
    right = np.unique(labels[:, -1])
    top = np.unique(labels[0, :])
    bottom = np.unique(labels[-1, :])

    spans_x = np.any(np.intersect1d(left, right) > 0)
    spans_y = np.any(np.intersect1d(top, bottom) > 0)

    return bool(spans_x), bool(spans_y)


def _component_rules(mask, max_extent, max_noise_fraction):
    if not mask.any():
        return True

    labels, count, areas, _ = _component_data(mask)

    # A conservative small-component threshold prevents isolated
    # rasterization fragments from becoming a meaningful phase fraction.
    noise_area = areas[(areas > 0) & (areas < 5)].sum()

    if noise_area > max_noise_fraction * mask.sum():
        return False

    if any(_spans(labels)):
        return False

    for extent in ndi.find_objects(labels):
        if extent is None:
            continue

        height = extent[0].stop - extent[0].start
        width = extent[1].stop - extent[1].start

        # Bounding-box diagonal is a conservative extent upper bound.
        if np.hypot(height, width) > max_extent:
            return False

    return count > 0


def _solid_is_admissible(void):
    labels, count = ndi.label(~void)

    if count != 1:
        return False

    return all(_spans(labels))


def _void_is_admissible(void, target_void):
    if int(void.sum()) != target_void:
        return False

    if not _solid_is_admissible(void):
        return False

    if target_void == 0:
        return True

    if not _component_rules(void, 80, 0.03):
        return False

    labels, count, areas, complete = _component_data(void)
    expected_count = min(2, target_void)

    if count != expected_count:
        return False

    # The supplied non-null diameter descriptor favors complete voids.
    if not np.all(complete[1:]):
        return False

    if target_void >= 10 and areas[1:].min() < 5:
        return False

    return True


def _ranked_void(rng, area, cx, cy, dispersion):
    """Rasterize one irregular, approximately elliptical void."""
    result = np.zeros((SIZE, SIZE), dtype=bool)

    if area == 0:
        return result

    radius = np.sqrt(area / np.pi)
    aspect = rng.uniform(1.05, 1.65) * np.sqrt(dispersion)

    a = radius * np.sqrt(aspect)
    b = radius / np.sqrt(aspect)

    angle = rng.uniform(0.0, 2.0 * np.pi)
    phase3, phase5 = rng.uniform(0.0, 2.0 * np.pi, 2)

    y, x = np.ogrid[:SIZE, :SIZE]

    xx = x - cx
    yy = y - cy

    u = xx * np.cos(angle) + yy * np.sin(angle)
    v = -xx * np.sin(angle) + yy * np.cos(angle)

    uu = u / max(a, 0.5)
    vv = v / max(b, 0.5)

    theta = np.arctan2(vv, uu)
    radial = np.sqrt(uu**2 + vv**2)

    perturbation = (
        1.0
        + rng.uniform(0.06, 0.15) * np.cos(3.0 * theta + phase3)
        + rng.uniform(0.03, 0.09) * np.cos(5.0 * theta + phase5)
    )

    score = radial / perturbation

    # Exact area follows from ranking an independently generated
    # geometric field, rather than from modifying target pixels.
    selected = np.argsort(
        score.ravel(), kind="stable"
    )[:area]

    result.flat[selected] = True

    return result


def _make_voids(rng, dispersion, target_void):
    padded = np.zeros((N, N), dtype=bool)

    if target_void == 0:
        return padded

    if target_void == 1:
        areas = (1,)
    else:
        split = rng.uniform(0.43, 0.57)
        first = int(np.clip(round(split * target_void), 1, target_void - 1))
        areas = (first, target_void - first)

    core = np.zeros((SIZE, SIZE), dtype=bool)

    margin = int(np.ceil(2.2 * np.sqrt(max(areas) / np.pi))) + 3

    if 2 * margin >= SIZE:
        return padded

    centers = rng.uniform(
        margin, SIZE - 1 - margin, size=(len(areas), 2)
    )

    for area, (cx, cy) in zip(areas, centers):
        local = _ranked_void(rng, area, cx, cy, dispersion)

        if np.any(local & ndi.binary_dilation(core, iterations=2)):
            return padded

        core |= local

    padded[PAD:PAD + SIZE, PAD:PAD + SIZE] = core

    return padded


def _measure_void(void):
    _, count, areas, complete = _component_data(void)

    diameters = 2.0 * np.sqrt(areas[complete] / np.pi)

    return {
        "void.count4": float(count),
        "void.diameter_mean_px": (
            float(diameters.mean()) if diameters.size else 0.0
        ),
    }


def _repair_count(rng, fiber, void, target_area):
    """Small, topology-aware growth of existing fiber boundaries."""
    deficit = target_area - int(fiber.sum())

    if deficit == 0:
        return True

    if deficit < 0 or deficit > 128:
        return False

    labels, count = ndi.label(fiber)

    if count == 0:
        return False

    padded = np.pad(labels, 1, mode="constant")

    neighbors = np.stack((
        padded[:-2, 1:-1],
        padded[2:, 1:-1],
        padded[1:-1, :-2],
        padded[1:-1, 2:],
    ))

    largest = neighbors.max(axis=0)

    # Only consider pixels adjacent to exactly one existing component.
    same_component = np.all(
        (neighbors == 0) | (neighbors == largest),
        axis=0,
    )

    candidates = (
        ~fiber
        & ~void
        & (largest > 0)
        & same_component
    )

    positions = np.argwhere(candidates)

    if not len(positions):
        return False

    adjacency_count = np.count_nonzero(neighbors, axis=0)

    # Prefer filling shallow boundary concavities to creating
    # protrusions or isolated regions.
    priority = (
        adjacency_count[candidates]
        + rng.uniform(0.0, 1.4, len(positions))
    )

    order = np.argsort(-priority, kind="stable")
    order = order[:MAX_REPAIR_PROPOSALS]

    for index in order:
        y, x = positions[index]

        values = []

        if y > 0:
            values.append(labels[y - 1, x])
        if y + 1 < SIZE:
            values.append(labels[y + 1, x])
        if x > 0:
            values.append(labels[y, x - 1])
        if x + 1 < SIZE:
            values.append(labels[y, x + 1])

        adjacent = {int(value) for value in values if value > 0}

        # Recheck after every accepted addition: no component bridging.
        if len(adjacent) != 1:
            continue

        component = next(iter(adjacent))
        fiber[y, x] = True
        labels[y, x] = component
        deficit -= 1

        if deficit == 0:
            return True

    return False


def _pack_fibers(rng, void, setting, parameters, target_area):
    radius_mean, radius_sd, contact_rate, stretch, strength = setting

    fiber = np.zeros((N, N), dtype=bool)
    inner = np.zeros((N, N), dtype=bool)
    inner[PAD:PAD + SIZE, PAD:PAD + SIZE] = True

    dy, dx = np.mgrid[-HALF:HALF + 1, -HALF:HALF + 1]

    organization = parameters["fiber_organization"]
    amplitude, sigma = ORGANIZATION[organization]

    if organization == "vertical":
        stretch = 1.0 / stretch
    elif organization == "dispersed":
        stretch = 1.0 + 0.35 * (stretch - 1.0)

    field = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=sigma,
        mode="reflect",
    )

    field /= field.std() + 1e-12

    # Add a weaker isotropic field to avoid excessively regular bands.
    secondary = ndi.gaussian_filter(
        rng.normal(size=(N, N)),
        sigma=6.0,
        mode="reflect",
    )

    secondary /= secondary.std() + 1e-12

    if void.any():
        near_void = np.exp(
            -ndi.distance_transform_edt(~void) / 4.0
        )
    else:
        near_void = np.zeros_like(field)

    density = np.exp(
        np.clip(
            amplitude * strength * field
            + 0.15 * secondary
            + parameters["fiber_void_association"] * near_void,
            -4.0,
            4.0,
        )
    )

    weights = density[HALF:-HALF, HALF:-HALF].ravel()
    width = N - 2 * HALF

    proposals = rng.choice(
        weights.size,
        size=MAX_DISK_PROPOSALS,
        p=weights / weights.sum(),
    )

    radii = np.clip(
        rng.normal(
            radius_mean,
            radius_sd * parameters["fiber_size_spread"],
            size=MAX_DISK_PROPOSALS,
        ),
        2.20,
        5.35,
    )

    offsets = rng.uniform(
        -0.5, 0.5, size=(MAX_DISK_PROPOSALS, 2)
    )

    # Most sections remain close to circular, with moderate
    # independently varying anisotropy and orientation.
    stretches = np.clip(
        stretch * np.exp(rng.normal(0.0, 0.065, MAX_DISK_PROPOSALS)),
        0.80,
        1.27,
    )

    angles = rng.normal(0.0, 0.38, MAX_DISK_PROPOSALS)
    cosines = np.cos(angles)
    sines = np.sin(angles)

    area = 0
    misses = 0
    want_contact = False

    for k, index in enumerate(proposals):
        remaining = target_area - area

        if remaining <= 45:
            break

        cy, cx = divmod(int(index), width)
        cy += HALF
        cx += HALF

        sl = np.s_[
            cy - HALF:cy + HALF + 1,
            cx - HALF:cx + HALF + 1,
        ]

        ox, oy = offsets[k]

        xx = dx - ox
        yy = dy - oy

        u = xx * cosines[k] + yy * sines[k]
        v = -xx * sines[k] + yy * cosines[k]

        dist2 = (
            (u / stretches[k])**2
            + (v * stretches[k])**2
        )

        disk = dist2 <= radii[k]**2

        local = fiber[sl]
        local_void = void[sl]
        local_inner = inner[sl]

        disk_area = np.count_nonzero(disk)
        misses += 1

        if disk_area == 0:
            continue

        overlap = np.count_nonzero(disk & local)

        if overlap > 0.11 * disk_area:
            continue

        if np.count_nonzero(disk & local_void) > 0.10 * disk_area:
            continue

        disk &= ~local_void

        fresh = disk & ~local & local_inner
        gain = int(np.count_nonzero(fresh))

        # Do not place entirely external disks or tiny crop fragments.
        if gain < 5 or gain > remaining:
            continue

        expanded = disk.copy()
        expanded[1:, :] |= disk[:-1, :]
        expanded[:-1, :] |= disk[1:, :]
        expanded[:, 1:] |= disk[:, :-1]
        expanded[:, :-1] |= disk[:, 1:]

        touching = expanded & local
        contact = bool(touching.any())

        if contact:
            if not want_contact and misses < 150:
                continue

            if organization in ("parent", "horizontal", "vertical"):
                # Favor lateral contacts for positive horizontal
                # pair correlation while retaining stochastic contacts
                # in every direction.
                tx = float(dx[touching].mean() - ox)
                ty = float(dy[touching].mean() - oy)

                if organization == "vertical":
                    unfavorable = abs(tx) > abs(ty)
                else:
                    unfavorable = abs(ty) > abs(tx)

                if unfavorable and misses < 75:
                    if rng.random() < 0.60:
                        continue

        elif want_contact and misses < 45:
            continue

        local |= disk

        area += gain
        misses = 0
        want_contact = bool(rng.random() < contact_rate)

    core = fiber[PAD:PAD + SIZE, PAD:PAD + SIZE].copy()
    core_void = void[PAD:PAD + SIZE, PAD:PAD + SIZE]

    if not _repair_count(rng, core, core_void, target_area):
        return None

    if int(core.sum()) != target_area:
        return None

    if np.any(core & core_void):
        return None

    if not _component_rules(core, 128, 0.03):
        return None

    return core


def _measure_fiber(fiber):
    labels, count, areas, complete = _component_data(fiber)

    component_ids = np.flatnonzero(complete)
    component_areas = areas[component_ids]

    diameters = 2.0 * np.sqrt(component_areas / np.pi)

    if len(component_ids) >= 2:
        yy, xx = np.nonzero(fiber)
        pixel_labels = labels[yy, xx]

        sum_y = np.bincount(
            pixel_labels,
            weights=yy,
            minlength=count + 1,
        )

        sum_x = np.bincount(
            pixel_labels,
            weights=xx,
            minlength=count + 1,
        )

        centroids = np.column_stack((
            sum_x[component_ids] / component_areas,
            sum_y[component_ids] / component_areas,
        ))

        distances, _ = cKDTree(centroids).query(centroids, k=2)
        nn_mean = float(distances[:, 1].mean())

    else:
        nn_mean = float(SIZE)

    lag = 8

    s2_x = np.mean(fiber[:, :-lag] & fiber[:, lag:])
    s2_y = np.mean(fiber[:-lag, :] & fiber[lag:, :])

    return {
        "fiber.S2_x_minus_y_8": float(s2_x - s2_y),
        "fiber.centroid_nn_mean_px": nn_mean,
        "fiber.complete": float(len(component_ids)),
        "fiber.diameter_mean_px": (
            float(diameters.mean()) if diameters.size else 0.0
        ),
        "fiber.diameter_sd_px": (
            float(diameters.std()) if diameters.size else 0.0
        ),
    }


def _score(metrics):
    """Mean absolute normalized error over all defined descriptors."""
    errors = [
        abs(metrics[name] - target) / SCALES[name]
        for name, target in TARGETS.items()
        if target is not None
    ]

    return float(np.mean(errors))


def _adaptive_setting(rng, previous_setting, metrics):
    radius, spread, contact, stretch, strength = previous_setting

    count_error = (
        metrics["fiber.complete"] - TARGETS["fiber.complete"]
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

    # Radius and contact probability jointly control component count
    # and mean equivalent diameter. Radius dispersion provides an
    # additional control independent of total phase composition.
    radius = np.clip(
        radius
        + 0.0015 * count_error
        + 0.08 * mean_error
        + rng.normal(0.0, 0.035),
        3.15,
        3.70,
    )

    contact = np.clip(
        contact
        + 0.0007 * count_error
        + 0.035 * spread_error
        + rng.normal(0.0, 0.015),
        0.04,
        0.25,
    )

    spread = np.clip(
        spread
        + 0.14 * spread_error
        + rng.normal(0.0, 0.035),
        0.40,
        1.00,
    )

    stretch = np.clip(
        stretch
        + 1.8 * anisotropy_error
        + rng.normal(0.0, 0.012),
        1.02,
        1.22,
    )

    strength = np.clip(
        strength
        + 9.0 * anisotropy_error
        + rng.normal(0.0, 0.07),
        0.65,
        1.55,
    )

    return (
        float(radius),
        float(spread),
        float(contact),
        float(stretch),
        float(strength),
    )


def _validate_parameters(parameters):
    parameters = parameters.copy()
    counts = parameters.pop("phase_counts", PHASE_COUNTS.copy())

    if not isinstance(counts, dict) or counts.keys() != PHASE_COUNTS.keys():
        raise ValueError("Expected native phase counts with string phase IDs")

    minimum = {"0": 1, "1": 1, "2": 0}

    if any(
        type(value) is not int or value < minimum[key]
        for key, value in counts.items()
    ):
        raise ValueError("Invalid native pixel phase counts")

    if sum(counts.values()) != SIZE**2:
        raise ValueError("Phase counts must sum to 65536")

    options = DEFAULTS | parameters

    if options.keys() != DEFAULTS.keys():
        raise ValueError("Unknown F1 parameter")

    if options["fiber_organization"] not in ORGANIZATION:
        raise ValueError("Unknown F1 fiber organization")

    for name, (lower, upper) in NUMERIC_BOUNDS.items():
        value = options[name]

        if type(value) not in (int, float) or not lower <= value <= upper:
            raise ValueError(
                f"F1 parameter outside registered bounds: {name}"
            )

    return counts, options


def generate_microstructure(seed, parameters):
    """Return a deterministic, finite 256 x 256 uint8 phase raster."""
    counts, options = _validate_parameters(parameters)

    target_area = counts["1"]
    target_void = counts["2"]

    rng = np.random.default_rng(seed)

    void = None
    void_metrics = None

    for _ in range(MAX_VOID_FIELDS):
        candidate = _make_voids(
            rng,
            options["void_dispersion"],
            target_void,
        )

        core = candidate[PAD:PAD + SIZE, PAD:PAD + SIZE]

        if _void_is_admissible(core, target_void):
            void = candidate
            void_metrics = _measure_void(core)
            break

    if void is None:
        raise RuntimeError("F1_BOUNDED_VOID_TOPOLOGY_EXHAUSTED")

    best = None
    best_score = np.inf
    best_metrics = None
    best_setting = None

    # Randomize the registered candidate order to avoid coupling
    # selection to a fixed sequence of stochastic realizations.
    candidate_order = rng.permutation(len(PACKING_SETTINGS))

    for k in range(MAX_CANDIDATES):
        if k < len(PACKING_SETTINGS):
            base = PACKING_SETTINGS[int(candidate_order[k])]

            setting = (
                float(base[0] + rng.normal(0.0, 0.025)),
                float(base[1] + rng.normal(0.0, 0.025)),
                float(np.clip(
                    base[2] + rng.normal(0.0, 0.012),
                    0.04,
                    0.25,
                )),
                float(base[3] + rng.normal(0.0, 0.008)),
                float(base[4] + rng.normal(0.0, 0.04)),
            )

        elif best_metrics is not None:
            setting = _adaptive_setting(
                rng,
                best_setting,
                best_metrics,
            )

        else:
            setting = (3.30, 0.85, 0.20, 1.10, 0.75)

        fiber = _pack_fibers(
            rng,
            void,
            setting,
            options,
            target_area,
        )

        if fiber is None:
            continue

        metrics = _measure_fiber(fiber)
        metrics.update(void_metrics)

        score = _score(metrics)

        if score < best_score:
            best = fiber
            best_score = score
            best_metrics = metrics
            best_setting = setting

        # Early acceptance requires simultaneous agreement across
        # the fiber descriptors, not composition alone.
        if best_score < 0.055:
            break

    if best is None:
        raise RuntimeError("F1_BOUNDED_PACKING_EXHAUSTED")

    core_void = void[PAD:PAD + SIZE, PAD:PAD + SIZE]

    result = np.zeros((SIZE, SIZE), dtype=np.uint8)
    result[best] = 1
    result[core_void] = 2

    actual_counts = np.bincount(result.ravel(), minlength=3)
    expected_counts = np.array(
        [counts["0"], counts["1"], counts["2"]],
        dtype=np.int64,
    )

    if not np.array_equal(actual_counts, expected_counts):
        raise RuntimeError("F1_EXACT_COMPOSITION_FAILURE")

    if not _component_rules(result == 1, 128, 0.03):
        raise RuntimeError("F1_FIBER_COMPONENT_FAILURE")

    if not _void_is_admissible(result == 2, target_void):
        raise RuntimeError("F1_VOID_COMPONENT_FAILURE")

    if not _solid_is_admissible(result == 2):
        raise RuntimeError("F1_SOLID_CONNECTIVITY_FAILURE")

    return result
