# Source analysis of the F1_EXT_02 adaptations

Both selected ordinary-ChatGPT trajectories can be identified by the archived turn and executable source hashes. The accompanying unified diffs compare all four captured revisions with the original composition-conditioned generator.

| Candidate | Authentic source in the selected revision | Procedural change and expected effect |
| --- | --- | --- |
| Integer-area packing | C1 `_integer_areas`, `_allocate_fiber_areas`, `_ranked_disk`; C2 `_make_disk_templates`, `_sample_complete_areas` | Keep independent control of assigned areas and suppress merged sections. A ranked radial template makes integer area explicit. |
| Shape exclusion and boundary control | C1 `_effective_exclusion`, `_centroid_is_admissible`, `_boundary_proposal`; C2 `_exclusion_offsets`, `_try_place`, `_edge_center` | Separate complete sections from the clipped boundary population. Use rejection geometry and separately account for edge quotas. |
| Explicit void allocation | C1 `_ranked_blob`, `_make_voids`; C2 `_ranked_void`, `_make_voids` | Place and rank separate components using integer budgets, giving direct control of complete population and area. |
| Candidate order and spatial proposal controls | C1 `_guided_center`, `_adapt_settings`; C2 `_proposal_weights`, `_candidate_parameters`, `_candidate_edge_goal` | Change density modulation, spacing and edge attempt sequence. These interacting details are retained in the authentic replay and are outside the simple hybrid's controls. |

At the archived first development seed, original F00 used 12 packing calls and one void call. C1 used 12 and one in both replies. C2 used two and one initially, then 12 and one after revision. The selected held-out revisions averaged 0.433 seconds per F1_EXT_02 output across trajectories. Baseline A averaged 0.621 seconds in the archived run. The replay counts do not equate individual center attempts or all RNG draws between implementations. The new ablation holds the number of outer packing opportunities fixed where possible and retains observed timing and inner counters where the implementation supplies them.

The original retained target count 464, mean diameter 7.905 pixels and dispersion 2.812 pixels from another field. The F1_EXT_02 visible targets are 587, 6.098 and 0.231 pixels. The matched selected size spread was on its upper bound. The registered diagnostic tests target changes and broad size/contact changes while preserving the original pack algorithm. Separate rank-based geometry tests address representational flexibility.
