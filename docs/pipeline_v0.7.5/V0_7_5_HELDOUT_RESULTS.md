# Held-out P3 outcomes

All 144 registered H1 attempts were accounted for. 126 returned arrays with the
registered shape, dtype and labels. 126 had exact composition. The morphology gate
accepted 126, and native mechanics accepted 126. Full six-output qualifications
including diversity were 11 initial and 10 revised generators.
The diversity check passed for 11 initial and 10 revised generators.
There were 92 accepted target-band hits. Generation dispositions were
CODE_AUDIT_FAILED (6), EXECUTION_ERROR (12), GENERATED (126).
H1 mechanical dispositions were
ACCEPTED_NATIVE_RESULT (126), NOT_SOLVED_STRUCTURALLY_INFEASIBLE (18).

| Conversation | Arm | Initial feasible | Initial accepted/hits | Initial loss (%) | Revision feasible | Revision accepted/hits | Revision loss (%) | Improvement (pp) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| V075_T01 | IF | 6 | 6/6 | 0.609 | 6 | 6/6 | 0.664 | -0.055 |
| V075_T02 | NF | 6 | 6/1 | 2.186 | 0 | 0/0 | 10.000 | -7.814 |
| V075_T03 | NF | 6 | 6/4 | 1.171 | 6 | 6/1 | 2.629 | -1.458 |
| V075_T04 | IF | 6 | 6/6 | 0.647 | 6 | 6/6 | 0.428 | 0.219 |
| V075_T05 | IF | 6 | 6/4 | 1.463 | 0 | 0/0 | 10.000 | -8.537 |
| V075_T06 | NF | 6 | 6/4 | 2.033 | 6 | 6/0 | 3.902 | -1.869 |
| V075_T07 | IF | 6 | 6/5 | 1.191 | 6 | 6/5 | 0.623 | 0.568 |
| V075_T08 | IF | 6 | 6/5 | 1.456 | 6 | 6/6 | 0.937 | 0.519 |
| V075_T09 | NF | 6 | 6/6 | 0.840 | 6 | 6/6 | 0.861 | -0.021 |
| V075_T10 | NF | 6 | 6/6 | 1.326 | 6 | 6/3 | 1.799 | -0.472 |
| V075_T11 | NF | 0 | 0/0 | 10.000 | 6 | 6/5 | 1.132 | 8.868 |
| V075_T12 | IF | 6 | 6/1 | 4.311 | 6 | 6/6 | 0.916 | 3.395 |

Each script has six registered slots. The loss averages capped absolute target errors
and registered failures across all six. The target-band comparison uses 1607.2–1672.8 MPa.

[Attempt table](../../experiments/pipeline_v0.7.5/run_001/script_level_analysis/HELDOUT_ATTEMPTS.csv) ·
[Native curves](../../experiments/pipeline_v0.7.5/run_001/script_level_analysis/NATIVE_CURVES.csv) ·
[Diversity and timing by generator](../../experiments/pipeline_v0.7.5/run_001/script_level_analysis/STRUCTURAL_DIAGNOSTICS.csv) ·
[Measured descriptor changes](../../experiments/pipeline_v0.7.5/run_001/script_level_analysis/MORPHOLOGY_CHANGE.csv) ·
[Initial and revised target loss](../../experiments/pipeline_v0.7.5/run_001/figures/P3_HELDOUT_INITIAL_REVISED_LOSS.png)

Descriptor means use available generated arrays with defined measurements. Generation times
cover the first call and include its internal search. Internal candidate counts were unavailable
from the registered output interface. Source and per-attempt files preserve the observable failures.

## Per-generator mechanical results

| Conversation | Arm | Initial mean (MPa) | Initial SD (MPa) | Initial accepted-only error (%) | Initial unaccepted | Revised mean (MPa) | Revised SD (MPa) | Revised accepted-only error (%) | Revised unaccepted |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| V075_T01 | IF | 1637.942 | 12.720 | 0.609 | 0 | 1647.620 | 12.406 | 0.664 | 0 |
| V075_T02 | NF | 1604.149 | 11.771 | 2.186 | 0 | — | — | — | 6 |
| V075_T03 | NF | 1620.793 | 11.660 | 1.171 | 0 | 1683.122 | 12.531 | 2.629 | 0 |
| V075_T04 | IF | 1631.182 | 9.442 | 0.647 | 0 | 1635.414 | 9.096 | 0.428 | 0 |
| V075_T05 | IF | 1661.629 | 22.084 | 1.463 | 0 | — | — | — | 6 |
| V075_T06 | NF | 1673.335 | 6.301 | 2.033 | 0 | 1703.994 | 15.952 | 3.902 | 0 |
| V075_T07 | IF | 1652.585 | 19.941 | 1.191 | 0 | 1631.660 | 15.155 | 0.623 | 0 |
| V075_T08 | IF | 1663.876 | 8.368 | 1.456 | 0 | 1655.371 | 8.540 | 0.937 | 0 |
| V075_T09 | NF | 1648.366 | 14.637 | 0.840 | 0 | 1628.496 | 11.652 | 0.861 | 0 |
| V075_T10 | NF | 1618.246 | 5.241 | 1.326 | 0 | 1669.498 | 15.742 | 1.799 | 0 |
| V075_T11 | NF | — | — | — | 6 | 1621.428 | 11.622 | 1.132 | 0 |
| V075_T12 | IF | 1710.696 | 29.369 | 4.311 | 0 | 1654.715 | 10.675 | 0.916 | 0 |
