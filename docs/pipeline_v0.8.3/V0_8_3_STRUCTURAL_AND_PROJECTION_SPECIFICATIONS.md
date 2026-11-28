# Structural and projection specifications

The discrete correlation comparator uses working channels mapped from all native phases on finite grids. The five integer lags 1, 2, 4, 8 and 16 are fixed in level cells. Targets on the original 256-square grid use those lags multiplied by 4, 2 and 1. Quotas use stable largest-remainder apportionment. Swapping two labels maintains those quotas. The loss averages over channels, axes and lags and weights by the inverse square of quota fraction floored at 0.02.

Exact projection starts with native argmax and moves raw surplus scores to deficit phases. Its transition cost is donor score minus receiver score. Order by cost, row-major position, donor and receiver, skipping stale entries. The binary case is score-optimal. The ternary direct-only assignment is greedy.

P3 uses reinforcement label 5, threshold extent 128 pixels, fragmentation 0.03 and no spanning for this field. Both phases are solid. Seed 12722 failed reinforcement extent in the MCRpy comparator. The stronger historical P3 design envelope is a separate criterion. The supplement also specifies complete-component moments, nonoverlapping strips and gap-run lengths.

[Exact algorithms](../../experiments/pipeline_v0.8.3/run_001/audit/COMPARATOR_SPECIFICATIONS.json) · [Targets](../../experiments/pipeline_v0.8.3/run_001/audit/REFERENCE_TARGETS_AND_SCALES.csv) · [Gate constants](../../experiments/pipeline_v0.8.3/run_001/audit/FIELD_GATE_CONSTANTS.csv)
