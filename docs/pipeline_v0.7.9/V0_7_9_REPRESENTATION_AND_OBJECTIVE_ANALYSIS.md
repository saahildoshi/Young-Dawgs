# Representation and calibration effects

| Field | Comparison | H2 reduction (pp) | New loss reduction | Morphology companion |
| --- | --- | --- | --- | --- |
| F1_CONF_01 | combined | 0.000 | 0.000 | PASS |
| F1_CONF_01 | learned vs hand designed | 0.000 | 0.000 | PASS |
| F1_CONF_01 | objective | 0.000 | 0.000 | PASS |
| F1_CONF_01 | representation | 0.000 | 0.000 | PASS |
| F1_CONF_02 | combined | -0.318 | -0.497 | FAIL |
| F1_CONF_02 | learned vs hand designed | 0.000 | 0.000 | FAIL |
| F1_CONF_02 | objective | 0.000 | 0.000 | PASS |
| F1_CONF_02 | representation | -0.318 | -0.497 | FAIL |
| F1_CONF_01 | measurement assisted direct | 0.000 | 0.000 | separate benchmark |

The mechanically informed objective selected the same configurations as standard calibration within each representation on both prospective fields. The trained relative-response predictor improved grouped discovery MAE from 4.674 pp for standard features and 4.599 pp for enhanced spatial features to 3.317 pp. This predictive gain produced no distinct prospective O2 selection. Hand-designed spatial calibration did select a different R0 configuration on the second field.

The prospective study contains two unused source tiles from one archive group. It identifies zero physical specimens and supplies no physical calibration. Both prospective R1 selections were neutral. Neither the mechanics model nor the active ranked-void effect has been established at the independent-specimen level.

## Active mechanism on the discovery fields

| Field | Mesh | Error reduction (pp) | Strict structural reduction |
| --- | --- | --- | --- |
| F1_EXT_02 | 2 | 0.683 | 0.071 |
| F1_EXT_02 | 3 | 0.569 | 0.071 |
| F1_EXT_04 | 2 | 1.600 | -0.040 |

The active diagnostic holds composition, initial random seed, and fiber algorithm fixed. Different void construction changes downstream random-number consumption and hence the fiber realization too. Effects across fields remain descriptive. The two prospective fields are analyzed individually. Omitting either leaves the other as the only field and still leaves at most one archive group. Independent specimen omission and alternative annotation sensitivity are unavailable. Expanded candidate search remains an equal-budget discovery diagnostic.
