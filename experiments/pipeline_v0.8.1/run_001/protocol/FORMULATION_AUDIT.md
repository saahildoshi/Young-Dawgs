# Native element formulation

The resource registration used an imprecise element-technology description. The frozen source deck and native inventory are authoritative. The primary evaluator uses four-node PLANE182, `KEYOPT(1)=0` (full integration with the Image method), `KEYOPT(3)=3` (plane stress with thickness input), `KEYOPT(6)=0` (displacement formulation), and unit thickness. The registered deck identity and geometry remain as executed.

The optional ordinary plane-strain sensitivity changes `KEYOPT(3)` to 2 and retains the same unit out-of-plane thickness convention, geometry, constitutive constants, displacement, and extraction. Acceptance verifies independent native reopening and the plane-strain stress–strain identities. This comparison is a constitutive sensitivity, with no material calibration claim.
[ANSYS element reference](https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/ans_elem/Hlp_E_PLANE182.html)
