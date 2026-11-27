from scripts.v078_cohort import COHORT
from scripts.v078_mechanics import check_protocol, score_pair
from scripts.v078_sources import sha


def test_mechanical_scores_use_two_directions_and_preserve_failed_slots():
    score = score_pair(970, 1030, 1000, 1000, [.05, .1, .2])
    assert score["complete"]
    assert abs(score["joint_error"] - .03) < 1e-12
    assert score["X_bias"] < 0 < score["Y_bias"]
    assert not score["joint_hit_2"]
    missing = score_pair(None, 1000, 1000, 1000, [.05, .1, .2])
    assert missing["joint_error"] is None
    assert missing["loss_by_cap"] == {"0.05": .05, "0.1": .1, "0.2": .2}


def test_resource_and_mesh_plan_preserves_registered_fields():
    plan = check_protocol()
    assert plan["cohort_sha256"] == sha(COHORT)
    assert plan["mesh_levels"] == [1, 2, 3]
    assert set(plan["full_curve_cases"]) <= set(plan["refinement_cases"])
    assert plan["resource_limits"]["raw_storage_budget_bytes"] > plan["registration_resources"]["estimated_worst_case_bytes"]
    assert plan["resource_limits"]["maximum_native_jobs"] == 2 * plan["registration_resources"]["source_solve_ceiling"]
