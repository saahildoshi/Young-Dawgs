# Field-specific generalization

F1_EXT_02 gave the largest strict structural improvement from ChatGPT adaptation. Its field loss went from 1.057 under the matched search to 0.178 under adaptation. The extended search scored 0.522. Omitting F1_EXT_02 changes the mean B-minus-C contrast from 0.190 to -0.039.

For F1_EXT_02, the corresponding mean joint mechanical loss was 2.375% after matched calibration and 1.910% after ChatGPT adaptation.

| Contrast | Mean strict loss reduction | Fields favoring second |
| --- | --- | --- |
| A minus B | -0.007 | 1/4 |
| A minus C | 0.183 | 2/4 |
| B_EXTENDED minus C | 0.056 | 2/4 |
| B minus C | 0.190 | 2/4 |

| Contrast | Mean joint loss reduction | Fields favoring second |
| --- | --- | --- |
| A minus B | 0.200% | 3/4 |
| A minus C | 0.301% | 2/4 |
| B minus C | 0.101% | 2/4 |

The exploratory field-centered rank association for strict withheld loss versus joint modulus error was 0.270 across 63 distinct accepted realizations. The corresponding visible-loss association was 0.151. The realizations share four source fields, calibration representations and numerical protocols.

Each field contributes equal weight after averaging over its two independent C trajectories and their fixed seeds. The all-attempt scores, accepted-only, alternative caps, equal descriptor family weights and leave-one-field and seed results are preserved.

The mechanical data support a downstream apparent-response comparison within F1. P3 remains at the original-field provenance gate. Cross-family or independent-specimen generalization remains unresolved.
