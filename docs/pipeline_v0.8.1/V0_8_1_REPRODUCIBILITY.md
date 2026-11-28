# Reproducing the reviewer-driven study

Use the project Python environment with NumPy, SciPy, Matplotlib, pypdf and Tectonic. Run reproduction in a clean detached checkout or a separate disposable analysis directory. The original release remains available at the starting commit recorded in the registration.

## Tier 1 — compact results and typesetting

```powershell
python -m scripts.v081_reanalysis
python -m scripts.v081_historical_specs
python -m scripts.v081_supplement
python -m scripts.v081_results
python -m scripts.v081_tables
python -m scripts.v081_figures
python -m scripts.v081_build
```

These commands use compact native results and do not invoke ANSYS. Separate PDF build metadata can vary. Check the compiled page text, source figure hashes and underlying machine-readable estimates.

Run `python -m scripts.v081_clean <detached-checkout>` from the original checkout to compare two builds at the same source revision. This verification also reruns the focused software suite, replays the first held-out visible-only F1_EXT_02 array, and rechecks every materialized exact-fiber comparison. The detached checkout needs the repository and the Python dependencies. The clean verification does not need archived native result files.

## Tier 2 — geometry, statistical reconstruction and controls

Replay selected arrays with the seed-level functions in `scripts/v081_baseline.py` and `scripts/v081_visible_exchange.py`. The source inputs are archived categorical arrays recorded in their field manifests. The reconstruction algorithms use scalar structural targets and counts. The common evaluator computes final geometry admissibility and withheld scores. `scripts.v081_controls` and `scripts.v081_fixed_retry` construct phase-independent RNG and fixed-fiber experiments. Run these commands in a disposable output area so previous observations remain immutable. `scripts.v081_prospective select` checks the authenticated local Fernhout archive against the source rules. The current source disposition is a qualified hold. The independent swap-delta and count-preservation unit checks are located in the reconstruction test module.

## Tier 3 — native sources and independent reopening

The stage driver `scripts.v081_native` takes `extended`, `mechanism`, `fixed`, `baseline`, `visible`, `refine`, and `strain`. It uses the licensed 2024 R1 compute route and frozen input geometry, budget, and one-direction-per-process supervision. Point the artifact installation at a clean copy or already authenticated cache. Retain previous partial source and readback work as evidence. The original artifacts are immutable. A new native run with available geometry creates a new evidence object. It cannot replace missing historical RST bytes.

Absolute local paths, private captured conversation records, and proprietary result databases are excluded from the proposed public bundle. These remain available for approved private provenance review. No public deposit is assigned.

[Registration](V0_8_1_PROTOCOL.md) · [Validation](V0_8_1_VALIDATION.md) · [Author review guide](DR_WANG_MANUSCRIPT_REVIEW_GUIDE.md)
