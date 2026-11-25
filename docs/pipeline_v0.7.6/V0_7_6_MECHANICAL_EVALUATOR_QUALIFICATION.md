# v0.7.6 native H2 evaluator qualification

The licensed ANSYS Mechanical APDL 2024 R1 qualification selected the **scalar** route. The maximum relative difference across the four prospective H2 comparisons was 6.66e-14. The registered tolerance was 0.05%. Across 222 inherited accepted response records, the maximum historical secant-to-slope relative difference was 7.73e-15.

| Configuration | Five-point slope (MPa) | One-point secant (MPa) | Relative difference |
|---|---:|---:|---:|
| D00 (baseline) | 1709.534651 | 1709.534651 | 6.66e-14 |
| D01 (horizontal) | 1646.503175 | 1646.503175 | 3.45e-15 |
| D06 (shape or dispersion) | 1676.252713 | 1676.252713 | 3.78e-14 |
| D02 (vertical) | 1696.122752 | 1696.122752 | 2.13e-14 |

Each row represents a separately licensed five-checkpoint solve and a separate licensed 0.5% solve on the same categorical geometry. Independent read-only RST reopening reproduced the actual exports. The qualification checks include phase assignments, fixed plane-stress settings, native mesh identity, prescribed displacements, signed reaction balance, and energy consistency. The primary one-point result is the measured secant to zero. The field figures use the separately solved five-checkpoint cases. The comparison checks reduction to one equilibrium point within this linear model. Mesh discretization is assessed separately.
