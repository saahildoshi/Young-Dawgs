# Same-geometry ordinary plane-strain sensitivity

Only KEYOPT(3) changes relative to the primary finite-domain plane-stress solver. A separate acceptance route checks the native stress, strain and nonzero out-of-plane stress against the constitutive model, and retains all displacement, balance and independent reopening tests.

For F1_EXT_02 seed 11000, the plane-strain joint errors were 1.465% and 0.717%, using a separate same-mesh plane-strain reference.

This case-specific change in constraint does not establish physically calibrated transverse composite properties.

[Native observations](../../experiments/pipeline_v0.8.1/run_001/constitutive_sensitivity/NATIVE_RESULTS.json)
