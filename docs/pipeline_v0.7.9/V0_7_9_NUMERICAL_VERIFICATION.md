# Matched-mesh native verification

H2 and H3 use four and sixteen PLANE182 elements per source pixel. Reference-relative error is computed at the same mesh for each pair. Planned F1_CONF_01 R0_O0 and R1_O2 selected one identical geometry, so the prospective paired zero contrast measures the identity reuse rather than the convergence of a difference between distinct geometries.

| Prospective method | H2 joint error % | H3 joint error % |
| --- | --- | --- |
| R0_O0 | 6.728 | 6.250 |
| R1_O2 | 6.728 | 6.250 |
| REF | 0.000 | 0.000 |

The prospective shared reconstruction changed from 6.728% at H2 to 6.250% at H3. The absolute shift was 0.478 percentage points. The historical maximum was 0.168 points. The newer observation exceeds the 0.20-point practical screening threshold, so a small unrefined contrast would require a mesh-matched check.

## Active ranked-void discovery controls

| Discovery field | Arm | Mesh | Ex (MPa) | Ey (MPa) | Strict structural | Joint error % |
| --- | --- | --- | --- | --- | --- | --- |
| F1_EXT_02 | ORIGINAL | 2 | 1522.614 | 1513.764 | 0.551 | 1.501 |
| F1_EXT_02 | ORIGINAL | 3 | 1515.165 | 1506.602 | 0.551 | 1.309 |
| F1_EXT_02 | RANKED_VOID | 2 | 1524.620 | 1532.735 | 0.480 | 0.818 |
| F1_EXT_02 | RANKED_VOID | 3 | 1517.431 | 1525.468 | 0.480 | 0.740 |
| F1_EXT_04 | ORIGINAL | 2 | 2201.976 | 2216.902 | 0.618 | 7.779 |
| F1_EXT_04 | RANKED_VOID | 2 | 2251.411 | 2190.314 | 0.658 | 6.180 |

| Field | Mesh | Error reduction (pp) | Strict structural reduction |
| --- | --- | --- | --- |
| F1_EXT_02 | 2 | 0.683 | 0.071 |
| F1_EXT_02 | 3 | 0.569 | 0.071 |
| F1_EXT_04 | 2 | 1.600 | -0.040 |

The discovery control has one paired ablation seed per field. Numerical sign preservation at both meshes supports interpretation of this realized geometry only. The 0.20 percentage-point practical threshold refers to prospective methods.

## Phase and fixed-pixel diagnostics

| Prospective matrix metric | Maximum H2/H3 relative shift (%) |
| --- | --- |
| elastic_energy_share | 1.759 |
| normalized_mean_axial | 1.982 |
| relative_Q90 | 1.783 |
| relative_Q95 | 1.989 |
| relative_Q99 | 2.863 |

| Fixed source-region quantity | Max H2/H3 normalized L1 tile difference (%) |
| --- | --- |
| fiber axial integral | 1.068 |
| fiber energy | 3.718 |
| matrix axial integral | 0.747 |
| matrix energy | 0.375 |
| matrix equivalent integral | 0.860 |

The two five-checkpoint Y curves provide 10 independently read native points on the reference and generated comparison. Actual displacements, reactions, final-point secant and energy appear in the curve table. Phase-level metrics are compared separately from source-tile integrals. Refinement diagnoses numerical sensitivity and does not establish continuum convergence.
