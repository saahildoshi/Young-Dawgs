# Pre-experiment target calibration

The licensed private calibration used 12 catalog configurations and had 36 complete mechanical response vectors. 36 generated realizations met the exact-composition census. The common vertical target is 2078 MPa.

| Task | Qualification | Vertical (MPa) | Horizontal (MPa) | Stress limit | Weights |
| --- | --- | --- | --- | --- | --- |
| T1 | QUALIFIED | 2078 | — | Unavailable | [1.0] |
| T2 | QUALIFIED | 2078 | 2063 | Unavailable | [0.5, 0.5] |
| T3 | UNQUALIFIED | 2078 | — | Unavailable | null |

| Calibration response | Minimum | Mean | Maximum |
| --- | --- | --- | --- |
| E_y_MPa | 2049.038 | 2080.302 | 2136.646 |
| E_x_MPa | 2017.550 | 2071.558 | 2102.892 |
| S_y | 1.279 | 1.309 | 1.344 |

| Task | Lowest-loss design | Joint 2% hits | Attempts | Increasing calibration loss |
| --- | --- | --- | --- | --- |
| T1 | F11 | 35 | 36 | F11, F09, F07, F01, F03, F00, F08, F02, F10, F04, F05, F12 |
| T2 | F10 | 34 | 36 | F10, F01, F11, F09, F00, F07, F08, F03, F02, F05, F04, F12 |

The competitive-design matrix stress spread was 1.309%. The observed paired mesh shift was 1.496%.

Target rules were frozen before calibration. T2 requires measurable directional-ratio variation, rank changes, and imperfect rank correlation between moduli. T3 requires a qualified stress metric, separation larger than the paired mesh shift, and a joint hit in calibration. Private responses stayed with the evaluator.

The complete target qualification diagnostics are in TASKS_FROZEN.json. An available stress measurement alone cannot establish a resolved stiffness–stress trade-off. The registered three-task contrast requires qualification of all three tasks.
