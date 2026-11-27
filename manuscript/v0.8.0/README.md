# Manuscript review source

This directory contains a local review draft. Build with Tectonic 0.17.0 and the audited project Python environment from the repository root.

```powershell
python -m scripts.v080_recalculate
python -m scripts.v080_figures
python -m scripts.v080_build
```

Article and supplement use `main.tex` and `supplementary.tex`. The visible references use separate BibTeX builds from one verified bibliography. Compiled PDFs and corresponding logs are in `build/`. The main vectors can be regenerated from tracked study evidence. Supplement Figure S1 is the preserved native H2 aggregate view. All statistical figures use actual compact data. Fig. 1 is an explicitly labeled schematic.

Current placeholders cover authorship, affiliations, contributions, availability, funding, conflicts and external approval. The cover letter, reproducibility material and all evidence remain local.
