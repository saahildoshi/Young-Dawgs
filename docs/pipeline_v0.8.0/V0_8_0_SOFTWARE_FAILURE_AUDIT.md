# Software failure audit

| Run | Passed | Failed | Meaning |
|---|---:|---:|---|
| Maintained suite in authoritative environment | 1,038 | 0 | Active and maintained scientific checks |
| Repository-wide, importlib collection | 1,536 | 28 | Seven archived snapshot, twenty frozen-evaluator, one current stochastic workflow |
| Repository-wide v0.7.9 archived log | 1,536 | 28 | Same archive classes, different current workflow test |
| Corrected v1.1 evaluator against independent v0.7 evaluator tests | 56 | 0 | Corrected evaluator passes under explicit path |
| Two isolated current workflow tests | 2 | 0 | Neither current broad-suite failure was reproducible on isolation |
| Maintained baseline suite in detached LF checkout | 1,028 | 5 | Four historical byte-lock checks and an untracked external archive |

The [failure disposition table](../../experiments/pipeline_v0.8.0/run_001/software_test_audit/FAILURE_DISPOSITIONS.csv) preserves 29 distinct IDs and links them to normalized copies of the two tracebacks. Seven frozen snapshot tests resolve absent files relative to historical experiment snapshot roots. Twenty additional failures exercise the v1.0 frozen evaluator through tests of the corrected implementation and API. Current broad collection failed `test_default_workflow_detects_clones_and_ignored_controls`; the v0.7.9 broad failure was `test_parameterized_generator_moves_measured_geometry`. The isolated pass and maintained pass leave the broad-context failure mechanism unresolved. The audit did not patch frozen code or reclassify these runs as passes.

Git normalized 29 historical byte-lock records in the clean audit. Each normalized comparison matched, and the mixed LF/CRLF v0.7.5 frozen dependency also matched after normalization. Git does not carry the P4 external optical archive. P4 is outside the manuscript estimands. Clean-checkout status for the complete maintained suite remains qualified. The analysis, figure and representative replay gates were run independently and succeeded.
