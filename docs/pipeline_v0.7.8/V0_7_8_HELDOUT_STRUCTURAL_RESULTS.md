# Held-out external-field structural reconstruction

Mean normalized strict withheld loss uses the full attempted set. Each C field average weights its two nested chats equally. Lower is better.

| External field | A transfer | B matched | C adaptation | B extended |
| --- | --- | --- | --- | --- |
| F1_EXT_01 | 0.343 | 0.345 | 0.343 | 0.339 |
| F1_EXT_02 | 1.029 | 1.057 | 0.178 | 0.522 |
| F1_EXT_03 | 0.409 | 0.401 | 0.519 | 0.374 |
| F1_EXT_04 | 0.531 | 0.539 | 0.541 | 0.568 |

197 of 200 logical realizations passed structural checks.

Separate tables retain descriptor errors, null source descriptors, distribution distances, stochastic diversity, and all failures. The inclusive score retains the original descriptor group for sensitivity.

## Representative first-seed geometry

The fixed first held-out seed shows that the original F1_EXT_02 mask has smaller and more spatially separated fiber sections than the shared transfer baseline. Both selected ChatGPT adaptations shift that field toward this pattern. In F1_EXT_03, the adapted panels show conspicuous directional alignment that the matched and extended fixed representations avoid. The pore shapes and exact placement differ across methods even at identical phase counts. This comparison uses an identical registered seed rather than a best-looking realization. [Native and generated panels](../../experiments/pipeline_v0.7.8/run_001/manuscript_figures/03_native_and_reconstructed_geometry.pdf)
