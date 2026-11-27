# Technical summary for Dr. Wang

F1 used an authenticated transverse carbon-fiber/PEEK micrograph and approximate three-phase annotation. A fixed generator varied fiber-section size spread, center organization, pore lobe spacing and spatial association while preserving exact composition. The licensed X/Y plane-stress route retained empty voids and native phase and matrix stress evidence.

Qualified objectives were T1, T2. The common vertical calibration target was 2078 MPa. Observed task gains and descriptive comparators are reported below.

| Task | Pairs | Mean effect (pp) | Median (pp) | Between-pair SD (pp) | Exact p | IF / NF / ties |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 6 | -0.206 | -0.206 | 0.240 | 0.25000 | 3 / 3 / 0 |
| T2 | 6 | 0.027 | 0.042 | 0.048 | 0.21875 | 5 / 1 / 0 |

The prespecified three-task contrast was unavailable because the full task set did not qualify.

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

| Study | Independent pairs | Matched effect (pp) | Exact p |
| --- | --- | --- | --- |
| Historical P3 v0.7.6 | 12 | 0.059 | 0.65625 |
| Registered F1 v0.7.7 | 12 | -0.090 | 0.23193 |

The most direct publication-critical experiment is independent specimen-level field replication. A contemporaneous P3/F1 crossed-task design would be needed for an attribution to material family. A query-budget experiment is needed only for claims about an optimum number of design queries.
