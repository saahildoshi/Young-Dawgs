from scripts.v078_cohort import COHORT
from scripts.v078_sources import read
from scripts.v078_structure import (
    FAILURE_CAP, VISIBLE_SCALES, WITHHELD_SCALES, distributions, eligible,
    reference_labels, score, verify, visible, withheld,
)


def test_descriptor_groups_are_disjoint_and_reference_is_feasible():
    protocol = verify()
    assert not (VISIBLE_SCALES.keys() & WITHHELD_SCALES.keys())
    for field, manifest in read(COHORT)["sampled_fields"].items():
        reference = reference_labels(manifest)
        policy = protocol["selection_inputs"][field]
        assert eligible(reference, policy["counts"], policy["hard_bounds"]) == []
        metrics = visible(reference)
        assert metrics == policy["visible_target"]
        hidden = withheld(reference)
        assert hidden.keys() == WITHHELD_SCALES.keys()
        assert score(hidden, hidden, WITHHELD_SCALES)["loss"] == 0
        assert distributions(reference)["fiber_nn"]


def test_missing_generated_value_is_penalized_and_absent_reference_is_omitted():
    values = score({"x": None, "y": 9}, {"x": 2, "y": None}, {"x": .5, "y": .5})
    assert values == {"loss": FAILURE_CAP, "errors_by_descriptor": {"x": FAILURE_CAP, "y": None}}
