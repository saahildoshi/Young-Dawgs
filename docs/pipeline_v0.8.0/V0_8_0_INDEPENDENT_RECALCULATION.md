# Independent recalculation

The independent implementation uses attempt and response tables, with no imports from the historical analysis programs. It refits directional linear responses from native checkpoint exports, reconstructs relative errors and failure penalties, groups by the registered experimental unit, and enumerates sign-flip assignments directly. The ridge fits use augmented least squares, providing a separate algebraic implementation from the primary normal-equation solve. See the [calculation data](../../experiments/pipeline_v0.8.0/run_001/independent_recalculations/RECALCULATED.json) and [audit code](../../scripts/v080_recalculate.py).

| Benchmark | Recalculated result | Scope |
| --- | --- | --- |
| v0.7.0 | 12 initial scripts and four same-conversation revisions. On F1 the held-out visible loss is 0.26174 for image-only and 0.00979 for the revised feedback group. Withheld values are 0.26235 and 0.16715. | Descriptive, two parent scripts per condition and family |
| v0.7.1 | P3 reference slope 1693.2886 MPa from five stored checkpoints. Maximum relative reaction imbalance 3.46e-12. | Historical native-checkpoint record |
| v0.7.2 | Mean apparent modulus gains +98.82% and +101.67% for the two mechanical-feedback and two control scripts. | Composition tolerance ±64 pixels, accompanied by morphology drift |
| v0.7.3 | Target undefined and zero held-out outputs after the registered target gate. | Feasibility study, no completed LLM treatment |
| v0.7.4 | Accepted-only improvement advantage +0.163 pp, with baseline imbalance and reversal on omitting NF_01. | Four conversations per arm |
| v0.7.5 | Matched −0.18745 pp, exact two-sided p = 0.84375, 126/144 H1 and 63/72 H2 complete slots. | Six treatment pairs |
| v0.7.6 | Matched +0.05885 pp, exact p = 0.65625. | Twelve treatment pairs across two targets |
| v0.7.7 | T1 −0.20578 pp (p = 0.25), T2 +0.02673 pp (p = 0.21875), across-task −0.08953 pp (p = 0.2319336). | Twelve treatment pairs and shared catalog mechanics |
| v0.7.8 | Mean structural contrast +0.19031, excluding F1_EXT_02 −0.03924. Mechanical +0.10140 pp and H2–H3 recorded shift 0.16819 pp. | Four archive scan groups, specimen identity unknown |
| v0.7.9 | 0.56396 / 0.25983 / 0.16996 strict discovery losses for original / wider / combined placement. Active F1_EXT_02 H2 and H3 reductions 0.68318 and 0.56917 pp. | Mechanism discovery, active mechanics one seed |
| v0.7.9 | Grouped MAE 4.67399 / 4.59939 / 3.31688 pp. Prospective mean 6.57018%, median 6.72796%, maximum 6.83475%, zero joint ±2% hits. | Four discovery groups for prediction. Fifteen logical final slots and six geometries across one prospective scan group |

The numeric conclusions used in the main manuscript agree with the historical summaries at the displayed precision. The v0.7.6 and v0.7.7 method records reuse start IDs across policies. The independent audit uses the policy and trial together when indexing outcomes. The scope of the reported literature claims and availability of old raw files are treated separately.
