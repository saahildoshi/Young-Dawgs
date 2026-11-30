# Young Dawgs v0.8.4 manuscript

Supervisor review draft based on the [v0.8.3 manuscript](../v0.8.3/README.md). The revision uses the same archived experiments, bibliography, and figure assets. Authors, contributions, declarations, data release, and submission venue are pending.

## Review files

- [Manuscript PDF](build/manuscript.pdf) and [LaTeX entry point](main.tex)
- [Supplementary PDF](build/supplementary.pdf) and [LaTeX entry point](supplementary.tex)
- [Claim registry](../v0.8.3/MANUSCRIPT_CLAIM_REGISTRY.csv), [figure provenance](FIGURE_PROVENANCE.csv), and [archived validation](../../docs/pipeline_v0.8.3/V0_8_3_VALIDATION.md)

The [third reviewer response](../../docs/pipeline_v0.8.3/V0_8_3_THIRD_REVIEWER_RESPONSE.md) explains the v0.8.3 evidence and protocol corrections. This draft clarifies assigned versus conditional outcomes, the proposed P3 target that failed qualification, and the distinction between geometry eligibility and native solver acceptance. The prospective porous comparison and exact-fiber H3 refinement remain on hold.

## Build

Run from this directory with Tectonic. The checked-in figures and LaTeX tables are the build inputs.

~~~powershell
New-Item -ItemType Directory -Path build -Force | Out-Null
tectonic --outdir build main.tex
tectonic --outdir build supplementary.tex
Move-Item -LiteralPath build/main.pdf -Destination build/manuscript.pdf -Force
~~~
