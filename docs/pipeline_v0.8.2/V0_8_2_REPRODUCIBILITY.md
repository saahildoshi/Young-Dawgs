# Reproduce the differentiable and native evidence

Use the project environment to run `python -m scripts.v082_audit` and `python -m scripts.v082_publication`. These regenerate reconciliation tables, figures, and manuscript PDFs from compact evidence without ANSYS. Run `python -m scripts.v082_clean <detached-checkout>` for exact figure, table and extracted PDF text comparisons and representative MCRpy replay.

The isolated CPU environment uses official MCRpy commit 08b51b7c3be4dd9336d0b45c542fe8a18904a00e, CPython 3.11.18, TensorFlow 2.15.1 and NumPy 1.26.4. Install the upstream checkout editable in a disposable environment with the packages shown in the captured environment receipt. The `v082_mcrpy.py` adapter separates characterization from reconstruction. Use the archived descriptor target, seed and iteration ceiling to replay a slot. The held-out registry retains both categorical arrays and the hashed relaxed archive locator. The soft data are local artifacts and can also be regenerated using the frozen targets.

Native commands use `scripts.v082_native` with `fixed_fiber`, `differentiable_mechanics`, or `mesh_verification`. Native source reproduction needs licensed ANSYS 2024 R1, the exact registered array and material/mesh settings, storage, and the independent reopening route. The final digest check authenticates retained native source and reopen files. The clean checkout comparison replays the compact analysis and selected geometry stage. It does not rerun ANSYS.

[Captured environment](../../experiments/pipeline_v0.8.2/run_001/differentiable/ENVIRONMENT.json) · [Frozen method](../../experiments/pipeline_v0.8.2/run_001/differentiable/METHOD_FROZEN.json)
