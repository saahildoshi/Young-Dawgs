# Young Dawgs v0.7.9 handoff

## Scientific results

F1_EXT_02 remains discovery-only. The strongest supported improvement combines a targeted parameter range with a new placement mechanism. A qualified hybrid uses ranked voids where selected, and implements the original representation as an exactly replayable special case. See the [mechanism ablation report](V0_7_9_MECHANISM_ABLATIONS.md).

The mechanically informed objective selected the same configurations as standard calibration within each representation on both prospective fields. The trained relative-response predictor improved grouped discovery MAE from 4.674 pp for standard features and 4.599 pp for enhanced spatial features to 3.317 pp. This predictive gain produced no distinct prospective O2 selection. Hand-designed spatial calibration did select a different R0 configuration on the second field.

15/15 logical prospective generated slots gave complete X/Y results. 0 matched both directions within 2%; 0 within 1%. Mean/median/maximum uncapped accepted error was 6.570% / 6.728% / 6.835%. The 10% cap saturated 0 accepted outcomes.

Direct calibration used 8 directional development queries. The held-out all-attempt reduction versus R0_O0 was 0.000 percentage points. Both selections shared one exact native geometry.

| Field | Mesh | Error reduction (pp) | Strict structural reduction |
| --- | --- | --- | --- |
| F1_EXT_02 | 2 | 0.683 | 0.071 |
| F1_EXT_02 | 3 | 0.569 | 0.071 |
| F1_EXT_04 | 2 | 1.600 | -0.040 |

## Source provenance and limitations

The prospective study contains two unused source tiles from one archive group. It identifies zero physical specimens and supplies no physical calibration. Both prospective R1 selections were neutral. Neither the mechanics model nor the active ranked-void effect has been established at the independent-specimen level.

F1 original tile–mask pairing is verified. P3 public originals, specimen mapping and phase-code authentication remain unresolved. The three unsent inquiries are preserved in the [correspondence drafts](V0_7_9_DATA_AUTHOR_CORRESPONDENCE_DRAFTS.md).

## Verification and manuscript

42 licensed directional source solves and 42 independent native reopenings ran in v0.7.9. 42 unique directional results passed scientific checks, across 16 exact source arrays, including 8 H3 directional requests. The prospective stage reused 28 directional responses in-process. The campaign used 63.34 GiB of logical raw storage and 0.98 cumulative native process hours. The model reused 134 v0.7.8 H2 directional observations. The active discovery control additionally reused 6 exact reference directions, including H2 directions already present in training.

The maintained test suite passed 1033 tests. The [verification report](V0_7_9_VALIDATION.md) describes archive-wide test failures and the [reproduction guide](V0_7_9_REPRODUCIBILITY.md) identifies raw and compact dependencies.

The narrower numerical paper is ready for manuscript integration and an independent reproducibility audit. A specimen-level claim remains on hold. No correspondence was sent. The campaign issued no push command. The origin/master reflog independently records a push that included the first two v0.7.9 commits. The starting commit was d098944d79bece8c7d82c73789f7c64d310bd70b.
