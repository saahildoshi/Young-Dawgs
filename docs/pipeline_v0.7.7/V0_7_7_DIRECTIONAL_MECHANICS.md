# Directional licensed plane-stress mechanics

The selected H2 extraction route is **scalar**. For X loading, a 90° counterclockwise rotation maps original array X to the licensed Y solution frame. A normalized full specimen area converts signed reaction to positive compressive engineering stress. Each model uses explicit empty void cells, perfect solid bonding, plane stress and one lateral pin per connected solid. Both axes use the same illustrative material constants.

The native checks cover prescribed displacement, phase areas, connectivity, reaction equilibrium, energy closure, strain and stress constitutive agreement, and independent extraction from the database and result files. The homogeneous, parallel-solid, parallel-void and local-void controls ran in both directions. The first three have analytical stiffness checks.

| Case | Modulus (MPa) | Q90 ratio | Q95 ratio | Q99 ratio |
| --- | --- | --- | --- | --- |
| F00_X_1_full | 2153.495 | 1.12250 | 1.26608 | 1.59719 |
| F00_X_2_full | 2105.703 | 1.14622 | 1.29387 | 1.64274 |
| F00_X_2_scalar | 2105.703 | 1.14622 | 1.29387 | 1.64274 |
| F00_Y_1_full | 2093.278 | 1.13751 | 1.29737 | 1.67294 |
| F00_Y_2_full | 2047.258 | 1.16370 | 1.32631 | 1.72563 |
| F00_Y_2_scalar | 2047.258 | 1.16370 | 1.32631 | 1.72563 |
| F05_X_1_full | 2186.514 | 1.09984 | 1.25707 | 1.62071 |
| F05_X_2_full | 2138.266 | 1.12767 | 1.28705 | 1.67484 |
| F05_X_2_scalar | 2138.266 | 1.12767 | 1.28705 | 1.67484 |
| F05_X_3_full | 2118.967 | 1.13822 | 1.29953 | 1.69962 |
| F05_Y_1_full | 2072.041 | 1.14989 | 1.30578 | 1.65450 |
| F05_Y_2_full | 2027.990 | 1.16974 | 1.33403 | 1.70802 |
| F05_Y_2_scalar | 2027.990 | 1.16974 | 1.33403 | 1.70802 |
| F05_Y_3_full | 2010.359 | 1.18062 | 1.34683 | 1.72922 |
| F09_X_1_full | 2162.155 | 1.11431 | 1.27813 | 1.63327 |
| F09_X_2_full | 2114.652 | 1.13728 | 1.30288 | 1.68426 |
| F09_Y_1_full | 2069.652 | 1.15836 | 1.31829 | 1.72934 |
| F09_Y_2_full | 2024.614 | 1.18030 | 1.34872 | 1.77603 |
| reference_X_1_full | 2304.845 | 1.04112 | 1.19897 | 1.56378 |
| reference_X_2_full | 2222.897 | 1.07862 | 1.24650 | 1.64702 |
| reference_X_2_scalar | 2222.897 | 1.07862 | 1.24650 | 1.64702 |
| reference_X_3_full | 2190.927 | 1.09636 | 1.26733 | 1.68884 |
| reference_Y_1_full | 2230.445 | 1.06992 | 1.23108 | 1.57446 |
| reference_Y_2_full | 2158.151 | 1.10300 | 1.26226 | 1.63750 |
| reference_Y_2_scalar | 2158.151 | 1.10300 | 1.26226 | 1.63750 |
| reference_Y_3_full | 2130.024 | 1.11688 | 1.28143 | 1.67413 |
