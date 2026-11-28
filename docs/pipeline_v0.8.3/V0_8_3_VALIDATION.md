# Validation and reproduction

The maintained test suite passed 1,054 tests. The publication pipeline rebuilt both PDFs using Tectonic. Page text matched a detached-checkout build, and all 22 manuscript and 30 supplementary pages received visual review. The detached reproduction regenerated compact tables and figures, normalized CSV line endings for comparison, and passed 21 focused tests. The historical v0.8.2 seal verified all 309 paths.

All 12 new compressed archives matched their recorded hashes. Argmax decoding and direct quota projection reproduced all 24 native and projected arrays. An official MCRpy replay of F1_EXT_02 seed 12720 reproduced relaxed and projected bytes in a detached checkout. Its original frozen adapter and target identities did not change during the manuscript revisions. The archive and solver are separate reproduction tiers. No additional ANSYS solve, independent native reopening or H3 case ran.

To regenerate statistics and documents, run `python -m scripts.v083_audit` and `python -m scripts.v083_publication` from the checkout with the project dependencies and Tectonic. Figures use compact archived arrays and tables. For a licensed early-particle reproduction, use the source array and exact APDL identities in the early inputs ledger, regenerate the referenced mesh through the preserved structured mesher, verify its identity, and retain new source and independent readback receipts under a new experiment. Original RST recovery cannot be inferred from a numerical rerun.

For optional reconstruction replay, use the pinned upstream and isolated CPU environment recorded below. The registered driver produces no reference path argument at optimization time. The validation command `python -m scripts.v083_verify replay DETACHED_CHECKOUT` reproduces one original held-out slot using the isolated environment.

[PDF receipt](../../experiments/pipeline_v0.8.3/run_001/validation/PDF_BUILD.json) · [Detached audit](../../experiments/pipeline_v0.8.3/run_001/validation/CLEAN_CHECKOUT.json) · [Replay](../../experiments/pipeline_v0.8.3/run_001/validation/NATIVE_MCRPY_REPLAY.json) · [Environment](../../experiments/pipeline_v0.8.3/run_001/validation/MCRPY_ENVIRONMENT.json)

The detached verification checkout is retained temporarily because the host blocked its recursive removal. The final disk check showed about 42.37 GiB free. The 43 GiB native-solver reserve was enforced at the scheduling gate, and no native solver was launched.
