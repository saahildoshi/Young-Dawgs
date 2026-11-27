# Source-derived mechanism ablations

The frozen geometry-only study evaluated 192 slots. It compared exact captured C1/C2 r1 replay, the historical representation, retargeting with unchanged packing, four widened controls, separate ranked fiber and void geometries, and their combination. The selected discovery case used eight common seeds. The three other known fields each used four for retrospective transfer.

| F1_EXT_02 method | Valid / 8 | Visible loss | Strict withheld loss |
| --- | ---: | ---: | ---: |
| Original | 8 | 1.130 | 0.564 |
| Original, ceiling of six packs | 8 | 1.141 | 0.576 |
| Original, field-conditioned targets | 8 | 0.817 | 0.373 |
| Best of four wider original diagnostics by withheld score | 8 | 0.530 | 0.260 |
| Ranked fiber | 8 | 0.487 | 0.233 |
| Ranked void | 8 | 0.687 | 0.516 |
| Combined ranked mechanisms | 8 | 0.053 | 0.170 |
| Combined, ceiling of six packs | 8 | 0.059 | 0.166 |
| Authentic C1 r1, historical cap | 8 | 0.005 | 0.159 |
| Authentic C1 r1, ceiling of six packs | 8 | 0.010 | 0.156 |
| Authentic C2 r1, historical cap | 8 | 0.011 | 0.200 |
| Authentic C2 r1, ceiling of six packs | 8 | 0.014 | 0.206 |

The original controls recovered a meaningful share of the improvement once allowed to use smaller, tighter and less merging fibers. The rank-based combination still improved F1_EXT_02 beyond every tested original setting. This supports a mixed explanation within the tested settings. The finite search cannot rule out another original parameter combination. The gain remained at a ceiling of six pack calls. Pack opportunities are matched at the outer loop. Center attempts, RNG consumption and cost per opportunity differ between algorithms.

The strict-loss improvement of ranked fiber and the combination was specific to the low-fiber F1_EXT_02 case. They exhausted bounded packing on all 24 retrospective slots across the higher-fiber fields. The broadened original setting tested retrospectively also failed its 12 slots. All 36 failures are recorded. Ranked void alone passed all retrospective slots. Its strict-loss changes relative to baseline were −0.032, −0.078 and +0.042 for F1_EXT_01, F1_EXT_03 and F1_EXT_04, where negative means improved reconstruction. It met the registered transfer criterion and is the single mechanism advanced to hybrid qualification. The strong combined F1_EXT_02 improvement remains a selected-case result.

Forty-eight additional instrumented replays reproduced the retained pixels exactly. Original, C1 and C2 averaged 29,159, 37,921 and 44,889 tested center proposals at their historical ceilings. At six packing opportunities they averaged 14,212, 26,599 and 21,126. The researcher-integrated combination averaged 29,125 proposals at 12 opportunities and 14,607 at six. Its substantially lower F1_EXT_02 strict loss therefore persisted at comparable numbers of interior and boundary center proposals. Different raster tests and random draws preclude a claim of identical computational work.

The baseline ablation counter reports outer packing calls directly. The separate profiler supplies comparable center counts and fixes the interpretation of zero-valued uninstrumented entries in the raw hybrid wrapper. Original terminal overshoot removes the outermost pixels from the last section. C1 assigns exact complete and boundary area totals prospectively, while C2 uses exact templates and rejects packings that miss their allocation. Inputs and outputs were identical between the instrumented and original replay. RNG draw sequences differ between algorithms and total generator draws were not independently metered.
