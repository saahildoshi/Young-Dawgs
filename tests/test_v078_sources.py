import numpy as np

from scripts.v070_protocol import read, sha
from scripts.v078_sources import INVENTORY, array_sha, dihedral_sha, phase_counts


def test_array_identity_and_geometry_preserving_transform_signature():
    labels = np.array([[1, 1, 5], [5, 1, 5], [5, 5, 5]], dtype=np.uint8)
    assert phase_counts(labels) == {"1": 3, "5": 6}
    assert array_sha(labels) != array_sha(labels[:, ::-1])
    assert dihedral_sha(labels) == dihedral_sha(np.rot90(labels[:, ::-1]))
    changed = labels.copy()
    changed[1, 1] = 4
    assert dihedral_sha(labels) != dihedral_sha(changed)


def test_authenticated_inventory_preserves_archive_relationships_and_augmentation_hold():
    audit = read(INVENTORY / "AUTHENTICATED_ARCHIVES.json")
    for name, expected in audit["pair_inventory_sha256"].items():
        assert sha(INVENTORY / name) == expected
    assert audit["F1"]["whole_archive_matches_previous_v070_receipt"]
    assert audit["F1"]["dataset_sets"]["Data set I"]["paired_originals"] == 500
    assert audit["F1"]["original_pair_count"] == 2032
    assert not audit["F1"]["physical_specimen_identifiers_verified"]
    assert audit["P3"]["pairs"] == 405
    assert audit["P3"]["source_crop_stems"] == 45
    assert audit["P3"]["primary_eligible_original_fields"] == 0
    assert all(row["augmentation"] for row in read(INVENTORY / "P3_AUGMENTED_PAIRS.json"))
