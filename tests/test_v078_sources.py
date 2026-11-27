import numpy as np

from scripts.v070_protocol import read, sha
from scripts.v078_cohort import COHORT, PLAN, overlap, sample_members
from scripts.v078_sources import INVENTORY, REPO, array_sha, dihedral_sha, phase_counts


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


def test_crop_rectangles_are_end_exclusive():
    assert overlap([0, 0, 256, 256], [128, 0, 384, 256])
    assert not overlap([0, 0, 256, 256], [256, 0, 512, 256])


def test_sealed_source_cohort_matches_registered_draw_and_exact_native_counts():
    plan = read(PLAN)
    cohort = read(COHORT)
    assert sha(PLAN) == cohort["selection_plan_sha256"]
    fields = cohort["sampled_fields"]
    assert [value["image_member"] for value in fields.values()] == sample_members(plan)
    assert len({value["archive_filename_group"] for value in fields.values()}) == len(fields) == 4
    for value in fields.values():
        path = REPO / value["categorical_array_path"]
        labels = np.load(path, allow_pickle=False)
        assert sha(path) == value["categorical_array_sha256"]
        assert labels.shape == (256, 256) and labels.dtype == np.uint8
        assert all(int((labels == k).sum()) == value["exact_phase_counts"][str(k)] for k in (0, 1, 2))
        assert sha(path.with_name("source_image.tif")) == value["image_sha256"]
        assert sha(path.with_name("source_annotation.png")) == value["mask_sha256"]
        assert value["physical_specimen_id"] is None and value["pixel_scale_um"] is None
