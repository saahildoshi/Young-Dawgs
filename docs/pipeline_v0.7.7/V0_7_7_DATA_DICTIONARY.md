# F1 research data dictionary

All model results use an illustrative linear elastic material model. The shape grid is 256 × 256 pixels. Geometry lengths are in pixels and apparent stiffness and modeled stress are in MPa. Stress ratios and relative losses are dimensionless. A blank CSV value represents an unavailable or inapplicable quantity. The associated status and cohort records distinguish those cases.

| Evidence location under run_001 | Content and identity |
| --- | --- |
| f1_reference | Upstream image and mask SHA-256 digests, native phase labels and exact pixel counts. Matrix is 0, transverse fiber is 1, and void is 2. |
| parametric_generator | Frozen generator and original prequalification evidence. SHA-256 identifies Python source bytes. |
| morphology_qualification | One independent geometry seed per realization. Each JSON retains parameters, generation time, exact label counts, topology, finite field descriptors and disposition. Array SHA-256 identifies the NumPy file and semantic SHA-256 identifies its raw label bytes. |
| design_catalog | Geometry-only design parameters and calibrated feature means. The study catalog includes twelve accepted design IDs. |
| protocol | Registered methods, model preflight, separate seed lists, study spec and analysis dependencies. |
| directional_mechanics | Original axis, mesh and route, source array identity, actual strains and nominal stresses, checks, normalized stress quantiles and phase diagnostics. Raw result and independent file hashes identify recoverable evidence. Solver MAT1 is matrix and MAT2 is reinforcement. |
| native_result_manifests and mechanical_cache | Case process receipts, solver input and result identities, and key-to-record lookups. One logical query can use several native solver records. |
| target_calibration and target_registration | Evaluator-only H2 X/Y response cohorts and explicit preregistered task dispositions. |
| llm_trials and conversation_capture | Original returned response, exact prompt bytes and observed UI chronology, visible model and effort labels, decision disposition, and filename hashes. Conversation identifiers are private. |
| randomized_assignment | Frozen initial evaluation, matching blocks and assignment to IF or NF. |
| conventional_optimizers | Four-query policy settings and retained evaluation histories, including cache hits. |
| heldout_evaluation and mesh_sensitivity | Common unseen seed cohorts after decision seal and actual paired field refinement comparisons. |
| statistical_analysis | Conversation-level registered and sensitivity endpoints, descriptive comparators, finite-catalog Pareto points. |
| reproducibility/tables and manuscript_figures | Compact flat tables, archived graph data, and raster and vector renderings. |

**Cohort values.** Ey is a Y-loading apparent modulus. Ex is measured under separately applied X compression. Ex/Ey is a descriptive ratio. Sy is the registered area-weighted matrix equivalent stress percentile divided by full-envelope nominal Y stress at 0.5% strain. Native Q90, Q95 and Q99 are retained separately. Absolute errors are relative to each task target. The all-attempt mean includes failures at the registered cap. An accepted-only mean evaluates native complete attempts at their uncapped losses.

**Optimizer values.** Decision positions 1–4 use development queries and position 5 is the final recommendation. Development results were available only through the assigned packet. Held-out results were computed after all decisions were frozen. Improvement is initial loss minus final loss. Pair effect is informative-feedback improvement minus no-feedback improvement. Exact p-values enumerate registered sign assignments under the sharp global zero-effect null. The seed cohorts support out-of-sample mechanical evaluation. Independent treatment replication is by conversation.
