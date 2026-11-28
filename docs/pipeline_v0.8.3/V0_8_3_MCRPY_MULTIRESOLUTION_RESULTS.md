# Registered multigrid sensitivity

| Field | Single-grid mean reassignments | Multigrid mean reassignments | Eligible, either configuration |
| --- | ---: | ---: | ---: |
| F1 | 4084.00 | 1258.00 | 0/4 |
| F1_EXT_02 | 16399.75 | 3969.25 | 0/4 |
| F1_EXT_04 | 3383.00 | 919.25 | 0/4 |

All 12 multigrid outputs reached exact composition after projection. Fiber fragmentation failed in 12/12 matched single-grid slots and 0/12 multigrid slots. Eight multigrid argmax arrays had zero void pixels. After projection all 12 failed void fragmentation and eight failed solid topology. Raw non-overlap loss improved on F1 and worsened on fields 02 and 04. Assigned scores stayed at 5. All three fixed first-seed H2 designations stopped at morphology, so zero solves and readbacks ran.

The 36 stages completed 8,302 SciPy iterations and 9,039 objective/gradient calls in 445.6 optimization seconds. Line searches can exceed the nominal evaluation setting. Peak working set was 624,189,440 bytes. Compressed relaxed fields use 16,069,900 bytes under the configured artifact root. Pooled targets and different initial grid dimensions make this a configuration sensitivity.

[Per-slot results](../../experiments/pipeline_v0.8.3/run_001/multiresolution/GEOMETRY.csv) · [Configuration comparison](../../experiments/pipeline_v0.8.3/run_001/publication/CONFIGURATION_COMPARISON.json)
