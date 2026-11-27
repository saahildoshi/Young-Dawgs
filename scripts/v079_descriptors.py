"""Finite-domain, dimensionless F1 spatial descriptors."""
import numpy as np
from scipy import ndimage as ndi

ENHANCED_SCALES = {
    **{f'fiber_pair16_{axis}': .035 for axis in 'xy'},
    **{f'void_pair8_{axis}': .003 for axis in 'xy'},
    'fiber_void_proximity4': .025,
    'fiber_local_sd24': .055,
}
MECHANICAL_SCALES = {
    **{f'solid_section_q01_{axis}': .035 for axis in 'xy'},
    **{f'fiber_section_q10_{axis}': .08 for axis in 'xy'},
    'matrix_clearance_q20': .008,
    'fiber_void_proximity4': .025,
}
WITHHELD_SCALES = {
    **{f'fiber_pair27_{axis}': .035 for axis in 'xy'},
    **{f'void_chord_q75_{axis}': .035 for axis in 'xy'},
    'fiber_local_iqr48': .10,
}
DEFINITIONS = {
    'fiber_pair16': 'Mean product of fiber indicators 16 pixels apart, divided by valid pairs.',
    'void_pair8': 'Mean product of void indicators 8 pixels apart, divided by valid pairs.',
    'fiber_void_proximity4': 'Fraction of fiber pixels with Euclidean distance to a void pixel at most 4 px.',
    'fiber_local_sd24': 'SD of fiber fraction across complete, centered 24×24 blocks.',
    'solid_section_q01': 'First percentile of solid area fractions over sections orthogonal to load.',
    'fiber_section_q10': 'Tenth percentile of fiber area fractions over sections orthogonal to load.',
    'matrix_clearance_q20': 'Twentieth percentile of matrix-pixel Euclidean distance to another phase divided by N.',
    'fiber_pair27': 'Mean product of fiber indicators 27 pixels apart, divided by valid pairs.',
    'void_chord_q75': '75th percentile of complete contiguous void-run lengths divided by N.',
    'fiber_local_iqr48': 'Interquartile range of fiber fraction across complete, centered 48×48 blocks.',
}


def _finite_pair(mask, lag, axis):
    along = mask if axis == 'x' else mask.T
    return float(np.mean(along[:, :-lag] & along[:, lag:]))


def _blocks(mask, width):
    n = len(mask) // width
    offset = (len(mask) - n * width) // 2
    crop = mask[offset:offset + n * width, offset:offset + n * width]
    return crop.reshape(n, width, n, width).mean(axis=(1, 3)).ravel()


def _void_chords(mask):
    # Complete runs exclude those intersecting the domain boundary.
    lengths = []
    for row in mask:
        step = np.diff(np.r_[False, row, False].astype(np.int8))
        starts, ends = np.flatnonzero(step == 1), np.flatnonzero(step == -1)
        complete = (starts > 0) & (ends < len(row))
        lengths.extend((ends[complete] - starts[complete]).tolist())
    return float(np.quantile(lengths, .75) / len(mask)) if lengths else None


def describe(labels, *, include_withheld=False):
    """Measure X along columns and Y along rows, with zero wraparound."""
    if labels.shape != (256, 256) or not np.isin(labels, (0, 1, 2)).all():
        raise ValueError('Expected a 256² F1 categorical field')
    fiber, void, matrix = labels == 1, labels == 2, labels == 0
    have_void, have_fiber, have_matrix = void.any(), fiber.any(), matrix.any()
    proximity = float(np.mean(ndi.distance_transform_edt(~void)[fiber] <= 4)) if have_void and have_fiber else 0.
    clearance = float(np.quantile(ndi.distance_transform_edt(matrix)[matrix], .2) / len(labels)) if (
        have_matrix and not matrix.all()) else None
    output = {'fiber_void_proximity4': proximity, 'matrix_clearance_q20': clearance,
              'fiber_local_sd24': float(_blocks(fiber, 24).std())}
    for axis, reduction in (('x', 0), ('y', 1)):
        output.update({
            f'fiber_pair16_{axis}': _finite_pair(fiber, 16, axis),
            f'void_pair8_{axis}': _finite_pair(void, 8, axis),
            f'solid_section_q01_{axis}': float(np.quantile((~void).mean(axis=reduction), .01)),
            f'fiber_section_q10_{axis}': float(np.quantile(fiber.mean(axis=reduction), .10)),
        })
        if include_withheld:
            output[f'fiber_pair27_{axis}'] = _finite_pair(fiber, 27, axis)
            output[f'void_chord_q75_{axis}'] = _void_chords(void if axis == 'x' else void.T)
    if include_withheld:
        q1, q3 = np.quantile(_blocks(fiber, 48), [.25, .75])
        output['fiber_local_iqr48'] = float(q3 - q1)
    return output
