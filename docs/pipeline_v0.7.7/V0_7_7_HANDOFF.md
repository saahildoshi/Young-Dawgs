# Young Dawgs F1 research handoff

## F1 representation and mechanics

The authenticated Fernhout Dataset I 256 × 256 field is `Data set I/Original data set/Images/2_3_2_L_cut_128_15616.tif`. The original TIFF and approximate categorical mask matched the archived sources. The prepared arrays contain 34,585 matrix pixels, 29,668 transverse fiber-section pixels, and 1,283 explicit void pixels. Fiber outlines approximate circles and voids use thresholded labels. A physical pixel scale and representative-volume status are unestablished.

The fixed generator adapts the authenticated F1_C_02 revision 1 answer. It varies fiber size dispersion, center organization, pore-lobe spacing, and near-pore placement. Fourteen of sixteen candidate IDs qualified on all morphology seeds, and twelve entered the native study under the frozen capacity rule. The independent held-out table records exact composition and morphology dispositions by seed.

Both directions passed the native controls. The primary H2 route is scalar. Void cells contain no solid elements. Independent native reopening verified curves and fields. In complete held-out realizations, Ey spans 2024.538–2114.744 MPa, Ex spans 2045.159–2151.117 MPa, and matrix Q95 divided by nominal Y stress spans 1.278–1.353. Both preregistered geometries completed the bounded H3 checks. See [mechanics](V0_7_7_DIRECTIONAL_MECHANICS.md) and [stress qualification](V0_7_7_STRESS_METRIC_QUALIFICATION.md).

## Calibrated tasks and genuine decisions

T1 targets Ey = 2078 MPa. T2 adds Ex = 2063 MPa, with equal weights. The private three-seed catalog calibration set the vertical target from the 35th percentile and selected the horizontal target by its rank changes and joint feasibility. At 2%, T1 hit on 35 of 36 realizations and T2 on 34 of 36. The Ex/Ey spread (1.884%) exceeded the paired refinement change (0.141%).

T3 remained unqualified. The competitive Q95 spread was 1.309%, below the 1.496% paired refinement shift. A stress limit was never registered. See [target registration](V0_7_7_TARGET_REGISTRATION.md).

The study retained 120 genuine replies across 24 original ordinary ChatGPT conversations. All continuations preserve their original IDs. Each chat had four development queries and a fifth final recommendation. Private evaluation of the initial choices preceded randomization within 12 exact-start pairs. Decisions, exact response hashes, and packet identities are in the [experiment record](V0_7_7_LLM_EXPERIMENT.md).

The user moved all study chats into Pipeline Tests during the feedback rounds. The assigned-cohort comparison retains them, and the strict standalone sensitivity has no eligible pairs. Unobserved project context may have carried information between chats.

## Held-out performance and feedback

All policies used four queries from the same matched starts. Random search used seeded catalog samples. The GP policy used observed task losses, and the physics policy combined geometry and illustrative material priors with task-relevant development responses. Mechanical appendices distinguish the assigned ChatGPT arms. See [comparator policies](V0_7_7_CONVENTIONAL_OPTIMIZERS.md).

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

| Task | Lowest mean loss | Physics minus NF loss (pp) | GP minus IF loss (pp) |
| --- | --- | --- | --- |
| T1 | NF | 1.333 | 0.000 |
| T2 | IF | 0.282 | 0.049 |

Across 12 assigned pairs, mechanical feedback changed mean improvement by -0.090 pp (exact p = 0.23193). The measured comparison leaves an overall or task-dependent advantage unresolved.

| Task | Pairs | Mean effect (pp) | Median (pp) | Between-pair SD (pp) | Exact p | IF / NF / ties |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 6 | -0.206 | -0.206 | 0.240 | 0.25000 | 3 / 3 / 0 |
| T2 | 6 | 0.027 | 0.042 | 0.048 | 0.21875 | 5 / 1 / 0 |

The prespecified three-task contrast was unavailable because the full task set did not qualify.

The effect ranged from -0.111 to -0.068 pp on omitting one pair, -0.209 to +0.013 pp on omitting one seed, and -0.090 to -0.090 pp across the 5%, 10%, and 20% failure caps. The maximum observed absolute mesh-induced task-loss shift was 2.289 pp, with 4 joint 2% hit-status changes.

71 of 72 measured catalog realizations had a complete mechanics vector, with dispositions {'ACCEPTED': 71, 'MECHANICAL_INCOMPLETE': 1}. All-attempt losses and regret are in the above table. The tightly scoped finite-catalog results establish where registered targets can be reached under the model. Shared measurements and project context limit claims about feedback advantages. See [held-out outcomes](V0_7_7_HELDOUT_RESULTS.md) and [mesh sensitivity](V0_7_7_NUMERICAL_VERIFICATION.md).

All 72 held-out label arrays qualified against the frozen morphology rules. F02 at seed 9302 retained a failed independent X-direction result reopening and received the registered incomplete-vector penalty. The development partition separately retained the F09 seed 9202 geometry rejection.

The largest mesh-related loss shift exceeded either observed task-level feedback effect. The bounded, incomplete mesh comparison limits claims about the stability of those small effects.

## Scientific scope and next milestone

For directional stiffness ratio, the largest absolute catalog Spearman correlation was with void.largest_component_fraction (ρ = +0.480). For matrix stress concentration, the largest absolute catalog Spearman correlation was with void.largest_component_fraction (ρ = +0.480). These descriptive associations can reflect covarying morphology. Exact composition, finite-field constraints, and structural failures remain auditable. The unresolved competitive stress separation limits stiffness–stress interpretation.

Historical P3 and contemporary F1 give separate demonstrations of catalog-based inverse design on selected composite fields. This study combines matched feedback assignment, authenticated native mechanics, and conventional comparisons under a shared query budget. The literature documents stochastic inversion, stress aggregation, and sequential LLM optimization separately. See [literature](V0_7_7_LITERATURE_UPDATE.md) and [cross-family interpretation](V0_7_7_CROSS_FAMILY_INTERPRETATION.md).

The methods, results, and discussion are retained for manuscript use. The next publication-critical experiment is independent specimen-field validation with verified annotation and provenance. A contemporaneous P3/F1 crossed-task study is needed for a family-specific feedback claim. Budget variation is an optional extension for a separate query-efficiency claim. Physical performance claims require material characterization and calibration.

## Verification

The [validation report](V0_7_7_VALIDATION.md) records actual native source and readback counts, query counts, resource use, software results, and preserved failures. The [private evidence index](../../experiments/pipeline_v0.7.7/run_001/reproducibility/FINAL_EVIDENCE_SHA256.json) records the indexed artifacts and campaign commit identities. Native binaries remain machine-local. Historical evidence and previous releases remain preserved.
