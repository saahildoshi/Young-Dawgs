# Reproduction guide

Run the commands below from the authoritative checkout using the repository Python environment. The private evidence index fingerprints the finished release. The original v0.7.8 source, native manifests and dedicated artifact root are prerequisites for a full audit. Preserve LF line endings when checking out archived evidence on Windows by setting core.autocrlf=false for that checkout. For a clean reproduction create a separate research checkout at the relevant pre-execution commit and use a separate native artifact root. The frozen files intentionally decline to overwrite registered selections.

| Task | Command or evidence |
| --- | --- |
| Verify the historical release | `.venv/Scripts/python.exe -m scripts.v078_finish verify` |
| Trace archived mechanisms and residuals | `.venv/Scripts/python.exe -m scripts.v079_discovery`. Use the retained source diffs and JSON receipts. |
| Reproduce geometry-only ablations and hybrid qualification | Register and execute `scripts.v079_ablations` and `scripts.v079_qualification` in a scratch copy. The released plans preserve the official seeds and source identities. |
| Test descriptors and categorical behavior | `.venv/Scripts/python.exe -m pytest -q tests/test_v079_descriptors.py tests/test_v079_protocol.py`. The descriptor inventory records units and scales. |
| Reproduce historical mechanical models | `python -m scripts.v079_model register`, then `execute` in a new evidence directory or use the released grouped score table. |
| Repeat geometry calibration | `python -m scripts.v079_calibration freeze`, then `discovery` followed by `confirmation`. Materialize the exact Fernhout version 1 archive in Downloads. |
| Regenerate figure panels | `python -m scripts.v079_figures all` using the compact stored tables and arrays. Licensed solves are unnecessary for this step. Use a separate worktree if exact figure bytes must remain intact. |
| Repeat prospective native mechanics | `python -m scripts.v079_native prepare`, then `execute`, with licensed ANSYS 2024 R1 and the registered disk reserve. Use `scripts.v079_discovery_native` only for the separately frozen active-void diagnostic. |
| Verify the compact v0.7.9 package | `python -m scripts.v079_finish verify`. Raw authentication is a separate `authenticate` pass on the machine holding the native RST, databases and readbacks. |

## Data dictionary and access

`field` is a source tile. `scan_group` is an archive filename grouping and may contain multiple fields. `physical_specimen` remains null. `seed` identifies a stochastic geometry attempt. `eligible` means the categorical array passed exact counts and historical topology and morphology checks. `new_loss` averages predeclared finite-domain withheld residuals. `strict_loss` uses the historical strict descriptor subset. Native `Ex_MPa` and `Ey_MPa` are apparent directional model responses. `joint_error` is a fractional mean absolute error across both directions. CSV numeric offsets and cap losses use fractions unless explicitly labeled. Missing mechanics is `null` in JSON and blank in CSV. Logical repeated method rows can share an exact geometry/native observation. `source_sha256` refers to executable or archive bytes as specified in its manifest. `array_sha256` refers to archived NPY bytes.

The private reproducibility release retains source receipts, internal ChatGPT conversation identifiers in historical inputs and local native paths. A public supplement can omit those identifiers and replace native paths with hashes and file roles. Cite the Fernhout CC0 source using its DOI. Redistributed Safdar figures or labeled crops require CC BY 4.0 attribution. The alternative datasets were audited from metadata and were not redistributed.
