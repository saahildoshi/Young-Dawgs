# Native mechanical and stress specifications

The native PLANE182 plane-stress model uses an illustrative 10:1 stiffness contrast and normalized square envelope. Void cells have no solid elements. Every admitted component must span the opposing displacement boundaries and receives a tangential pin at its leftmost retained bottom node. Distinct components with diagonal-only bridges fail. Diagonal vertices may be shared within an otherwise edge-connected component, with potential local mesh sensitivity.

The deck exports S,EQV using ETABLE AVG element-centroid output. Phase percentiles use first cumulative-area crossing after stable stress sorting. The v0.7.7 matrix stress objective uses Q95 normalized by envelope nominal stress. Figure S1 sums area times normalized equivalent stress in each 16-by-16 source-pixel block and uses a separate dimensionless energy share. It does not divide the stress integral by block area.

Five original and three new predetermined first-seed H2 slots stopped at geometry. No MCRpy geometry proceeded to ANSYS under either configuration. P3 was registered for structural evaluation alone.

[Mechanical source](../../metamaterial_eval/simulation/three_phase_elastic.py) · [ETABLE convention](https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/ans_cmd/Hlp_C_ETABLE.html)
