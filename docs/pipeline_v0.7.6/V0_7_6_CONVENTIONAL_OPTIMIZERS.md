# v0.7.6 conventional optimizer protocol

Both methods begin from each valid initial LLM configuration. They receive two logical evaluations, each on the same development generator-seed cohort used by the LLM experiment. A cached evaluation still consumes one query. The method implementations receive only the results of their own queries. Recommendations and starting-design reuse are retained by trajectory.

Random search samples uniformly from the remaining configurations using PCG64 with a stable, trial-specific seed derived from root seed 76031. It returns the lower observed loss, breaking ties by configuration ID.

The model-based search uses a Gaussian process with a squared-exponential kernel over normalized aspect scale and field amplitude and the two components of the doubled-angle orientation vector. The fixed prior mean loss is 0.05, the signal standard deviation is 0.035, the noise standard deviation is 0.0025, and the length scale is 0.65 in those feature units. Its second query minimizes posterior mean minus 0.70 posterior standard deviations among unqueried designs. The final recommendation minimizes expected capped loss across the catalog using actual losses for queried designs and clipped posterior means for the remaining designs. Scores are rounded to 12 decimal places to break numerical ties by ID.

Identical recommendations share the same held-out outcomes. Deterministic repeats and per-seed finite-element realizations do not increase the number of independent LLM trials.
