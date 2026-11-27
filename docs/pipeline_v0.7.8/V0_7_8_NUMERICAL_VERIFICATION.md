# Paired native mesh verification

The original H2 setting subdivides each source pixel into four elements. The registered H1 and H3 runs preserve the labels using one and sixteen elements per source pixel. Geometry and direction are paired within field and compared to the corresponding reference at the same mesh level.

The largest observed H2-to-H3 absolute change in same-mesh joint error was 0.168%. 0 paired cases changed joint 2% classification. The largest observed relative modulus change was 1.555% and the largest relative matrix Q95 change was 2.111%. These observed differences characterize the registered refinement cohort.

| Native observable | Maximum H2-to-H3 relative change |
| --- | --- |
| modulus | 1.555% |
| directional_ratio | 0.283% |
| matrix_Q95 | 2.111% |
| matrix_Q90 | 1.733% |
| fiber_energy | 3.571% |

Numerical shifts can differ across global stiffness and local stress. A change between H2 and H3 provides an empirical diagnostic. Limited mesh depth and finite pixel boundaries leave continuum convergence unresolved.

F1_EXT_02 has both ChatGPT trajectories and matched calibration at all registered meshes for the first mechanical seed. The same-seed comparison ranks the methods below. The all-seed primary contrasts remain separate.

| Mesh | Same-mesh order by joint error | B minus C |
| --- | --- | --- |
| H1 | A, C, B | 0.742% |
| H2 | A, C, B | 0.652% |
| H3 | A, C, B | 0.627% |

The trend table identifies shrinking, growing, nonmonotonic and unavailable shifts for each geometry and direction. The curves retain the five solved checks, achieved strain, signed forces, elastic energies and independent reopenings.
