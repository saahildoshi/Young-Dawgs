# Results

All 144 geometry-only calibration attempts passed the unchanged P3 feasibility rules. The H2 scalar reduction passed a prospective equivalence-of-extraction check against actual five-checkpoint native results on all four calibration geometries. The H1/H2 measurements quantify mesh sensitivity independently of that extraction check.

## Optimization outcomes

| Target | Method | Trajectories | Unique final designs | Final loss | Final 2% hits | Mean improvement (pp) | Catalog regret (pp) |
|---|---|---:|---:|---:|---:|---:|---:|
| A | LLM-IF | 6 | 3 | 1.071% | 88.889% | +1.803 | +0.176 |
| A | LLM-NF | 6 | 3 | 1.109% | 86.111% | +1.766 | +0.214 |
| A | Model-based | 12 | 2 | 2.836% | 30.556% | +0.038 | +1.942 |
| A | Random search | 12 | 3 | 1.922% | 61.111% | +0.952 | +1.028 |
| B | LLM-IF | 6 | 2 | 1.407% | 77.778% | -0.079 | +0.398 |
| B | LLM-NF | 6 | 2 | 1.487% | 66.667% | -0.159 | +0.478 |
| B | Model-based | 12 | 2 | 1.519% | 72.222% | -0.191 | +0.510 |
| B | Random search | 12 | 2 | 1.328% | 72.222% | +0.000 | +0.319 |

## Randomized feedback comparison

| Target | Matched pairs | Mean IF − NF improvement (pp) | Median (pp) | SD (pp) | Exact p |
|---|---:|---:|---:|---:|---:|
| A | 6 | +0.038 | +0.000 | +0.093 | 1.0 |
| B | 6 | +0.080 | +0.191 | +0.691 | 0.71875 |
| Overall | 12 | +0.059 | +0.000 | +0.470 | 0.65625 |

With prespecified scoring, estimates were 5% cap +0.059 pp, 10% cap +0.059 pp, 20% cap +0.059 pp. The strict-compliance analysis retained 12 pairs with mean effect +0.059 pp. Leave-one-pair-out effects ran from +0.000 to +0.162 pp. Leave-one-held-out-seed-out effects ran from -0.069 to +0.190 pp. Seed omissions are cohort sensitivity checks. The randomization unit was the original conversation.

The balanced final-selection verification produced 4 distinct native configuration comparisons. The subset provided comparable H1/H2 evidence for 5 matched pairs on the registered confirmation seed. Complete native fields and compact energy summaries are retained.
