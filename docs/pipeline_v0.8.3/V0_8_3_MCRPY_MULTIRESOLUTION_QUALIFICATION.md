# Native MCRpy qualification

Official MCRpy 0.2.0 at 08b51b7c3be4dd9336d0b45c542fe8a18904a00e ran in CPython 3.11 with TensorFlow 2.15.1 on CPU. Two 128-square fixture executions at seed 12704 ran native 64 and 128 stages, reduced each stage loss, and replayed identical relaxed bytes. Each of the three actual target files retains the earlier full-grid slice within 1e-13 and adds averaged 2-by-2 and 4-by-4 phase-indicator slices. The maximum periodic lag remains 15 grid cells at each descriptor scale.

The native procedure clips initial coarse scores and uses linear interpolation between grids. Descriptor families and specified weights 1, 100 and 10 remain fixed. Upstream multigrid uses a factor 2^r on descriptor residuals at pooled offset r. The inherited phase sum uses a soft quadratic penalty. Both maxiter and maxfun were 250 per stage, with effective SciPy tolerance zero. A passive observer recorded actual iteration and gradient call counts.

[Qualification](../../experiments/pipeline_v0.8.3/run_001/multiresolution/QUALIFICATION.json) · [Method freeze](../../experiments/pipeline_v0.8.3/run_001/multiresolution/METHOD_FROZEN.json) · [MCRpy paper](https://doi.org/10.1007/s40192-022-00273-4)
