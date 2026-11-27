import numpy as np
import pytest

from scripts.v077_geometry import load_generator
from scripts.v078_sources import read, sha
from scripts.v078_transfer import LOCK, TRANSFER, adapter_path, assert_contract


def test_locked_transfer_sources_and_historical_replays():
    registered = read(LOCK)
    replay = read(TRANSFER / "HISTORICAL_REPLAY.json")
    assert replay["adapter_lock_sha256"] == sha(LOCK)
    for family in ("F1", "P3"):
        assert sha(adapter_path(family)) == registered["families"][family]["sha256"]
        assert all(row["status"] == "PIXEL_IDENTICAL" for row in replay["replay"][family])


def test_exact_composition_refuses_unknown_labels_and_invalid_parameter_counts():
    labels = np.zeros((256, 256), dtype=np.uint8)
    assert_contract(labels, {"0": 65536, "1": 0, "2": 0})
    labels[0, 0] = 4
    with pytest.raises(ValueError, match="Native counts differ"):
        assert_contract(labels, {"0": 65535, "1": 0, "2": 0})
    model = load_generator(adapter_path("F1"))
    with pytest.raises(ValueError, match="Invalid native pixel phase counts"):
        model.generate_microstructure(123, {"phase_counts": {"0": 30000, "1": 30000, "2": 0}})
