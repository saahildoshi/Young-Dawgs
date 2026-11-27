import numpy as np
import pytest

from scripts.v079_descriptors import describe


@pytest.fixture
def blank():
    return np.zeros((256, 256), dtype=np.uint8)


def test_uniform_solid_has_unit_section_and_undefined_heterophase_ligament(blank):
    metrics = describe(blank, include_withheld=True)
    assert metrics['solid_section_q01_x'] == 1
    assert metrics['solid_section_q01_y'] == 1
    assert metrics['matrix_clearance_q20'] is None
    assert metrics['fiber_pair16_x'] == 0
    assert metrics['fiber_void_proximity4'] == 0
    assert metrics['void_chord_q75_x'] is None


def test_finite_directional_void_chords_and_section_axis(blank):
    blank[64:72, 48:112] = 2
    metrics = describe(blank, include_withheld=True)
    assert metrics['void_chord_q75_x'] == 64 / 256
    assert metrics['void_chord_q75_y'] == 8 / 256
    assert metrics['solid_section_q01_y'] == .75
    assert metrics['solid_section_q01_x'] == 248 / 256
    blank[:, :] = 0
    blank[64:72, :64] = 2
    assert describe(blank, include_withheld=True)['void_chord_q75_x'] is None


def test_directionality_swaps_with_rotation_and_survives_reflection(blank):
    blank[10:110, 10:38] = 1
    blank[110:120, 30:98] = 2
    original = describe(blank, include_withheld=True)
    rotated = describe(np.rot90(blank), include_withheld=True)
    reflected = describe(blank[:, ::-1], include_withheld=True)
    for key, value in original.items():
        transformed = key[:-1] + ('y' if key[-1] == 'x' else 'x') if key.endswith(('_x', '_y')) else key
        assert rotated[transformed] == pytest.approx(value)
        assert reflected[key] == pytest.approx(value)


def test_proximity_and_known_matrix_ligament(blank):
    blank[:, :124] = 1
    blank[:, 128:] = 2
    metrics = describe(blank)
    assert metrics['matrix_clearance_q20'] == 1 / 256
    assert metrics['fiber_void_proximity4'] == 0
    blank[:, 124] = 1
    assert describe(blank)['fiber_void_proximity4'] == pytest.approx(1 / 125)


def test_disconnected_band_and_nonperiodic_indicator_pairs(blank):
    blank[:, 128:160] = 2
    assert describe(blank)['solid_section_q01_x'] == 0
    blank[:, :] = 0
    blank[80, 0] = blank[80, 240] = 1
    assert describe(blank)['fiber_pair16_x'] == 0


def test_equal_counts_clustered_and_regular_disks(blank):
    y, x = np.ogrid[:256, :256]
    regular = blank.copy()
    clustered = blank.copy()
    for i in range(4):
        for j in range(4):
            regular[(y - (24 + 62*i))**2 + (x - (24 + 62*j))**2 <= 9] = 1
            clustered[(y - (68 + 8*i))**2 + (x - (68 + 8*j))**2 <= 9] = 1
    assert regular.sum() == clustered.sum()
    assert describe(clustered)['fiber_local_sd24'] > describe(regular)['fiber_local_sd24']
    assert describe(clustered)['fiber_pair16_x'] > describe(regular)['fiber_pair16_x']
