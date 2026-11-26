# Reproducing the F1 evidence

Use the repository environment and fixed seeds. Inspect the F1 AUTHENTICATION record for source TIFF and annotation hashes and the catalog records for generator and per-array identities. The exact user specification and prospective plan are stored under protocol. Earlier releases remain separately versioned.

For geometry replay, use the frozen generator and configuration parameters with Python and NumPy. Reproduce the envelope evaluation through the v077_catalog and v077_geometry modules. The stored array and descriptor identities verify deterministic replay without ANSYS.

Recompute the inference with python -m scripts.v077_analysis analyze after the registered decision and held-out JSONs are present. Figure generation uses v077_reporting and v077_figures. Compact PNG, PDF, CSV, and JSON results accompany the plotting source. Standalone ChatGPT receipts should remain in the private project data.

Native replay requires licensed ANSYS Mechanical APDL 2024 R1 and available raw storage. Use the same geometry hashes, mesh levels, directional rotation and boundary conditions in v077_mechanics. Raw database and result files reside under the machine-local artifact tree. Native readback identities are recorded per case.
