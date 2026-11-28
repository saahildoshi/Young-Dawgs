# Prospective calibration and archive chronology

Source selection and method freeze preceded exposure to the two prospective fields. The fields had 0 and 20 void pixels. A later audit found no unused eligible porous scan group. Their prospective use tested deployment at a low-porosity boundary and left active pore transfer unresolved.

R0 uses F00–F15 and R1 uses each of the eight even vectors with neutral and ranked-void branches. The budget is sixteen settings and four seeds each per field and representation. A setting must pass all four geometry gates and minimum Hamming 0.10. O2 keeps settings within 0.15 of the best eligible mean O0. Individual in-support O2 and fallback O1 scores are averaged across four slots before deterministic selection. The in-support score is 0.75 O0 + 0.25 min(5, (|Yx| + |Yy|)/0.10), where Y is a signed relative predicted modulus.

Eligible fallback counts were 33/64 and 28/64 on the first field, for small fiber diameter SD residuals. The second field had 1/16 and 0/4 fallback slots. Its one eligible fallback exceeded X-direction lower-tail fiber section support. The 15 final logical slots mapped to six distinct raster identities, with twelve structural selections, two transfers and one direct selection. M2's full-precision group-weighted MAE was 4.599392961925686 pp.

[Candidate pools](../../experiments/pipeline_v0.8.3/run_001/audit/PROSPECTIVE_CANDIDATE_POOL.csv) · [Shortlist](../../experiments/pipeline_v0.8.3/run_001/audit/PROSPECTIVE_SHORTLIST.csv) · [Support diagnostics](../../experiments/pipeline_v0.8.3/run_001/audit/PROSPECTIVE_FALLBACK_FEATURES.csv) · [Final slot map](../../experiments/pipeline_v0.8.3/run_001/audit/PROSPECTIVE_FINAL_LOGICAL_SLOTS.csv)
