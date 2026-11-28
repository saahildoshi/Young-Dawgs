# Direct reconstruction qualification

Tests compare incremental pair-count updates against direct recomputation for 100 candidate exchanges, including adjacent and edge pixels. Pair counts never wrap and exact composition is replayed at a fixed seed. The independent fixed-fiber check measures exact mask equality.

The richer-correlation branch used 40,000 proposals across three scales per restart and three starts per realization. The six fields supplied two development and four final seeds apiece. All 24 final arrays preserved exact counts and failed at least one common morphology rule. The separate visible-only comparator was registered before its outputs and used three starts and at most 96 component-translation proposals per final seed. All 24 final layouts passed the common field-relative gate. The terminal descriptor calculation was independent of inference-time geometry generation.

[Unit tests](../../tests/test_v081_reconstruction.py) · [Follow-up registration](../../experiments/pipeline_v0.8.1/run_001/protocol/QUALIFICATION_FOLLOWUP.json)
