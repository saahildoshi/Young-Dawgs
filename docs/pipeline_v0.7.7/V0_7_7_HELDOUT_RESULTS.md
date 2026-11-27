# Independent F1 held-out realizations

The common held-out cohort contains 6 fixed realizations per measured configuration. Structure and mechanics are assessed independently by attempt. The denominator retains failed attempts and includes the same realization seeds across methods.

| Task | Method | Trajectories | Final loss (%) | Improvement (pp) | Joint hit (%) | Regret (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | IF | 6 | 1.084 | 0.000 | 83.333 | 0.425 |
| T1 | NF | 6 | 0.878 | 0.206 | 91.667 | 0.219 |
| T1 | model_based | 12 | 1.084 | 0.000 | 83.333 | 0.425 |
| T1 | physics | 12 | 2.211 | -1.127 | 83.333 | 1.551 |
| T1 | random | 12 | 1.005 | 0.079 | 90.278 | 0.345 |
| T2 | IF | 6 | 1.113 | 0.172 | 100.000 | 0.085 |
| T2 | NF | 6 | 1.139 | 0.146 | 55.556 | 0.112 |
| T2 | model_based | 12 | 1.162 | 0.123 | 50.000 | 0.134 |
| T2 | physics | 12 | 1.421 | -0.136 | 66.667 | 0.393 |
| T2 | random | 12 | 1.156 | 0.129 | 86.111 | 0.128 |

The regret denominator was the full admitted catalog.
