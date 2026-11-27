# Clean-checkout reproduction

An isolated detached local clone checked out the sealed v0.7.9 starting release and later the manuscript evidence commit `3ef0f83ea681d55e42e422b0c84c4e22b0d494e4`. Checkout was clean before the paper commands and configured with `core.autocrlf=false` and `core.longpaths=true`. Python packages were supplied by the existing external environment. No untracked source payload was copied to the clone.

Using the recorded environment, from the isolated repository root run:

```powershell
python -m scripts.v080_recalculate
python -m scripts.v080_replay
python -m scripts.v080_figures
python -m scripts.v080_build
```

The recalculation JSON and all eight regenerated main figures were byte-identical. The retained native supplementary vector matched too. Representative replay evaluated six frozen F1_EXT_02 layouts spanning original, ranked void and combined mechanisms under two seeds. Their arrays and independent visible descriptors matched. Neutral generation also matched the direct historical representation. Both PDF builds had identical extracted text page by page. PDF bytes differ between separate TeX executions. Build receipts, hashes and the byte-lock diagnostic are linked below.

The first complete baseline maintained-suite attempt in the isolated checkout yielded 1,028 passes and five failures. Four tests expected historical working bytes, including a mixed-line-ending source dependency. The current authoritative working bytes still matched the captured manifests, and normalized comparisons explained the clean differences. The fifth test requires an externally downloaded P4 microscopy ZIP excluded from Git. The manuscript reproduction runs did not need that file.

[Clean comparison](../../experiments/pipeline_v0.8.0/run_001/validation/CLEAN_CHECKOUT_COMPARISON.json) · [Clean execution receipt](../../experiments/pipeline_v0.8.0/run_001/validation/CLEAN_CHECKOUT_EXECUTION.txt) · [Reproduction guide](V0_8_0_REPRODUCIBILITY.md)
