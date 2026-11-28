# Differentiable reconstruction results

Official MCRpy executed 24 registered outputs. 24 obtained exact counts after explicit projection and 3 passed the common morphology and topology gates. The comparison tests the frozen native D2 objective on historical fields.

| Field | Exact | Eligible | Argmax visible | Projected visible | Pixels changed (mean) | CPU seconds |
|---|---:|---:|---:|---:|---:|---:|
| P3 | 4/4 | 3 | 0.191 | 0.181 | 1036.5 | 11.9 |
| F1 | 4/4 | 0 | 2.501 | 2.661 | 4084.0 | 17.8 |
| F1_EXT_01 | 4/4 | 0 | 2.220 | 2.949 | 3552.2 | 17.8 |
| F1_EXT_02 | 4/4 | 0 | 2.162 | 2.312 | 16399.8 | 16.7 |
| F1_EXT_03 | 4/4 | 0 | 2.550 | 2.521 | 3573.8 | 17.1 |
| F1_EXT_04 | 4/4 | 0 | 2.664 | 2.897 | 3383.0 | 16.8 |

Soft objective reduction does not imply exact categorical topology. The native and projected categorical discrepancies, individual features, Hamming diversity, measured wall runtime, working set and callback history are retained.

[Per-slot outcomes](../../experiments/pipeline_v0.8.2/run_001/differentiable/heldout/GEOMETRY.json) · [Field-level summary](../../experiments/pipeline_v0.8.2/run_001/publication/DIFFERENTIABLE_SUMMARY.csv)
