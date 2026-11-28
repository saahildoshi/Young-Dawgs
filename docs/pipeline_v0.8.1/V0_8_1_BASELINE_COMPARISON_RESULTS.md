# Direct reconstruction comparison

The visible-only follow-up used four held-out seeds per field. Loss scales are field-family specific. The two mechanical follow-up rows each represent the first scheduled single realization; no distributional inference or matched seed ranking across methods is claimed.

| Field | Eligible | Visible loss | Withheld loss | Minimum Hamming | Mean seconds | Native joint error (%) |
|---|---:|---:|---:|---:|---:|---:|
| F1 | 4/4 | 0.856 | 0.774 | 0.342 | 1.532 | Unavailable |
| F1_EXT_01 | 4/4 | 0.842 | 0.905 | 0.321 | 1.448 | Unavailable |
| F1_EXT_02 | 4/4 | 0.482 | 0.564 | 0.186 | 2.682 | 0.223 |
| F1_EXT_03 | 4/4 | 0.737 | 0.843 | 0.317 | 1.743 | Unavailable |
| F1_EXT_04 | 4/4 | 0.779 | 0.858 | 0.330 | 1.219 | 5.919 |
| P3 | 4/4 | 0.064 | 0.183 | 0.310 | 3.849 | Unavailable |

External F1 strict loss uses the same independent descriptor definitions. The cohort means below use each method’s registered seed block and failure-inclusive denominator.

| Field | Transfer | Matched conventional | LLM adaptation | Extended conventional | Visible exchange |
|---|---:|---:|---:|---:|---:|
| F1_EXT_01 | 0.343 | 0.345 | 0.343 | 0.339 | 0.905 |
| F1_EXT_02 | 1.029 | 1.057 | 0.178 | 0.522 | 0.564 |
| F1_EXT_03 | 0.409 | 0.401 | 0.519 | 0.374 | 0.843 |
| F1_EXT_04 | 0.531 | 0.539 | 0.541 | 0.568 | 0.858 |

The richer-information correlation branch produced 24 exact-count outputs with no eligible structure. The complete failures and alternative diagnostics are retained. The slot table provides Wasserstein distances as post-selection distribution diagnostics, full visible evaluation counts, proposal and accepted-exchange counts, native hit indicators, and processing time. The shape-aware and correlation implementations both ran on CPU. The benchmark has no matched accounting for private model compute or total cross-method runtime.

[Comparator slots and costs](../../experiments/pipeline_v0.8.1/run_001/tables/VISIBLE_EXCHANGE_BASELINE.csv) · [Correlation diagnostic](../../experiments/pipeline_v0.8.1/run_001/tables/EXTERNAL_RECONSTRUCTION_BASELINE.csv) · [Native observations](../../experiments/pipeline_v0.8.1/run_001/visible_exchange_baseline/NATIVE_RESULTS.json)
