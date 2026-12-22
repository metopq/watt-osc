# Stage 12 — Adversarial Engineering & Stress Testing

## Objective
Actively attempt to break every major `watt-osc` subsystem with extreme, malformed, physically invalid, and boundary-condition inputs, reproduce failures, fix root causes in production code, and lock every fix behind permanent automated regression tests (`tests/test_stage12_adversarial.py`).

## Adversarial Threat Matrix Tested

| Attack Vector | Target Subsystem | Initial v2.0.0 Behavior | v2.1.0 Hardened Behavior | Regression Test |
| :--- | :--- | :--- | :--- | :--- |
| Extreme magnitude (`1e155 MW`) | `time_domain.py`, `spectral.py` | **FAIL:** `OverflowError` / silent `inf` from unscaled `x*x` | Scale-invariant RMS & normalized PSD (`scale = max(abs(x))`) | `test_adv01_extreme_magnitude_1e155_no_overflow` |
| `NaN` / `Inf` telemetry | `time_domain.py`, `spectral.py`, `bess.py` | **FAIL:** Silent `NaN` propagation into CapEx/RMS | Strict `math.isfinite` guard -> raises explicit `ValueError` | `test_adv02_nan_and_inf_rejected_in_time_spectral_and_bess` |
| Impossible BESS physics (`ramp=-5`, `rte=0`, `soc=1.5`) | `bess.py` | **FAIL:** Silently accepted physically impossible params | Enforces `ramp > 0`, `0 < rte <= 1`, `0 < soc <= 1` -> `ValueError` | `test_adv03_invalid_bess_physical_parameters_rejected` |
| Negative sample rate (`fs=-10 Hz`) | `spectral.py` | **FAIL:** Emitted negative Nyquist & invalid spectrum | Strict `fs > 0` finite guard -> raises `ValueError` | `test_adv04_non_positive_sample_rate_rejected` |
| Empty / single-sample trace | `time_domain.py`, `spectral.py` | **FAIL:** Uninitialized spectral fields | Clean zero-valued finite summary, zero crashes | `test_adv05_empty_and_single_sample_handled_without_nan` |
| Cyclic job dependencies (`A -> B -> A`) | `stagger.py`, `discovery.py` | **FAIL:** Silently ran with infeasible cycle | Cycle detector `_validate_acyclic_dependencies` -> `ValueError` | `test_adv06_cyclic_job_dependencies_rejected` |
| Extreme noise (`SNR < -10 dB`) & underflow (`1e-120`) | `spectral.py` | Potential numeric instability | Finite bounded output verified | `test_adv07_extreme_noise_and_underflow_stability` |
| Too-short trace for held-out forecast (`N=3`) | `forecasting.py` | Raised `ValueError` (pass) | Preserved clean `ValueError` | `test_adv08_forecast_rejects_short_trace_cleanly` |
| Shell/YAML metacharacters in `job_id` | `scheduler_patch.py` | Rejected via regex (pass) | Preserved strict `^[A-Za-z0-9_.-]{1,64}$` rejection | `test_scheduler_patch_rejects_injection_characters` |
| MCP path traversal (`/etc/passwd`) | `mcp_server.py` | Blocked via `--allowed-root` (pass) | Preserved `PermissionError` + 25 MB cap | `test_mcp_server_sandbox_blocks_path_traversal_and_enforces_safety` |
