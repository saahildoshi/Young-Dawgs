# P3 controlled inverse-design benchmark

The v0.7.6 study asks whether mechanical feedback improves selection from a fixed parametric microstructure catalog. The design separates model decisions from generator validity by holding the generator and candidate space constant. The two tasks target apparent vertical moduli of 1640 and 1740 MPa in a computational, small-strain model. Licensed H2 ANSYS solves and independent RST reopening supplied all objective measurements.

Across 12 randomized conversation pairs, the mean informative-feedback advantage was +0.059 percentage points (two-sided randomization p = 0.6562). The table presents held-out accuracy alongside budget-matched random and model-based controls.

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

This evidence concerns the fixed P3 morphology catalog, those two targets, the three-turn decision budget, and the registered mechanical assumptions. Numerical sensitivity and the selected microscopy crop limit extrapolation. See the manuscript methods and figures for details.
