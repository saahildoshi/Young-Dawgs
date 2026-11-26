# v0.7.6 held-out results

All available methods were scored on their registered six-realization H2 cohorts after final decisions were frozen. A repeated selection reuses the same exact outcome. The following table counts trajectories and distinct selected configurations separately.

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

The full finite catalog was attempted: **True**. The lowest held-out loss for target A was 0.895% at D04, with held-out mean modulus 1644.68 MPa and 6/6 within ±2%. The lowest held-out loss for target B was 1.009% at D02, with held-out mean modulus 1755.69 MPa and 5/6 within ±2%. The reference minimum is a hindsight comparison against the observed registered catalog. Accepted-only scores, signed bias, both hit bands and every individual realization are included in the machine-readable tables.
