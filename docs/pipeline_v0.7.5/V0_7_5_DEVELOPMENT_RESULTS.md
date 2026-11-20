# P3 initial development results

10/12 initial ordinary ChatGPT submissions are recorded. 7/12 initial sources have verified receipts. ANSYS accepted 21/21 recorded development slots.

H1 evaluation uses seeds 6100–6102 and target 1640 MPa. The stiffness band runs from 1607.2 to 1672.8 MPa. Each trial is one conversation. Its three outputs are nested development samples.

| Trial | Capture | Feasible | Accepted | Mean modulus (MPa) | Mean absolute target error | Hits |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| V075_T01 | CAPTURE_VERIFIED | 100% | 3 | 1642.35 | 0.21% | 3 |
| V075_T02 | CAPTURE_VERIFIED | 100% | 3 | 1612.00 | 1.71% | 2 |
| V075_T03 | CAPTURE_VERIFIED | 100% | 3 | 1621.40 | 1.13% | 3 |
| V075_T04 | CAPTURE_VERIFIED | 100% | 3 | 1627.53 | 0.76% | 3 |
| V075_T05 | CAPTURE_VERIFIED | 100% | 3 | 1664.27 | 1.62% | 2 |
| V075_T06 | CAPTURE_VERIFIED | 100% | 3 | 1662.12 | 1.35% | 2 |
| V075_T07 | CAPTURE_VERIFIED | 100% | 3 | 1664.01 | 1.46% | 2 |
| V075_T08 | SUBMITTED | — | — | — | — | — |
| V075_T09 | SUBMITTED | — | — | — | — | — |
| V075_T10 | SUBMITTED | — | — | — | — | — |
| V075_T11 | UNSUBMITTED | — | — | — | — | — |
| V075_T12 | UNSUBMITTED | — | — | — | — | — |

The mean errors above use accepted development solves. These values inform matching once all 12 development evaluations are recorded. Treatment assignment and revision effects require their own evidence.

[Trial inventory](../../experiments/pipeline_v0.7.5/run_001/initial_development/INITIAL_TRIAL_INVENTORY.csv) · [Development attempts](../../experiments/pipeline_v0.7.5/run_001/initial_development/DEVELOPMENT_ATTEMPTS.csv) · [Native curve data](../../experiments/pipeline_v0.7.5/run_001/initial_development/DEVELOPMENT_NATIVE_CURVES.csv)

![P3 Development Native](../../experiments/pipeline_v0.7.5/run_001/figures/P3_DEVELOPMENT_NATIVE.png)

![P3 Development Structure](../../experiments/pipeline_v0.7.5/run_001/figures/P3_DEVELOPMENT_STRUCTURE.png)
