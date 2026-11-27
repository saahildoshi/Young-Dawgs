# Manuscript data dictionary

| Field or family | Definition |
|---|---|
| `v070.conditions` | Family, condition and response stage keys. `attempts` and `valid` count held-out seed slots. `scripts` counts parent program versions in an arm; mean losses aggregate at script level. |
| `visible`, `withheld`, `strict_loss` | Dimensionless campaign-normalized structural descriptor losses. The precise features and exposure differ by design. Higher is worse. |
| `modulus_MPa`, `Ex`, `Ey` | Apparent finite-envelope modulus in MPa. Directions are native X and Y. Same-mesh comparison is required. |
| `pairs`, `mean`, `p`, `assignments` | Oriented paired improvement differences, their mean, exhaustive two-sided sign-flip tail area and number of allocations. Effects are stored as fractions; multiply by 100 for percentage points. |
| `losses`, `by_task` | Campaign-specific held-out losses by method and target/task. Catalog methods use registered information and fixed evaluation budgets. |
| `mech_slots`, `mech_complete`, `hits` | Registered geometry slots, complete accepted two-axis mechanical vectors, and count satisfying both directional ±2% requirements. |
| `error`, `joint_error` | Half the sum of absolute fractional X and Y reference-relative errors. |
| `max_directional_error` | Larger absolute directional fractional error. A joint hit requires the maximum to be within the limit. |
| `H1`, `H2`, `H3` | Campaign-defined mesh levels. Never compare a reference at one level with a generated realization at another. |
| `F1_EXT_*`, `F1_CONF_*` | Anonymous field identity. Historical discovery/transfer and prospective scan-group fields, respectively. |
| `geometry`, `seed` | Stable array identity and within-field realization index. A reused array is one mechanical geometry even if assigned to multiple methods. |
| `status`, `accepted` | Retained eligibility or solver/physics/readback disposition. Missing mechanical observations remain null where represented. |
| Hash fields | SHA-256 of the identified bytes. Semantic array hashes are distinct from NPY container byte hashes when specified. |

The independent full calculation record contains private paths for part of the evidence. `AGGREGATE_RESULTS.json` excludes the path-bearing reference and response rows. Native raw values and release checks are indexed in the private package. Percent values in manuscript text multiply fractional errors by 100.
