# Stage 12 — Reproduced Failure Cases & Root-Cause Analyses

## ADV-01: Float64 Overflow on Extreme Power Magnitudes (`1e155`)
- **Reproduction:** `analyze_time_domain` and `analyze_spectral` with `power_mw=[1e155, 2e155, 1e155, 2e155]`.
- **Observed v2.0.0 Failure:** `OverflowError: (34, 'Numerical result out of range')` in `spectral.py` and `rms_mw = inf` in `time_domain.py`.
- **Root Cause:** Direct squaring `x * x` exceeds IEEE-754 float64 max (`~1.797e308`) for `|x| > 1.34e154`.
- **Fix:** Normalize by `scale = max(abs(x))` before squaring and rescale afterward.

## ADV-02: Silent `NaN`/`Inf` Propagation in Core Engines
- **Reproduction:** Inject `float("nan")` into `TraceData.power_mw` and call `size_bess`, `analyze_time_domain`, or `analyze_spectral` directly (bypassing `validate_trace`).
- **Observed v2.0.0 Failure:** Silent `NaN` emitted for `indicative_capex_usd` and spectral metrics.
- **Root Cause:** Finite-value validation only existed in `ingestion.validate_trace`, not at engine entry points.
- **Fix:** Added explicit `all(math.isfinite(...))` guards raising `ValueError` at entry of `time_domain.py`, `spectral.py`, and `bess.py`.

## ADV-03: Physically Impossible BESS Parameters Silently Accepted
- **Reproduction:** `size_bess(trace, target_ramp_mw_per_s=-5.0, round_trip_efficiency=0.0, usable_soc_window=0.0)`.
- **Observed v2.0.0 Failure:** Accepted invalid negative ramp and zero efficiency without raising.
- **Root Cause:** Missing parameter domain assertions in `size_bess`.
- **Fix:** Enforced `target_ramp_mw_per_s > 0`, `0 < round_trip_efficiency <= 1.0`, `0 < usable_soc_window <= 1.0`.

## ADV-04: Non-Positive Sample Rate Accepted in `analyze_spectral`
- **Reproduction:** `analyze_spectral(TraceData(..., sample_rate_hz=-10.0), PROFILES["balanced"])`.
- **Observed v2.0.0 Failure:** Produced negative `nyquist_hz = -5.0` and invalid frequency axis.
- **Root Cause:** Missing `fs > 0` check at top of `analyze_spectral`.
- **Fix:** Added `if not math.isfinite(fs) or fs <= 0.0: raise ValueError(...)`.

## ADV-05: Empty and Single-Sample Traces in `analyze_spectral`
- **Reproduction:** `analyze_spectral(TraceData([], [], 50.0, "empty"), profile)`.
- **Observed v2.0.0 Failure:** Returned incomplete/invalid spectral dict.
- **Root Cause:** Missing `n < 2` early return matching `analyze_time_domain`.
- **Fix:** Added clean zero-valued finite summary return for `n < 2`.

## ADV-06: Cyclic Job Dependencies Silently Ignored in Phase Optimizers
- **Reproduction:** `optimize_phase_stagger(jobs, 10.0, dependencies={"A": "B", "B": "A"})`.
- **Observed v2.0.0 Failure:** Returned a shift vector without alerting the operator that the dependency DAG contained a cycle.
- **Root Cause:** `_constraints_ok` checked pairwise inequalities (`shift[child] >= shift[parent]`), which is trivially satisfied when `shift[A] == shift[B] == 0`, masking an invalid cyclic job graph.
- **Fix:** Added `_validate_acyclic_dependencies` graph cycle detector raising `ValueError` in both `stagger.py` and `discovery.py`.
